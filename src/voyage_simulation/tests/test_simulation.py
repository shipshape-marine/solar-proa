"""Check the combined force evaluation using predictable geometry."""

from dataclasses import replace
from math import asin, pi, sqrt
import unittest
from unittest.mock import patch

from src.voyage_simulation.inputs import (
    BoatInput,
    EnvironmentInput,
    HullInput,
    NavInput,
    SailInput
)
from src.voyage_simulation import simulation as simulation_module
from src.voyage_simulation.simulation import (
    evaluate_force_residual,
    initialise_simulation,
)
from src.voyage_simulation.vector import BoatVector


class TestForceResidual(unittest.TestCase):
    def setUp(self):
        self.boat = BoatInput(
            sails=(),
            vaka=HullInput(
                draft=0.3,
                submerged_length=10.0,
                wetted_surface_area=20.0,
            ),
            ama=HullInput(0.0, 0.0, 0.0),
        )
        self.environment = EnvironmentInput(
            wind_to_east=0.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.2,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )

    def test_no_sails_returns_backward_skin_friction(self):
        """At 1 m/s, the artificial immersed hull produces 30.75 N drag."""
        boat = BoatInput(
            sails=(),
            vaka=HullInput(
                draft=0.3,
                submerged_length=10.0,
                wetted_surface_area=20.0,
            ),
            ama=HullInput(
                draft=0.0,
                submerged_length=0.0,
                wetted_surface_area=0.0,
            ),
        )

        environment = EnvironmentInput(
            wind_to_east=0.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.225,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )

        result = evaluate_force_residual(
            speed_through_water=1.0,
            heading=0.0,
            target_COG=0.0,
            boat_input=boat,
            environment_input=environment,
        )

        # No sails means no aerodynamic force.
        self.assertEqual(result.sail_force, BoatVector(0.0, 0.0))
        self.assertEqual(result.per_sail_forces, ())

        # Zero sideways motion means zero lateral hull force.
        self.assertAlmostEqual(result.residual.starboard, 0.0, places=9)

        # Re=10^7 and Cf=0.003 give backward resistance of 30.75 N.
        self.assertAlmostEqual(result.residual.forward, -30.75, places=9)
        self.assertEqual(result.residual, result.hull_force)

        # Hull contributions are returned in vaka, ama order.
        vaka_force, ama_force = result.per_hull_forces
        self.assertAlmostEqual(vaka_force.starboard, 0.0, places=9)
        self.assertAlmostEqual(vaka_force.forward, -30.75, places=9)
        self.assertEqual(ama_force, BoatVector(0.0, 0.0))

    def test_sail_force_is_added_to_hull_resistance(self):
        """Combine known sail drive/side force with 30.75 N hull drag."""
        sail = SailInput(
            sail_height=5.0,
            sail_width=2.0,
            reefing_percentage=0.0,
            lift_table=[
                (0.0, 0.0),
                (pi / 2.0, 1.0),
                (pi, 0.0),
            ],
            drag_table=[
                (0.0, 0.2),
                (pi, 0.2),
            ],
        )

        boat = BoatInput(
            sails=(sail,),
            vaka=HullInput(
                draft=0.3,
                submerged_length=10.0,
                wetted_surface_area=20.0,
            ),
            ama=HullInput(0.0, 0.0, 0.0),
        )

        environment = EnvironmentInput(
            wind_to_east=-2.0,
            wind_to_north=1.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.2,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )

        result = evaluate_force_residual(
            speed_through_water=1.0,
            heading=0.0,
            target_COG=0.0,
            boat_input=boat,
            environment_input=environment,
        )

        # Subtracting the boat's northward ground velocity leaves
        # apparent air velocity (-2, 0): wind FROM starboard.
        self.assertAlmostEqual(
            result.velocity_state.apparent_wind_speed, 2.0, places=9
        )
        self.assertAlmostEqual(
            result.velocity_state.apparent_wind_angle, pi / 2.0, places=9
        )

        # Lift drives forward; drag pushes toward port at this AWA.
        self.assertAlmostEqual(result.sail_force.starboard, -4.8, places=9)
        self.assertAlmostEqual(result.sail_force.forward, 24.0, places=9)

        self.assertAlmostEqual(result.hull_force.starboard, 0.0, places=9)
        self.assertAlmostEqual(result.hull_force.forward, -30.75, places=9)

        self.assertAlmostEqual(result.residual.starboard, -4.8, places=9)
        self.assertAlmostEqual(result.residual.forward, -6.75, places=9)

        self.assertEqual(len(result.per_sail_forces), 1)
        self.assertEqual(result.per_sail_forces[0], result.sail_force)

    def test_two_sails_preserve_order_and_combine_with_hull_force(self):
        """A half-reefed second sail contributes half the first sail's force."""
        sail = SailInput(
            sail_height=5.0,
            sail_width=2.0,
            reefing_percentage=0.0,
            lift_table=[
                (0.0, 0.0),
                (pi / 2.0, 1.0),
                (pi, 0.0),
            ],
            drag_table=[
                (0.0, 0.2),
                (pi, 0.2),
            ],
        )
        boat = replace(
            self.boat,
            sails=(sail, replace(sail, reefing_percentage=50.0)),
        )
        environment = replace(
            self.environment,
            wind_to_east=-2.0,
            wind_to_north=1.0,
        )

        result = evaluate_force_residual(
            speed_through_water=1.0,
            heading=0.0,
            target_COG=0.0,
            boat_input=boat,
            environment_input=environment,
        )

        expected = (
            BoatVector(-4.8, 24.0),
            BoatVector(-2.4, 12.0),
        )
        self.assertEqual(len(result.per_sail_forces), 2)
        for actual, expected_force in zip(result.per_sail_forces, expected):
            self.assertAlmostEqual(
                actual.starboard, expected_force.starboard, places=9
            )
            self.assertAlmostEqual(
                actual.forward, expected_force.forward, places=9
            )

        self.assertAlmostEqual(result.sail_force.starboard, -7.2, places=9)
        self.assertAlmostEqual(result.sail_force.forward, 36.0, places=9)
        self.assertAlmostEqual(result.residual.starboard, -7.2, places=9)
        self.assertAlmostEqual(result.residual.forward, 5.25, places=9)

    def test_both_hulls_oppose_sideways_motion(self):
        """Reversing cross-current reverses lateral forces, not forward drag."""
        boat = replace(
            self.boat,
            ama=HullInput(
                draft=0.2,
                submerged_length=10.0,
                wetted_surface_area=10.0,
            ),
        )

        for direction in (-1.0, 1.0):
            with self.subTest(current_direction=direction):
                environment = replace(
                    self.environment,
                    current_to_east=direction * 0.1,
                )
                result = evaluate_force_residual(
                    speed_through_water=sqrt(1.01),
                    heading=0.0,
                    target_COG=0.0,
                    boat_input=boat,
                    environment_input=environment,
                )

                velocity = (
                    result.velocity_state.velocity_through_water_boat_frame
                )
                self.assertAlmostEqual(
                    velocity.starboard, -direction * 0.1, places=9
                )
                self.assertAlmostEqual(velocity.forward, 1.0, places=9)

                vaka_force, ama_force = result.per_hull_forces
                self.assertAlmostEqual(
                    vaka_force.starboard,
                    direction * 14.490596114683,
                    places=9,
                )
                self.assertAlmostEqual(
                    ama_force.starboard,
                    direction * 6.440264939859,
                    places=9,
                )
                self.assertAlmostEqual(vaka_force.forward, -30.75, places=9)
                self.assertAlmostEqual(ama_force.forward, -15.375, places=9)
                self.assertAlmostEqual(
                    result.residual.starboard,
                    direction * 20.930861054542,
                    places=9,
                )
                self.assertAlmostEqual(result.residual.forward, -46.125, places=9)
                self.assertEqual(result.residual, result.hull_force)

                for force in result.per_hull_forces:
                    power = (
                        force.starboard * velocity.starboard
                        + force.forward * velocity.forward
                    )
                    self.assertLess(power, 0.0)

    def test_zero_speed_without_wind_returns_zero_forces(self):
        """The zero-speed path must avoid evaluating the friction logarithm."""
        result = evaluate_force_residual(
            speed_through_water=0.0,
            heading=0.0,
            target_COG=0.0,
            boat_input=self.boat,
            environment_input=self.environment,
        )

        self.assertEqual(result.residual, BoatVector(0.0, 0.0))
        self.assertEqual(result.sail_force, BoatVector(0.0, 0.0))
        self.assertEqual(result.hull_force, BoatVector(0.0, 0.0))
        self.assertIsNone(result.velocity_state.course_through_water)
        self.assertIsNone(result.velocity_state.leeway_angle)

    def test_nonpositive_ground_progress_does_not_prevent_force_evaluation(self):
        """The later solver—not this evaluator—requires positive progress."""
        for current_north in (-1.0, -2.0):
            with self.subTest(current_north=current_north):
                environment = replace(
                    self.environment,
                    current_to_north=current_north,
                )
                result = evaluate_force_residual(
                    speed_through_water=1.0,
                    heading=0.0,
                    target_COG=0.0,
                    boat_input=self.boat,
                    environment_input=environment,
                )

                ground = result.velocity_state.velocity_over_ground_enu
                self.assertAlmostEqual(ground.east, 0.0, places=9)
                self.assertAlmostEqual(
                    ground.north, 1.0 + current_north, places=9
                )
                self.assertAlmostEqual(result.residual.starboard, 0.0, places=9)
                self.assertAlmostEqual(result.residual.forward, -30.75, places=9)

    def test_invalid_candidates_raise_instead_of_returning_zero(self):
        """Navigation-domain and force-model errors must reach the caller."""
        cases = (
            ("negative speed", -1.0, 0.0, 0.0, self.environment),
            ("nonfinite speed", float("nan"), 0.0, 0.0, self.environment),
            ("nonfinite heading", 1.0, float("nan"), 0.0, self.environment),
            ("nonfinite target", 1.0, 0.0, float("inf"), self.environment),
            (
                "insufficient cross-current cancellation",
                1.0,
                0.0,
                0.0,
                replace(self.environment, current_to_east=2.0),
            ),
            ("reverse hull motion", 1.0, pi, 0.0, self.environment),
        )

        for name, speed, heading, target, environment in cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError):
                    evaluate_force_residual(
                        speed_through_water=speed,
                        heading=heading,
                        target_COG=target,
                        boat_input=self.boat,
                        environment_input=environment,
                    )

    def test_component_errors_propagate(self):
        """Component-model errors must reach the caller unchanged."""
        with patch.object(
            simulation_module,
            "calculate_total_sail_forces",
            side_effect=ValueError("component failure"),
        ):
            with self.assertRaisesRegex(ValueError, "component failure"):
                evaluate_force_residual(
                    speed_through_water=1.0,
                    heading=0.0,
                    target_COG=0.0,
                    boat_input=self.boat,
                    environment_input=self.environment,
                )

    def test_nonfinite_residual_components_are_rejected(self):
        """Injected invalid force outputs exercise the final finite guard."""
        for value in (float("nan"), float("inf"), -float("inf")):
            for component in ("starboard", "forward"):
                with self.subTest(value=value, component=component):
                    invalid_force = (
                        BoatVector(value, 0.0)
                        if component == "starboard"
                        else BoatVector(0.0, value)
                    )

                    with patch.object(
                        simulation_module,
                        "calculate_total_sail_forces",
                        return_value=(invalid_force, ()),
                    ):
                        with self.assertRaisesRegex(
                            ValueError, "must be finite"
                        ):
                            evaluate_force_residual(
                                speed_through_water=1.0,
                                heading=0.0,
                                target_COG=0.0,
                                boat_input=self.boat,
                                environment_input=self.environment,
                            )

    def test_one_shared_velocity_state_is_used(self):
        """Wrap real functions to inspect calls without replacing the physics."""
        with (
            patch.object(
                simulation_module,
                "calculate_velocity_state",
                wraps=simulation_module.calculate_velocity_state,
            ) as velocity_mock,
            patch.object(
                simulation_module,
                "calculate_total_sail_forces",
                wraps=simulation_module.calculate_total_sail_forces,
            ) as sail_mock,
            patch.object(
                simulation_module,
                "calculate_total_hull_forces",
                wraps=simulation_module.calculate_total_hull_forces,
            ) as hull_mock,
        ):
            result = evaluate_force_residual(
                speed_through_water=1.0,
                heading=0.0,
                target_COG=0.0,
                boat_input=self.boat,
                environment_input=self.environment,
            )

        velocity_mock.assert_called_once()
        sail_mock.assert_called_once()
        hull_mock.assert_called_once()
        self.assertIs(
            sail_mock.call_args.kwargs["velocity_state"],
            result.velocity_state,
        )
        self.assertIs(
            hull_mock.call_args.kwargs["boat_water_velocity"],
            result.velocity_state.velocity_through_water_boat_frame,
        )
        self.assertEqual(len(result.residual), 2)


class TestInitialiseSimulation(unittest.TestCase):
    def setUp(self):
        self.navigation = NavInput(
            current_latitude=0.0,
            current_longitude=0.0,
            target_latitude=0.01,
            target_longitude=0.0,
        )
        self.environment = EnvironmentInput(
            wind_to_east=0.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.2,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )

    def test_no_current_initial_speed_respects_upper_bound(self):
        """Start at 1 m/s, or the upper bound when it is lower."""
        for maximum, expected_speed in ((5.0, 1.0), (0.5, 0.5)):
            with self.subTest(maximum_speed=maximum):
                bounds, guess = initialise_simulation(
                    self.navigation,
                    self.environment,
                    maximum_speed=maximum,
                    speed_margin=0.01,
                )

                self.assertEqual(bounds, (0.01, maximum))
                self.assertEqual(guess, (expected_speed, 0.0))

    def test_current_determines_minimum_speed_and_initial_heading(self):
        """Cancel eastward current and overcome southward current."""
        environment = replace(
            self.environment,
            current_to_east=1.0,
            current_to_north=-2.0,
        )

        bounds, guess = initialise_simulation(
            self.navigation,
            environment,
            maximum_speed=5.0,
            speed_margin=0.01,
        )

        expected_minimum = sqrt(5.0) + 0.01
        self.assertAlmostEqual(bounds[0], expected_minimum, places=12)
        self.assertEqual(bounds[1], 5.0)
        self.assertAlmostEqual(guess[0], expected_minimum, places=12)
        self.assertAlmostEqual(
            guess[1], -asin(1.0 / expected_minimum), places=12
        )

    def test_rejects_invalid_search_settings(self):
        """Reject invalid margins, maxima, and empty speed intervals."""
        cases = {
            "maximum_speed": (
                0.0, -1.0, 0.005, 0.01,
                float("nan"), float("inf"), -float("inf"),
            ),
            "speed_margin": (
                0.0, -0.01,
                float("nan"), float("inf"), -float("inf"),
            ),
        }

        for name, values in cases.items():
            for value in values:
                settings = {
                    "maximum_speed": 5.0,
                    "speed_margin": 0.01,
                }
                settings[name] = value

                with self.subTest(setting=name, value=value):
                    with self.assertRaises(ValueError):
                        initialise_simulation(
                            self.navigation,
                            self.environment,
                            **settings,
                        )

    def test_initial_heading_uses_waypoint_direction(self):
        """With no current, follow waypoint bearings in all eight directions."""
        # Cardinal bearings are known independently. Equal latitude/longitude
        # offsets do not give exact 45-degree bearings on a sphere, so diagonal
        # cases check that initialization uses NavInput's target bearing.
        cases = (
            ("north", 0.01, 0.0, 0.0),
            ("northeast", 0.01, 0.01, None),
            ("east", 0.0, 0.01, pi / 2.0),
            ("southeast", -0.01, 0.01, None),
            ("south", -0.01, 0.0, pi),
            ("southwest", -0.01, -0.01, None),
            ("west", 0.0, -0.01, 3.0 * pi / 2.0),
            ("northwest", 0.01, -0.01, None),
        )

        for direction, latitude, longitude, expected in cases:
            with self.subTest(direction=direction):
                navigation = replace(
                    self.navigation,
                    target_latitude=latitude,
                    target_longitude=longitude,
                )
                expected_heading = (
                    navigation.target_COG() if expected is None else expected
                )

                bounds, guess = initialise_simulation(
                    navigation,
                    self.environment,
                    maximum_speed=5.0,
                    speed_margin=0.01,
                )

                self.assertEqual(bounds, (0.01, 5.0))
                self.assertEqual(guess[0], 1.0)
                self.assertAlmostEqual(guess[1], expected_heading, places=12)

    def test_position_inside_arrival_radius_needs_no_initialization(self):
        """Do not initialize when already inside the waypoint arrival radius."""
        navigation = replace(
            self.navigation,
            target_latitude=0.00001,  # Approximately 1.1 m north.
            arrival_radius=2.0,
        )

        with self.assertRaisesRegex(ValueError, "arrival radius"):
            initialise_simulation(
                navigation,
                self.environment,
                maximum_speed=5.0,
                speed_margin=0.01,
            )


if __name__ == "__main__":
    unittest.main()
