"""
Capsize analysis - calculates wind speed at which ama lifts when wind comes from ama side.

For a proa, the critical case is wind from the ama side (negative heel),
where stability is lower. This module calculates the wind speed at which
the heeling moment equals the maximum available righting moment.

Pass/fail is a hard cutoff: safety_factor = max_righting_moment /
heeling_moment_at_actual_wind_speed must meet min_safety_factor, the same
convention used by every other check in this package. The model assumes
full sail and no crew weight shift; reefing_percentage now reduces the
sail area (and so the heeling moment) the same way it does for the mast
test. Crew hiking out to windward would add righting moment on top of the
GZ-curve value, but there's no reviewed way to estimate that bonus yet -
crew_righting_moment_bonus_nm is a placeholder for that future work and
defaults to 0 (no effect) until it is.
"""

import math
from typing import Dict, Any, Optional

from .beam_mechanics import GRAVITY
from .mast_analysis import (
    ISO_SIDE_FORCE_COEFFICIENT, calculate_sail_levels, check_reefing_percentage
)


def knots_to_ms(knots: float) -> float:
    """Convert wind speed from knots to m/s."""
    return knots * 0.514444


def ms_to_knots(ms: float) -> float:
    """Convert wind speed from m/s to knots."""
    return ms / 0.514444


def calculate_wind_force(wind_speed_knots: float, sail_area_m2: float,
                         num_sails: int = 2,
                         heeling_force_coefficient: float = ISO_SIDE_FORCE_COEFFICIENT) -> float:
    """
    Calculate total wind force on sails.

    F = 0.72 * V^2 * A per sail (ISO12215-10:2020 Clause 7.2, Table 5, Note 3) -
    the same coefficient mast_analysis.calculate_wind_force uses for the
    same physical load, so the mast and capsize checks don't disagree about
    how hard the wind pushes on the same sail. See that module's docstring
    for the derivation (N=1.2 side-force coefficient, rho=1.2 kg/m3).

    Args:
        wind_speed_knots: Wind speed in knots
        sail_area_m2: Area of one sail in m²
        num_sails: Number of sails (default 2 for proa)
        heeling_force_coefficient: Athwartships (heeling) force coefficient
            in place of ISO's N=1.2 (default N=1.2, the ISO design load).
            operating_envelope passes the sail-polar heeling coefficient for
            a specific apparent wind angle here - see sail_aero.py.

    Returns:
        Total force in Newtons
    """
    V = knots_to_ms(wind_speed_knots)
    force_per_sail = (0.72 * V**2 * sail_area_m2
                      * (heeling_force_coefficient / ISO_SIDE_FORCE_COEFFICIENT))
    return force_per_sail * num_sails


def calculate_heeling_moment(wind_force_n: float,
                              center_of_effort_height_m: float) -> float:
    """
    Calculate heeling moment from wind force.

    Args:
        wind_force_n: Total wind force on sails (N)
        center_of_effort_height_m: Height of sail center of effort above heeling axis (m)

    Returns:
        Heeling moment in N·m
    """
    return wind_force_n * center_of_effort_height_m


def find_max_righting_moment_negative_heel(gz_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Find maximum righting moment for negative heel angles (wind from ama side).

    For a proa, negative heel = heeling away from the ama.
    This is the less stable direction.

    Args:
        gz_data: GZ curve data from gz phase

    Returns:
        Dictionary with max righting moment and angle
    """
    gz_curve = gz_data.get('gz_curve', [])

    # Filter to negative heel angles (away from ama)
    negative_heel_points = [
        p for p in gz_curve
        if p.get('converged', False) and p['heel_deg'] < 0
    ]

    if not negative_heel_points:
        return {
            'max_righting_moment_nm': 0,
            'max_righting_angle_deg': None,
            'error': 'No converged negative heel points in GZ data'
        }

    # Find maximum righting moment
    max_rm = max(p['righting_moment_Nm'] for p in negative_heel_points)
    max_point = next(p for p in negative_heel_points if p['righting_moment_Nm'] == max_rm)

    return {
        'max_righting_moment_nm': max_rm,
        'max_righting_angle_deg': max_point['heel_deg'],
        'gz_at_max_m': max_point['gz_m']
    }


def find_capsize_angle(gz_data: Dict[str, Any]) -> Optional[float]:
    """
    Find the capsize angle from GZ summary.

    This is the negative heel angle where GZ crosses zero.

    Args:
        gz_data: GZ curve data

    Returns:
        Capsize angle in degrees, or None if not found
    """
    return gz_data.get('summary', {}).get('capsize_angle_deg')


def heeling_axis_level_mm(params: Dict[str, Any]) -> float:
    """
    Absolute height (mm) of the heeling axis, taken as the waterline.

    Mast partner is roughly at deck level (matches
    mast_analysis.calculate_mast_geometry's fallback); for simplicity the
    waterline/heeling axis is assumed about 500mm below the partner. Also
    src/sail_cfd's default sea-surface height under the sail
    (geometry.cfd_waterline_mm; pair-setup --buoyancy overrides it there).
    """
    mast_partner_level_mm = params.get('aka_base_level', 1406)
    return mast_partner_level_mm - 500


def estimate_center_of_effort_height(params: Dict[str, Any],
                                      reefing_percentage: float = 0.0) -> float:
    """
    Estimate the height of sail center of effort above the heeling axis.

    The heeling axis is approximately at the waterline. The CE level comes
    from mast_analysis.calculate_sail_levels, shared with the mast test:
    sail hung from the fixed yard pivot, reefing raises the boom, and the
    configuration's sail_angle swings the sail up about the pivot.

    Args:
        params: Design parameters
        reefing_percentage: Sail reduction (0-100)

    Returns:
        CE height in meters
    """
    heeling_axis_mm = heeling_axis_level_mm(params)

    # Sail geometry params are required base parameters (see boat/*.json) - no
    # silent fallback, so a malformed/incomplete params dict raises instead of
    # using a made-up value.
    ce_level_mm = calculate_sail_levels(params, reefing_percentage)['ce_level_mm']

    # CE height above heeling axis
    ce_height_mm = ce_level_mm - heeling_axis_mm

    return ce_height_mm / 1000  # Convert to meters


def calculate_ama_lift_windspeed(params: Dict[str, Any],
                                  gz_data: Dict[str, Any],
                                  wind_speed_knots: float = 25.0,
                                  min_safety_factor: float = 2.0,
                                  reefing_percentage: float = 0.0,
                                  crew_righting_moment_bonus_nm: float = 0.0,
                                  heeling_force_coefficient: float = ISO_SIDE_FORCE_COEFFICIENT,
                                  ce_height_m: Optional[float] = None
                                  ) -> Dict[str, Any]:
    """
    Check ama-lift (capsize) margin at the given wind speed, wind from the
    ama side (the proa's less stable direction).

    safety_factor = max_righting_moment / heeling_moment_at_wind_speed_knots.
    This is a hard pass/fail, using the same min_safety_factor convention as
    every other structural check.

    Args:
        params: Design parameters
        gz_data: GZ curve data from gz phase
        wind_speed_knots: Actual/operating wind speed to check against
        min_safety_factor: Minimum required safety factor
        reefing_percentage: Sail reduction (0-100), reduces sail area and CE
            height the same way as the mast test
        crew_righting_moment_bonus_nm: Placeholder for a future crew-weight-
            shift model (hiking out to windward adds righting moment beyond
            the static GZ curve). Defaults to 0 - not yet estimated from any
            parameter here.
        heeling_force_coefficient: Athwartships force coefficient (default
            ISO's N=1.2, preserving prior behavior exactly). See
            calculate_wind_force.
        ce_height_m: Heeling arm in place of the sail centroid above the
            heeling axis. cfd_loads passes the CFD's whole-boat arm
            (heeling moment over heeling force, about the sea surface) with
            its heeling coefficient, so their product is the CFD moment.

    Returns:
        Analysis results with the capsize safety factor and critical wind speeds
    """
    check_reefing_percentage(reefing_percentage)

    # Sail area (reefed) - required base parameters, no silent fallback
    # (matches mast_analysis.calculate_mast_geometry)
    sail_height = params['sail_height']
    sail_width = params['sail_width']
    effective_sail_height = sail_height * (100 - reefing_percentage) / 100
    sail_area_m2_before_reefing = (sail_height * sail_width) / 1e6
    sail_area_m2 = (effective_sail_height * sail_width) / 1e6
    num_sails = 2  # Proa has two sails

    # Center of effort height (reefed)
    ce_source = 'override' if ce_height_m is not None else 'sail centroid'
    if ce_height_m is None:
        ce_height_m = estimate_center_of_effort_height(params, reefing_percentage)

    # Maximum righting moment from GZ curve (negative heel), plus any
    # (currently unmodeled) crew weight-shift bonus
    rm_data = find_max_righting_moment_negative_heel(gz_data)
    max_righting_moment = rm_data['max_righting_moment_nm'] + crew_righting_moment_bonus_nm

    # Capsize angle from GZ data
    capsize_angle = find_capsize_angle(gz_data)

    # Critical wind speed: heeling moment = max righting moment (safety_factor = 1)
    # Heeling moment = 0.72 * V² * A * num_sails * ce_height (ISO12215-10 coefficient,
    # rescaled if a sail-polar heeling coefficient was passed in)
    coefficient = (0.72 * sail_area_m2 * num_sails * ce_height_m
                   * (heeling_force_coefficient / ISO_SIDE_FORCE_COEFFICIENT))

    if coefficient > 0 and max_righting_moment > 0:
        V_squared = max_righting_moment / coefficient
        V_ms = math.sqrt(V_squared)
        critical_windspeed_knots = ms_to_knots(V_ms)
        # Wind speed at which safety_factor drops to exactly min_safety_factor
        safe_windspeed_limit_knots = critical_windspeed_knots / math.sqrt(min_safety_factor)
    elif max_righting_moment <= 0:
        # No stability margin at all - unsafe at any wind speed, "critical
        # wind speed" is effectively 0, not infinite.
        critical_windspeed_knots = 0
        safe_windspeed_limit_knots = 0
    else:
        # coefficient <= 0: zero heeling force coefficient (e.g. sail luffing
        # head-to-wind, or fully reefed) - no wind-driven capsize risk at ANY
        # wind speed, not "capsizes at 0 knots".
        critical_windspeed_knots = float('inf')
        safe_windspeed_limit_knots = float('inf')

    # Heeling moment and safety factor at the actual/operating wind speed
    wind_force = calculate_wind_force(wind_speed_knots, sail_area_m2, num_sails,
                                      heeling_force_coefficient)
    heeling_moment = calculate_heeling_moment(wind_force, ce_height_m)

    if max_righting_moment <= 0:
        # No inherent stability margin at all (degenerate/missing GZ data,
        # or a hull with no righting ability at this heel) - this is the
        # most dangerous state possible, not a safe one. Hard fail
        # regardless of wind speed.
        safety_factor = 0.0
    elif heeling_moment <= 0:
        # No wind-driven heeling moment (e.g. wind_speed_knots == 0) - no
        # capsize risk from wind at all.
        safety_factor = float('inf')
    else:
        safety_factor = max_righting_moment / heeling_moment

    passed = safety_factor >= min_safety_factor

    return {
        'test_name': 'ama_lift_windspeed',
        'description': f'Ama-lift/capsize margin under {wind_speed_knots:.0f} knot wind (wind from ama side)',
        'passed': passed,
        'sail_geometry': {
            'sail_area_m2': round(sail_area_m2, 2),
            'sail_area_m2_before_reefing': round(sail_area_m2_before_reefing, 2),
            'reefing_percentage': reefing_percentage,
            'num_sails': num_sails,
            'total_sail_area_m2': round(sail_area_m2 * num_sails, 2),
            'ce_height_m': round(ce_height_m, 2),
            'ce_source': ce_source,
            'sail_angle_deg': calculate_sail_levels(params, reefing_percentage)['sail_angle_deg'],
        },
        'stability': {
            'max_righting_moment_nm': round(max_righting_moment, 1),
            'max_righting_angle_deg': rm_data.get('max_righting_angle_deg'),
            'capsize_angle_deg': capsize_angle,
            'crew_righting_moment_bonus_nm': crew_righting_moment_bonus_nm,
        },
        'at_wind_speed': {
            'wind_speed_knots': wind_speed_knots,
            'heeling_force_coefficient': heeling_force_coefficient,
            'wind_force_n': round(wind_force, 1),
            'heeling_moment_nm': round(heeling_moment, 1),
            'moment_ratio': round(heeling_moment / max_righting_moment, 2) if max_righting_moment > 0 else None,
        },
        'summary': {
            'ama_lift_windspeed_knots': round(critical_windspeed_knots, 1),
            'safe_windspeed_limit_knots': round(safe_windspeed_limit_knots, 1),
            'safety_factor': round(safety_factor, 2) if safety_factor != float('inf') else safety_factor,
            'result': 'PASS' if passed else 'FAIL'
        }
    }
