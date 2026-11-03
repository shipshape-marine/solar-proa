"""Exercise the real solver and provisional RP2 force models.

Run from the repository root:
    python -B -m src.voyage_simulation.example_equilibrium

This is an integration example, not validated RP2 performance.
"""

import json
from math import degrees
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from src.voyage_simulation.coefficients import load_coefficient_dataset
from src.voyage_simulation.hull_inputs import load_hull_inputs
from src.voyage_simulation.inputs import (
    BoatInput,
    EnvironmentInput,
    NavInput,
    SailInput,
)
from src.voyage_simulation.simulation import (
    EquilibriumAttempt,
    evaluate_force_residual,
    solve_waypoint_equilibria,
)


def main() -> tuple[EquilibriumAttempt, ...]:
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

    # Example conditions: air moving west at 5 m/s, no current.
    environment = EnvironmentInput(
        wind_to_east=-0.0, # air moving westward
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

    attempts = solve_waypoint_equilibria(
        boat_input=boat,
        environment_input=environment,
        nav_input=navigation,
        maximum_speed=10.0,       # Numerical cap, not predicted maximum speed.
        speed_margin=0.01,
        heading_margin=0.01,
        force_scale=100.0,
        force_tolerance=1.0,
        max_nfev=200,
    )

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

    # # This diagnostic is specifically for the example's zero-current case:
    # # CTW = target COG, and heading = CTW - leeway.
    # target_cog = navigation.target_COG()

    # speeds = np.linspace(0.1, 8.0, 100)
    # leeway_degrees = np.linspace(-65.0, 65.0, 131)

    # starboard_residual = np.empty((len(leeway_degrees), len(speeds)))
    # forward_residual = np.empty_like(starboard_residual)

    # for row, leeway_deg in enumerate(leeway_degrees):
    #     heading = target_cog - np.radians(leeway_deg)

    #     for column, speed in enumerate(speeds):
    #         evaluation = evaluate_force_residual(
    #             speed_through_water=float(speed),
    #             heading=float(heading),
    #             target_COG=target_cog,
    #             boat_input=boat,
    #             environment_input=environment,
    #         )
    #         starboard_residual[row, column] = evaluation.residual.starboard
    #         forward_residual[row, column] = evaluation.residual.forward

    # fig, ax = plt.subplots()

    # side_contour = ax.contour(
    #     speeds, leeway_degrees, starboard_residual,
    #     levels=[0.0], colors="blue",
    # )
    # drive_contour = ax.contour(
    #     speeds, leeway_degrees, forward_residual,
    #     levels=[0.0], colors="red",
    # )

    # ax.clabel(side_contour, fmt={0.0: "Side force = 0"})
    # ax.clabel(drive_contour, fmt={0.0: "Forward force = 0"})
    # ax.set_xlabel("Speed through water (m/s)")
    # ax.set_ylabel("Leeway (degrees)")
    # ax.set_title("Provisional force-balance map—not validated performance")
    # ax.grid()
    # plt.show()

    return attempts


if __name__ == "__main__":
    main()
