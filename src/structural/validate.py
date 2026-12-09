"""Run all structural validation tests."""

from typing import Dict, Any, Optional

from .aka_analysis import validate_suspended_ama
from .aka_point_load import validate_aka_point_load
from .spine_analysis import validate_one_end_supported
from .mast_analysis import validate_mast
from .brace_analysis import validate_diagonal_braces
from .wave_slam import validate_wave_slam, validate_frontal_wave_slam, validate_sideways_wave_slam
from .lifting_sling import validate_lifting_sling
from .gunwale_analysis import validate_gunwale_loads
from .capsize_analysis import calculate_ama_lift_windspeed
from .iso_materials import validate_material_traceability
from .iso_joint_check import validate_aka_joint
from .iso_global_loads import validate_global_loads
from .iso_design_pressure import compare_to_wave_slam_model

# Used only when neither the caller nor the configuration gives a wind speed
# (e.g. the beaching configuration has no wind_speed_kt). A project design
# case, not a value ISO 12215 prescribes - the standard supplies the force
# formula (see mast_analysis.calculate_wind_force), not the wind speed.
# Deliberately harsh at full sail: full sail overpowers RP2's maximum
# righting moment at roughly 16-20 kt (see the ama-lift check), so the mast
# can't actually see this load - the boat reefs, eases or capsizes first. Kept
# as a simple, conservative strength case (and sits within ISO 12217-2
# Category C's Beaufort 6 steady wind), not as a realistic sailing condition.
DEFAULT_WIND_SPEED_KNOTS = 25.0

# Sail tilt (in-plane rotation about the yard pivot, see
# mast_analysis.calculate_sail_levels) for the mast and capsize design checks.
# The most-tilted sailing preset (closehaul, closehaulreefed, goosewing), which
# puts the CE highest of any configuration actually sailed. Fixed rather than
# read from params, since the design check runs on whichever configuration's
# artifacts it's given - for RP2 that's beaching, whose -90 deg is the stowed rig.
DESIGN_SAIL_ANGLE_DEG = -45.0


def run_validation(params: Dict[str, Any],
                   mass_data: Dict[str, Any],
                   gz_data: Dict[str, Any] = None,
                   min_safety_factor: float = 2.0,
                   wind_speed_knots: Optional[float] = None,
                   reefing_percentage: float = 0.0,
                   sail_angle_deg: float = DESIGN_SAIL_ANGLE_DEG,
                   cfd_loads: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Run all static validation tests.

    Args:
        params: Design parameters
        mass_data: Mass calculation results
        gz_data: GZ curve data (optional, needed for capsize check)
        min_safety_factor: Minimum required safety factor
        wind_speed_knots: Design/operating wind speed for the mast test and
            the capsize (ama-lift) hard cutoff. None (default) uses the
            configuration's own wind_speed_kt from params, falling back to
            DEFAULT_WIND_SPEED_KNOTS if the configuration doesn't set one.
        reefing_percentage: Sail reduction (0-100) applied to both the mast
            test and the capsize check
        sail_angle_deg: Sail tilt applied to both the mast test and the
            capsize check, in place of the configuration's own sail_angle_*
        cfd_loads: Sail loads from the two-sail CFD (cfd_loads.load_cfd_loads)
            in place of ISO's N=1.2 at the sail centroid: the mast takes the
            harder-loaded sail's force coefficient at its centre of pressure,
            the capsize check the whole boat's heeling moment. Full sail
            only, and sail_angle_deg should be the CFD run's.

    Returns:
        Combined validation results
    """
    # Both rigs at the design tilt, for the sail-load checks only
    sail_params = dict(params, sail_angle_biru=sail_angle_deg, sail_angle_kuning=sail_angle_deg)

    mast_loads, capsize_loads = {}, {}
    if cfd_loads is not None:
        if reefing_percentage:
            raise ValueError('CFD loads are full sail; reefing_percentage must be 0 with them')
        mast_loads = {'force_coefficient': cfd_loads['mast_force_coefficient'],
                      'ce_level_mm': cfd_loads['mast_ce_level_mm']}
        capsize_loads = {'heeling_force_coefficient': cfd_loads['heeling_force_coefficient'],
                         'ce_height_m': cfd_loads['heeling_arm_m']}

    if wind_speed_knots is not None:
        wind_speed_source = 'override'
    elif params.get('wind_speed_kt') is not None:
        wind_speed_knots = float(params['wind_speed_kt'])
        wind_speed_source = 'configuration'
    else:
        wind_speed_knots = DEFAULT_WIND_SPEED_KNOTS
        wind_speed_source = 'default'

    tests = []

    # Test 1: Suspended ama (aka bending)
    aka_result = validate_suspended_ama(params, mass_data, min_safety_factor)
    tests.append(aka_result)

    # Test 2: Aka point load (crew standing on aka)
    aka_point_result = validate_aka_point_load(params, crew_mass_kg=150.0,
                                                min_safety_factor=min_safety_factor)
    tests.append(aka_point_result)

    # Test 3: One end supported (spine bending)
    spine_result = validate_one_end_supported(params, mass_data, min_safety_factor)
    tests.append(spine_result)

    # Test 4: Mast wind loading
    mast_result = validate_mast(sail_params, mass_data, wind_speed_knots, min_safety_factor,
                                 reefing_percentage, **mast_loads)
    tests.append(mast_result)

    # Test 5: Diagonal braces under lateral loading
    brace_result = validate_diagonal_braces(params, mass_data, min_safety_factor)
    tests.append(brace_result)

    # Test 6: Wave slam on ama (vertical, 3 m/s impact, 2.5x dynamic factor)
    wave_slam_result = validate_wave_slam(params, impact_velocity_ms=3.0,
                                           dynamic_factor=2.5,
                                           min_safety_factor=min_safety_factor)
    tests.append(wave_slam_result)

    # Test 7: Frontal wave slam (fore-aft, 3 m/s impact, 2.5x dynamic factor)
    frontal_slam_result = validate_frontal_wave_slam(params, impact_velocity_ms=3.0,
                                                      dynamic_factor=2.5,
                                                      min_safety_factor=min_safety_factor)
    tests.append(frontal_slam_result)

    # Test 8: Sideways wave slam (lateral, 3 m/s impact, 2.5x dynamic factor)
    sideways_slam_result = validate_sideways_wave_slam(params, impact_velocity_ms=3.0,
                                                        dynamic_factor=2.5,
                                                        min_safety_factor=min_safety_factor)
    tests.append(sideways_slam_result)

    # Test 9: Lifting sling (V-sling crane lift)
    lifting_sling_result = validate_lifting_sling(params, mass_data, min_safety_factor)
    tests.append(lifting_sling_result)

    # Test 10: Gunwale load distribution from akas
    gunwale_result = validate_gunwale_loads(params, mass_data, min_safety_factor)
    tests.append(gunwale_result)

    # Test 11: Ama lift wind speed / capsize margin (requires GZ data) - hard cutoff
    if gz_data is not None:
        ama_lift_result = calculate_ama_lift_windspeed(sail_params, gz_data, wind_speed_knots,
                                                         min_safety_factor, reefing_percentage,
                                                         **capsize_loads)
        tests.append(ama_lift_result)

    # Test 12: ISO 12215-3 aluminium alloy family + documentation traceability
    material_result = validate_material_traceability(alloy_datasheet_available=False)
    tests.append(material_result)

    # Test 13: ISO 12215-6 aka-to-vaka joint good practice + first-pass weld sizing
    joint_result = validate_aka_joint(params, mass_data)
    tests.append(joint_result)

    # Test 14: ISO 12215-7 multihull global loads (GLC1 torsion, GLC5 longitudinal)
    global_loads_result = validate_global_loads(params, mass_data)
    tests.append(global_loads_result)

    # Test 15: ISO 12215-7 float pressure vs. existing ad hoc wave-slam model (informational)
    pressure_cross_check_result = compare_to_wave_slam_model(params, mass_data)
    tests.append(pressure_cross_check_result)

    # Overall pass requires all tests to pass
    overall_passed = all(t['passed'] for t in tests)

    return {
        'validator': 'validate-structure',
        'boat_name': params.get('boat_name', 'unknown'),
        'passed': overall_passed,
        'min_safety_factor_required': min_safety_factor,
        'wind_speed_knots': wind_speed_knots,
        'wind_speed_source': wind_speed_source,
        'sail_angle_deg': sail_angle_deg,
        'cfd_loads': cfd_loads,
        'tests': tests,
    }
