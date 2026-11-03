"""Run an exploratory constant-condition RP2 leg simulation.

Run from the repository root:
    python -B -m src.voyage_simulation.example_simulation

This demonstrates the provisional model, not validated RP2 performance.
"""

import json
from datetime import datetime
from math import degrees
from pathlib import Path

from src.voyage_simulation.coefficients import load_coefficient_dataset
from src.voyage_simulation.hull_inputs import load_hull_inputs
from src.voyage_simulation.inputs import (
    BoatInput,
    EnvironmentInput,
    NavInput,
    SailInput,
)
from src.voyage_simulation.simulation import EquilibriumAttempt
from src.voyage_simulation.voyage import LegResult, simulate_leg


def print_leg_navigation(result: LegResult) -> None:
    """Print available navigation results.

    Speeds are displayed in m/s; angles are converted to degrees.
    Missing values remain unavailable. No forces or projections are
    recalculated here.
    """
    for label, value in (
        ("STW", result.speed_through_water),
        ("SOG", result.speed_over_ground),
        ("Waypoint VMG", result.velocity_made_good),
        ("Cross-track ground velocity", result.cross_track_ground_velocity),
    ):
        if value is None:
            print(f"{label}: unavailable")
        else:
            print(f"{label}: {value:.3f} m/s")

    for label, value in (
        ("Target bearing", result.target_bearing),
        ("Heading", result.heading),
        ("CTW", result.course_through_water),
        ("COG", result.course_over_ground),
    ):
        if value is None:
            print(f"{label}: unavailable")
        else:
            print(f"{label}: {degrees(value) % 360.0:.3f} deg")

    leeway = result.leeway_angle
    if leeway is None:
        print("Leeway: unavailable")
    else:
        # Preserve the sign; leeway is not a compass bearing.
        print(f"Leeway: {degrees(leeway):.3f} deg")


def main(
    start_time: datetime | None = None,
) -> tuple[EquilibriumAttempt, ...]:
    """Display a leg result and return its numerical attempts.

    start_time is an optional timezone-aware departure timestamp.
    """
    module_directory = Path(__file__).resolve().parent
    repository_directory = module_directory.parents[1]

    design_path = repository_directory / "constant/boat/rp2.json"
    hull_path = (
        module_directory / "mock_inputs/rp2.closehaul.hulls.test.json"
    )
    coefficient_path = module_directory / "constants/coefficients.json"

    design = json.loads(design_path.read_text(encoding="utf-8"))
    hulls = load_hull_inputs(hull_path)
    coefficients = load_coefficient_dataset(coefficient_path)

    # Design dimensions are millimetres; simulation dimensions are metres.
    # Two unreefed sails with assumed optimal trim—not explicit rig rotations.
    sails = tuple(
        SailInput(
            sail_height=design["sail_height"] / 1000.0,
            sail_width=design["sail_width"] / 1000.0,
            reefing_percentage=0.0,
            lift_table=coefficients.lift_table,
            drag_table=coefficients.drag_table,
            coefficient_provenance=coefficients.provenance,
        )
        for _ in range(2)
    )
    boat = BoatInput(
        sails=sails,
        vaka=hulls["vaka"],
        ama=hulls["ama"],
    )

    # Air and water both move south at 5 m/s: a zero-STW drift case.
    environment = EnvironmentInput(
        wind_to_east=-0.0,
        wind_to_north=-5.0,
        current_to_east=0.0,
        current_to_north=-5.0,
        air_density=1.225,
        water_density=1025.0,
        water_kinematic_viscosity=1e-6,
    )
    navigation = NavInput(
        current_latitude=0.0,
        current_longitude=0.0,
        target_latitude=0.01,
        target_longitude=0.04,
    )

    print("Exploratory RP2 calculation—not validated performance.")
    print(f"Hull snapshot: {hull_path}")
    print(f"Design parameters: {design_path}")
    print(f"Coefficient dataset: {coefficients.provenance.dataset}")

    leg_result = simulate_leg(
        boat_input=boat,
        environment_input=environment,
        nav_input=navigation,
        maximum_speed=15.0,  # Numerical cap, not predicted maximum speed.
        speed_margin=0.01,
        heading_margin=0.01,
        start_time=start_time,
        force_scale=100.0,
        force_tolerance=1.0,
        max_nfev=200,
    )

    print(f"Leg status: {leg_result.status}")
    print(f"Model validity: {leg_result.model_validity}")
    print(f"Distance to target: {leg_result.distance_metres:.0f} m")
    print(f"Selected numerical attempt: {leg_result.selected_attempt_index}")
    print_leg_navigation(leg_result)

    if leg_result.duration_seconds is None:
        print("Conditional duration: unavailable")
    else:
        print(f"Conditional duration: {leg_result.duration_seconds:.0f} s")

    arrival_time = leg_result.estimated_arrival_time
    if arrival_time is not None:
        print(f"Conditional arrival (UTC): {arrival_time.isoformat()}")

    attempts = leg_result.attempts

    print("Printing attempt diagnostics...")
    for index, attempt in enumerate(attempts):
        print(f"\nAttempt {index}: initial_guess={attempt.initial_guess}")

        if attempt.result is None:
            print(f"  Error: {attempt.error_message}")
            continue

        candidate = attempt.result
        numerical = candidate.equilibrium_result
        velocity_state = candidate.force_evaluation.velocity_state

        print(f"  STW: {numerical.speed_through_water:.6f} m/s")
        print(f"  Heading: {degrees(candidate.heading) % 360:.6f} deg")
        print(f"  VMG: {candidate.velocity_made_good:.6f} m/s")

        if velocity_state.leeway_angle is not None:
            print(f"  Leeway: {degrees(velocity_state.leeway_angle):.6f} deg")

        print(f"  Force residual: {numerical.residual} N")
        print(f"  Force balance satisfied: {numerical.force_balance_satisfied}")
        print(f"  Optimizer success: {numerical.optimizer_success}")
        print(f"  Optimizer message: {numerical.optimizer_message}")

    return attempts


if __name__ == "__main__":
    main()
