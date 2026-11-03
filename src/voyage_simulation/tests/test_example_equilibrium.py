"""Check the numerical pipeline using prepared RP2 inputs.

This does not validate RP2 performance or physical model applicability.
"""

import json
from datetime import datetime, timedelta, timezone
from math import radians
from pathlib import Path
import unittest

from src.voyage_simulation.coefficients import load_coefficient_dataset
from src.voyage_simulation.hull_inputs import load_hull_inputs
from src.voyage_simulation.inputs import (
    BoatInput,
    EnvironmentInput,
    NavInput,
    SailInput,
)
from src.voyage_simulation.simulation import (
    select_equilibrium_candidate,
    solve_waypoint_equilibrium,
    solve_waypoint_equilibria,
)
from src.voyage_simulation.vector import wrap_angle
from src.voyage_simulation.voyage import simulate_leg


class TestRP2EquilibriumIntegration(unittest.TestCase):
    def test_real_pipeline_returns_a_balanced_positive_progress_candidate(self):
        """Exercise production loaders, forces and optimizer without mocks."""
        module_directory = Path(__file__).resolve().parents[1]
        repository_directory = module_directory.parents[1]

        design = json.loads(
            (repository_directory / "constant/boat/rp2.json").read_text(
                encoding="utf-8"
            )
        )
        hulls = load_hull_inputs(
            module_directory / "mock_inputs/rp2.closehaul.hulls.test.json"
        )
        coefficients = load_coefficient_dataset(
            module_directory / "constants/coefficients.json"
        )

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
        environment = EnvironmentInput(
            wind_to_east=-5.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.225,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )
        navigation = NavInput(
            current_latitude=0.0,
            current_longitude=0.0,
            target_latitude=0.01,
            target_longitude=0.0,
        )

        force_tolerance = 1.0  # N per component

        for maximum_speed in (5.0, 8.0, 10.0):
            with self.subTest(maximum_speed_m_per_s=maximum_speed):
                attempts = solve_waypoint_equilibria(
                    boat_input=boat,
                    environment_input=environment,
                    nav_input=navigation,
                    maximum_speed=maximum_speed,
                    speed_margin=0.01,
                    heading_margin=0.01,
                    force_scale=100.0,
                    force_tolerance=force_tolerance,
                    max_nfev=200,
                )

                selected_index = select_equilibrium_candidate(attempts)
                self.assertIsNotNone(
                    selected_index,
                    "No balanced, positive-progress candidate was found.",
                )

                candidate = attempts[selected_index].result
                numerical = candidate.equilibrium_result

                self.assertTrue(numerical.force_balance_satisfied)
                self.assertGreater(candidate.velocity_made_good, 0.0)
                self.assertGreater(numerical.speed_through_water, 0.0)
                self.assertLessEqual(
                    numerical.speed_through_water,
                    maximum_speed,
                )

                for axis, component in zip(
                    ("starboard", "forward"),
                    candidate.force_evaluation.residual,
                    strict=True,
                ):
                    with self.subTest(axis=axis):
                        self.assertLessEqual(
                            abs(component),
                            force_tolerance,
                        )

        # Starting guesses only—not prescribed boat performance.
        starting_guesses = (
            (
                "lower_speed",
                (
                    (2.5, radians(50.0)),
                    (2.8, radians(55.0)),
                    (3.1, radians(60.0)),
                ),
            ),
            (
                "higher_speed",
                (
                    (7.0, radians(10.0)),
                    (7.5, radians(15.0)),
                    (7.9, radians(20.0)),
                ),
            ),
        )

        # Numerical agreement tolerances, not physical accuracy.
        speed_tolerance = 0.001  # m/s
        heading_tolerance = 0.001  # rad
        references = {}

        for branch, guesses in starting_guesses:
            candidates = []

            for guess in guesses:
                with self.subTest(branch=branch, initial_guess=guess):
                    candidate = solve_waypoint_equilibrium(
                        boat_input=boat,
                        environment_input=environment,
                        nav_input=navigation,
                        maximum_speed=8.0,
                        speed_margin=0.01,
                        heading_margin=0.01,
                        initial_guess=guess,
                        force_scale=100.0,
                        force_tolerance=force_tolerance,
                        max_nfev=200,
                    )

                    self.assertTrue(
                        candidate.equilibrium_result.force_balance_satisfied
                    )
                    self.assertGreater(
                        candidate.velocity_made_good, 0.0
                    )

                    for component in candidate.force_evaluation.residual:
                        self.assertLessEqual(
                            abs(component), force_tolerance
                        )

                    candidates.append(candidate)

            reference = candidates[0]
            references[branch] = reference

            for candidate in candidates[1:]:
                with self.subTest(
                    branch=branch,
                    comparison_heading=candidate.heading,
                ):
                    self.assertAlmostEqual(
                        candidate.equilibrium_result.speed_through_water,
                        reference.equilibrium_result.speed_through_water,
                        delta=speed_tolerance,
                    )
                    self.assertLessEqual(
                        abs(wrap_angle(
                            candidate.heading - reference.heading
                        )),
                        heading_tolerance,
                    )

        # Verify that the two starting regions recovered different branches.
        # 5 m/s is the earlier search cap, not a physical validity threshold.
        self.assertLess(
            references["lower_speed"].equilibrium_result.speed_through_water,
            5.0,
        )
        self.assertGreater(
            references["higher_speed"].equilibrium_result.speed_through_water,
            5.0,
        )

        start = datetime(
            2026, 10, 21, 0, 0,
            tzinfo=timezone.utc,
        )

        result = simulate_leg(
            boat_input=boat,
            environment_input=environment,
            nav_input=navigation,
            maximum_speed=8.0,
            speed_margin=0.01,
            heading_margin=0.01,
            start_time=start,
            force_scale=100.0,
            force_tolerance=force_tolerance,
            max_nfev=200,
        )

        self.assertEqual(result.status, "EXPLORATORY_EQUILIBRIUM")
        self.assertEqual(
            result.start_position, navigation.current_position()
        )
        self.assertEqual(
            result.target_position, navigation.target_position()
        )
        self.assertIsNotNone(result.selected_attempt_index)

        candidate = result.attempts[
            result.selected_attempt_index
        ].result

        self.assertTrue(
            candidate.equilibrium_result.force_balance_satisfied
        )
        for component in candidate.force_evaluation.residual:
            self.assertLessEqual(abs(component), force_tolerance)

        ground = result.ground_velocity

        # This fixture targets north: eastward velocity is cross-track,
        # and northward velocity is progress toward the waypoint.
        self.assertAlmostEqual(ground.east, 0.0, delta=1e-9)
        self.assertGreater(ground.north, 0.0)
        self.assertAlmostEqual(
            result.duration_seconds,
            navigation.distance_to_target() / ground.north,
        )

        self.assertEqual(result.start_time, start)
        self.assertEqual(
            result.estimated_arrival_time,
            start + timedelta(seconds=result.duration_seconds),
        )
