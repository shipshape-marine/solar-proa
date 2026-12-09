"""
Mast structural analysis for wind loading.

Models the mast as a propped cantilever:
- Fixed support at mast step (sole)
- Lateral (pinned) support at mast partner (gunwale)
- Wind load applied at sail center of effort

Checks:
1. Bending stress at mast partner level
2. Shear force at partner (transferred to gunwale)
3. Combined compression + bending below partner
4. Buckling of mast section
"""

import math
from typing import Dict, Any, Optional

from .beam_mechanics import (
    ALUMINUM_YIELD_STRENGTH_MPA, ALUMINUM_E_MPA, GRAVITY,
    calculate_pipe_section_properties
)

# Wind force uses the ISO12215-10 Clause 7.2 Table 5 case b (multihull, SC1)
# formula directly (see calculate_wind_force) - rho and Cd are already
# folded into its 0.72 coefficient, not separate constants here.

# ISO12215-10 Table 5 Note 3's side force coefficient N, folded into 0.72.
# A caller with a measured/simulated sail force coefficient (see
# sail_aero.py) passes it as force_coefficient and the 0.72 is rescaled.
ISO_SIDE_FORCE_COEFFICIENT = 1.2


def knots_to_ms(knots: float) -> float:
    """Convert wind speed from knots to m/s."""
    return knots * 0.514444


def calculate_wind_force(wind_speed_knots: float, sail_area_m2: float,
                          force_coefficient: float = ISO_SIDE_FORCE_COEFFICIENT) -> float:
    """
    Calculate wind force on sail (Per mast)

    F = 0.72 * V^2 * A (ISO12215-10:2020 Clause 7.2, Table 5, Note 3)

    Note 3 derives 0.72 as F = N * 0.5 * rho * A * V^2 with N=1.2 (side force
    coefficient) and rho=1.2 kg/m3 (air density): 1.2 * 0.5 * 1.2 = 0.72. The
    0.5 dynamic-pressure factor is already folded into 0.72 - do not divide by
    2 again.

    Args:
        wind_speed_knots: Wind speed in knots
        sail_area_m2: Sail area in square meters
        force_coefficient: Force coefficient in place of ISO's N=1.2 (default
            N=1.2, the ISO design load). Not from the standard when
            overridden - operating_envelope passes the sail-polar total force
            coefficient for a specific apparent wind angle here.

    Returns:
        Force in Newtons
    """
    V = knots_to_ms(wind_speed_knots)
    return 0.72 * V**2 * sail_area_m2 * (force_coefficient / ISO_SIDE_FORCE_COEFFICIENT)


def check_reefing_percentage(reefing_percentage: float) -> float:
    """
    Reject reefing outside 0-100. Above 100 the effective sail height goes
    negative, which flips the wind force/heeling moment negative and every
    downstream check reads that as an infinite safety factor - a false PASS.
    """
    if not 0.0 <= reefing_percentage <= 100.0:
        raise ValueError(f"reefing_percentage must be within 0-100, got {reefing_percentage}")
    return reefing_percentage


def configured_sail_angle_deg(params: Dict[str, Any]) -> float:
    """
    The configuration's sail_angle (degrees) that puts the CE highest.

    A parameter artifact carries one sail_angle per rig (sail_angle_biru,
    sail_angle_kuning); the checks use a single CE for both sails, so take
    the rig whose tilt lifts its CE most (smallest cos) - the conservative
    choice. Raises if neither is set rather than assuming a vertical sail,
    which is the lowest CE and so the unconservative guess.
    """
    angles = [params[k] for k in ('sail_angle_biru', 'sail_angle_kuning') if k in params]
    if not angles:
        raise ValueError("params has no sail_angle_biru/sail_angle_kuning - pass a "
                         "configuration parameter artifact, or sail_angle_deg explicitly")
    return min(angles, key=lambda a: math.cos(math.radians(a)))


def calculate_sail_levels(params: Dict[str, Any],
                          reefing_percentage: float = 0.0,
                          sail_angle_deg: Optional[float] = None) -> Dict[str, float]:
    """
    Absolute heights (mm) of the sail's yard pivot, boom and center of effort.

    Matches the CAD rig in src/design/rotating.py: the sail's top edge hangs
    from the yard pivot (yard spar + half its thickness), which stays fixed,
    and the boom sits effective_sail_height below it - so reefing shortens
    the sail from the bottom by raising the boom, and the CE climbs toward
    the pivot rather than sinking toward the partner. CE is taken at the
    centroid of the (reefed) sail, the height ISO 12217-2:2022 G.1.3 uses for
    each sail: halfway between yard and boom, at mid-chord. The two-sail CFD
    agrees to within 0.1 m at sail angles 0 to -45 (src/sail_cfd).

    The sail is then rotated in its own plane by sail_angle about the yard
    pivot (rotating.py turns it about the yard-spar axis, which is normal to
    the sail). Area is unchanged, but every point below the pivot rises: the
    CE sits 0.5 * effective_sail_height * cos(sail_angle) below the pivot,
    and boom_level is the boom's mid-chord height on the same rule.

    Unlike G.1.3, ce_level_mm is an absolute height: the capsize check
    measures it from the waterline, not the underwater profile centre.

    Args:
        params: Design parameters (needs yard_spar_height,
            yard_spar_thickness, sail_height, and sail_angle_biru/kuning
            unless sail_angle_deg is given)
        reefing_percentage: Sail reduction (0-100)
        sail_angle_deg: In-plane sail rotation (degrees). None (default)
            uses configured_sail_angle_deg(params); 0 is a vertical sail.

    Returns:
        Dictionary with 'pivot_level_mm', 'boom_level_mm', 'ce_level_mm',
        'effective_sail_height_mm', 'sail_angle_deg'
    """
    check_reefing_percentage(reefing_percentage)
    if sail_angle_deg is None:
        sail_angle_deg = configured_sail_angle_deg(params)
    cos_angle = math.cos(math.radians(sail_angle_deg))
    pivot_level = params['yard_spar_height'] + params['yard_spar_thickness'] / 2
    effective_sail_height = params['sail_height'] * (100 - reefing_percentage) / 100
    return {
        'pivot_level_mm': pivot_level,
        'boom_level_mm': pivot_level - effective_sail_height * cos_angle,
        'ce_level_mm': pivot_level - effective_sail_height * 0.50 * cos_angle,
        'effective_sail_height_mm': effective_sail_height,
        'sail_angle_deg': sail_angle_deg,
    }


def calculate_mast_geometry(params: Dict[str, Any],
                             reefing_percentage: float = 0.0,
                             ce_level_mm: Optional[float] = None) -> Dict[str, float]:
    """
    Calculate mast support positions and sail center of effort.

    Args:
        params: Design parameters
        reefing_percentage: Sail reduction (0-100). Reefing raises the boom
            toward the fixed yard pivot, reducing sail_height only - see
            calculate_sail_levels.
        ce_level_mm: Absolute CE height in place of the sail centroid, e.g.
            a CFD centre of pressure (cfd_loads). None keeps the centroid.

    Returns:
        Dictionary with geometry values in mm
    """
    # Mast step is at mast_base_level (on the sole)
    mast_step_level = params.get('mast_base_level', 212)

    # Mast partner is at aka_base_level (on the gunwale)
    mast_partner_level = params.get('aka_base_level', 1406)

    # Distance from step to partner
    step_to_partner = mast_partner_level - mast_step_level

    # Mast total height
    mast_height = params['mast_height']

    # Sail dimensions
    sail_height = params['sail_height']
    sail_width = params['sail_width']
    sail_levels = calculate_sail_levels(params, reefing_percentage)
    effective_sail_height = sail_levels['effective_sail_height_mm']
    sail_area_m2_before_reefing = (sail_height * sail_width) / 1e6  # Convert mm² to m²
    sail_area_m2 = (effective_sail_height * sail_width) / 1e6

    # Center of effort, measured from the partner (the cantilever root)
    if ce_level_mm is None:
        ce_level_mm = sail_levels['ce_level_mm']
    ce_above_partner = ce_level_mm - mast_partner_level

    # Height from step to center of effort
    step_to_ce = step_to_partner + ce_above_partner

    # Height from partner to mast top
    partner_to_top = mast_height - step_to_partner

    return {
        'mast_height_mm': mast_height,
        'step_to_partner_mm': step_to_partner,
        'partner_to_top_mm': partner_to_top,
        'ce_above_partner_mm': ce_above_partner,
        'step_to_ce_mm': step_to_ce,
        'boom_level_mm': sail_levels['boom_level_mm'],
        'ce_level_mm': ce_level_mm,
        'sail_height_mm': sail_height,
        'sail_width_mm': sail_width,
        'reefing_percentage': reefing_percentage,
        'sail_angle_deg': sail_levels['sail_angle_deg'],
        'sail_area_m2': sail_area_m2,
        'sail_area_m2_before_reefing': sail_area_m2_before_reefing,
    }


def check_bending_at_partner(wind_force_n: float,
                              ce_above_partner_mm: float,
                              section_props: Dict[str, float],
                              min_safety_factor: float = 2.0) -> Dict[str, Any]:
    """
    Check bending stress at mast partner level.

    The section above the partner acts as a cantilever.
    M = F * distance_to_CE

    Args:
        wind_force_n: Wind force on sail (N)
        ce_above_partner_mm: Distance from partner to center of effort (mm)
        section_props: Mast section properties
        min_safety_factor: Minimum required safety factor

    Returns:
        Analysis results
    """
    M = wind_force_n * ce_above_partner_mm
    S = section_props['S_mm3']
    sigma = M / S

    safety_factor = ALUMINUM_YIELD_STRENGTH_MPA / sigma if sigma > 0 else float('inf')

    return {
        'moment_nmm': M,
        'moment_nm': M / 1000,
        'stress_mpa': sigma,
        'safety_factor': safety_factor,
        'passed': safety_factor >= min_safety_factor
    }


def check_shear_at_partner(wind_force_n: float,
                            section_props: Dict[str, float],
                            min_safety_factor: float = 2.0) -> Dict[str, Any]:
    """
    Check shear stress at mast partner.

    The full wind force is transferred laterally at the partner.
    For a thin-walled tube: tau_max = 2 * V / A

    Args:
        wind_force_n: Wind force (N)
        section_props: Mast section properties
        min_safety_factor: Minimum required safety factor

    Returns:
        Analysis results
    """
    V = wind_force_n
    A = section_props['area_mm2']

    # For thin-walled circular tube, max shear stress ≈ 2V/A
    tau_max = 2 * V / A

    # Shear yield ≈ 0.577 * tensile yield (von Mises)
    shear_yield = 0.577 * ALUMINUM_YIELD_STRENGTH_MPA
    safety_factor = shear_yield / tau_max if tau_max > 0 else float('inf')

    return {
        'shear_force_n': V,
        'shear_stress_mpa': tau_max,
        'shear_yield_mpa': shear_yield,
        'safety_factor': safety_factor,
        'passed': safety_factor >= min_safety_factor
    }


def check_column_below_partner(wind_force_n: float,
                                step_to_partner_mm: float,
                                ce_above_partner_mm: float,
                                mast_mass_kg: float,
                                section_props: Dict[str, float],
                                min_safety_factor: float = 2.0) -> Dict[str, Any]:
    """
    Check combined compression and bending in mast section below partner.

    The section below the partner experiences:
    - Compression from mast weight above
    - Bending from the reaction moment at the partner

    Uses interaction formula: (sigma_b/sigma_allow) + (sigma_c/sigma_crit) <= 1.0

    Args:
        wind_force_n: Wind force (N)
        step_to_partner_mm: Distance from step to partner (mm)
        ce_above_partner_mm: Distance from partner to CE (mm)
        mast_mass_kg: Total mast mass (kg)
        section_props: Mast section properties
        min_safety_factor: Minimum required safety factor

    Returns:
        Analysis results
    """
    # Compressive load (mast weight above partner, roughly 85% of total)
    weight_above = mast_mass_kg * 0.85 * GRAVITY
    A = section_props['area_mm2']
    sigma_c = weight_above / A

    # Bending in the section below partner
    # For propped cantilever with moment M at the prop:
    # The moment is distributed, max at partner = M_partner
    # Below partner, moment reduces linearly to zero at step
    # Max moment below partner ≈ at partner level
    M_at_partner = wind_force_n * ce_above_partner_mm

    # Portion of moment carried below partner depends on fixity
    # For fixed-pinned beam, roughly 50% goes to fixed end
    # Conservative: use full moment at partner
    S = section_props['S_mm3']
    sigma_b = M_at_partner / S

    # Euler buckling stress for column below partner
    # Effective length factor K = 0.7 for fixed-pinned
    I = section_props['I_mm4']
    L = step_to_partner_mm
    K = 0.7
    P_euler = math.pi**2 * ALUMINUM_E_MPA * I / (K * L)**2
    sigma_euler = P_euler / A

    # Interaction check
    interaction = (sigma_b / ALUMINUM_YIELD_STRENGTH_MPA) + (sigma_c / sigma_euler)

    safety_factor = 1.0 / interaction if interaction > 0 else float('inf')

    return {
        'compressive_load_n': weight_above,
        'compressive_stress_mpa': sigma_c,
        'bending_stress_mpa': sigma_b,
        'euler_buckling_stress_mpa': sigma_euler,
        'interaction_ratio': interaction,
        'safety_factor': safety_factor,
        'passed': safety_factor >= min_safety_factor
    }


def check_local_buckling(section_props: Dict[str, float],
                          min_safety_factor: float = 2.0) -> Dict[str, Any]:
    """
    Check for local wall buckling (crinkling) of thin-walled tube.

    Rule of thumb: D/t < 50 is generally safe for aluminum tubes.
    More precise: sigma_crit = 0.3 * E * t / R

    Args:
        section_props: Mast section properties
        min_safety_factor: Minimum required safety factor

    Returns:
        Analysis results
    """
    D = section_props['outer_diameter_mm']
    t = section_props['thickness_mm']
    R = D / 2

    d_over_t = D / t

    # Critical local buckling stress (empirical formula for cylinders)
    sigma_local_crit = 0.3 * ALUMINUM_E_MPA * t / R

    # Compare to yield - local buckling shouldn't govern if D/t < 50
    ratio_to_yield = sigma_local_crit / ALUMINUM_YIELD_STRENGTH_MPA

    passed = d_over_t < 50 and ratio_to_yield > min_safety_factor

    return {
        'd_over_t': d_over_t,
        'critical_stress_mpa': sigma_local_crit,
        'ratio_to_yield': ratio_to_yield,
        'passed': passed,
        'note': 'D/t < 50 recommended' if d_over_t < 50 else 'D/t > 50, local buckling risk'
    }


def validate_mast(params: Dict[str, Any],
                  mass_data: Dict[str, Any],
                  wind_speed_knots: float = 25.0,
                  min_safety_factor: float = 2.0,
                  reefing_percentage: float = 0.0,
                  force_coefficient: float = ISO_SIDE_FORCE_COEFFICIENT,
                  ce_level_mm: Optional[float] = None) -> Dict[str, Any]:
    """
    Validate mast structural integrity under wind loading.
    Validation is in line with ISO 12215-10 Clause 5.3, any relevant enginnering method can be used to estimate stress evaluation

    Args:
        params: Design parameters
        mass_data: Mass calculation results
        wind_speed_knots: Design wind speed (default 25 knots)
        min_safety_factor: Minimum required safety factor
        reefing_percentage: Sail reduction (0-100) applied before computing
            wind force. Defaults to 0 (full sail), preserving prior behavior.
        force_coefficient: Sail force coefficient (default ISO's N=1.2). The
            mast is an unstayed round tube, so it's the TOTAL aerodynamic
            force (lift and drag combined) that bends it, whichever way it
            points - see calculate_wind_force.
        ce_level_mm: Absolute height the force acts at, in place of the sail
            centroid (calculate_mast_geometry). None keeps the centroid.

    Returns:
        Validation results
    """
    # Mast section properties
    mast_diameter = params['mast_diameter']
    mast_thickness = params['mast_thickness']
    section_props = calculate_pipe_section_properties(mast_diameter, mast_thickness)

    # Geometry
    geometry = calculate_mast_geometry(params, reefing_percentage, ce_level_mm)

    # Wind force
    wind_force = calculate_wind_force(wind_speed_knots, geometry['sail_area_m2'], force_coefficient)

    # Get mast mass from mass data
    mast_mass = 0.0
    for comp in mass_data.get('components', []):
        if 'Mast__aluminum_' in comp['name'] and 'Handle' not in comp['name']:
            mast_mass += comp['mass_kg']
    # Use half since there are two masts (mirrored)
    mast_mass = mast_mass / 2 if mast_mass > 0 else 50.0  # Default estimate

    # Run checks
    bending_result = check_bending_at_partner(
        wind_force,
        geometry['ce_above_partner_mm'],
        section_props,
        min_safety_factor
    )

    shear_result = check_shear_at_partner(
        wind_force,
        section_props,
        min_safety_factor
    )

    column_result = check_column_below_partner(
        wind_force,
        geometry['step_to_partner_mm'],
        geometry['ce_above_partner_mm'],
        mast_mass,
        section_props,
        min_safety_factor
    )

    local_buckling_result = check_local_buckling(section_props, min_safety_factor)

    # Overall pass requires all checks to pass
    all_passed = all([
        bending_result['passed'],
        shear_result['passed'],
        column_result['passed'],
        local_buckling_result['passed']
    ])

    # Find minimum safety factor
    min_sf = min(
        bending_result['safety_factor'],
        shear_result['safety_factor'],
        column_result['safety_factor']
    )

    return {
        'test_name': 'mast_wind_loading',
        'description': (f'Mast under {wind_speed_knots:.0f} knot wind (sail perpendicular)'
                        if force_coefficient == ISO_SIDE_FORCE_COEFFICIENT else
                        f'Mast under {wind_speed_knots:.0f} knot wind (force coefficient '
                        f'{force_coefficient:.2f})'),
        'passed': all_passed,
        'min_safety_factor_required': min_safety_factor,
        'wind_speed_knots': wind_speed_knots,
        'force_coefficient': force_coefficient,
        'wind_force_n': round(wind_force, 1),
        'geometry': {
            'mast_diameter_mm': mast_diameter,
            'mast_thickness_mm': mast_thickness,
            'mast_height_mm': geometry['mast_height_mm'],
            'step_to_partner_mm': round(geometry['step_to_partner_mm'], 0),
            'ce_above_partner_mm': round(geometry['ce_above_partner_mm'], 0),
            'boom_level_mm': round(geometry['boom_level_mm'], 0),
            'ce_level_mm': round(geometry['ce_level_mm'], 0),
            'sail_area_m2': round(geometry['sail_area_m2'], 2),
            'sail_area_m2_before_reefing': round(geometry['sail_area_m2_before_reefing'], 2),
            'reefing_percentage': geometry['reefing_percentage'],
            'sail_angle_deg': geometry['sail_angle_deg'],
            'd_over_t': round(section_props['outer_diameter_mm'] / section_props['thickness_mm'], 1),
        },
        'section_properties': {
            'area_mm2': round(section_props['area_mm2'], 1),
            'I_mm4': round(section_props['I_mm4'], 0),
            'S_mm3': round(section_props['S_mm3'], 0),
        },
        'checks': {
            'bending_at_partner': {
                'moment_nm': round(bending_result['moment_nm'], 1),
                'stress_mpa': round(bending_result['stress_mpa'], 2),
                'safety_factor': round(bending_result['safety_factor'], 2),
                'result': 'PASS' if bending_result['passed'] else 'FAIL'
            },
            'shear_at_partner': {
                'shear_force_n': round(shear_result['shear_force_n'], 1),
                'shear_stress_mpa': round(shear_result['shear_stress_mpa'], 2),
                'safety_factor': round(shear_result['safety_factor'], 2),
                'result': 'PASS' if shear_result['passed'] else 'FAIL'
            },
            'column_below_partner': {
                'compressive_stress_mpa': round(column_result['compressive_stress_mpa'], 2),
                'bending_stress_mpa': round(column_result['bending_stress_mpa'], 2),
                'interaction_ratio': round(column_result['interaction_ratio'], 3),
                'safety_factor': round(column_result['safety_factor'], 2),
                'result': 'PASS' if column_result['passed'] else 'FAIL'
            },
            'local_buckling': {
                'd_over_t': round(local_buckling_result['d_over_t'], 1),
                'note': local_buckling_result['note'],
                'result': 'PASS' if local_buckling_result['passed'] else 'FAIL'
            }
        },
        'summary': {
            'wind_speed_knots': wind_speed_knots,
            'wind_force_n': round(wind_force, 0),
            'min_safety_factor': round(min_sf, 2),
            'safety_factor': round(min_sf, 2),
            'result': 'PASS' if all_passed else 'FAIL'
        }
    }
