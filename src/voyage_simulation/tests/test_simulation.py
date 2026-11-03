"""Check the combined force evaluation using predictable geometry."""

from dataclasses import replace
import json
from math import asin, hypot, pi, radians, sqrt
from pathlib import Path
import unittest
from unittest.mock import patch

from src.voyage_simulation.coefficients import load_coefficient_dataset
from src.voyage_simulation.hull_inputs import load_hull_inputs
from src.voyage_simulation.inputs import (
    BoatInput,
    EnvironmentInput,
    HullInput,
    NavInput,
    SailInput
)
from src.voyage_simulation import simulation as simulation_module
from src.voyage_simulation.equilibrium import EquilibriumResult
from src.voyage_simulation.simulation import (
    evaluate_force_residual,
    initialise_simulation,
    generate_equilibrium_guesses,
    solve_waypoint_equilibrium,
    solve_waypoint_equilibria,
    EquilibriumAttempt,
    group_equilibrium_candidates,
    select_equilibrium_candidate,
    diagnose_equilibrium_bounds,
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

    def test_current_determines_minimum_speed_with_zero_initial_offset(self):
        """Account for current while initializing heading equal to CTW."""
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
        self.assertEqual(guess[1], 0.0)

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

    def test_initial_offset_is_zero_for_all_waypoint_directions(self):
        """Initialize zero offset regardless of the waypoint direction."""
        cases = (
            ("north", 0.01, 0.0),
            ("northeast", 0.01, 0.01),
            ("east", 0.0, 0.01),
            ("southeast", -0.01, 0.01),
            ("south", -0.01, 0.0),
            ("southwest", -0.01, -0.01),
            ("west", 0.0, -0.01),
            ("northwest", 0.01, -0.01),
        )

        for direction, latitude, longitude in cases:
            with self.subTest(direction=direction):
                navigation = replace(
                    self.navigation,
                    target_latitude=latitude,
                    target_longitude=longitude,
                )
                bounds, guess = initialise_simulation(
                    navigation,
                    self.environment,
                    maximum_speed=5.0,
                    speed_margin=0.01,
                )

                self.assertEqual(bounds, (0.01, 5.0))
                self.assertEqual(guess, (1.0, 0.0))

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


class TestWaypointEquilibrium(unittest.TestCase):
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
            current_to_east=1.0,
            current_to_north=0.0,
            air_density=1.2,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )
        self.boat = BoatInput(
            sails=(),
            vaka=HullInput(0.3, 10.0, 20.0),
            ama=HullInput(0.0, 0.0, 0.0),
        )
        self.settings = {
            "maximum_speed": 5.0,
            "speed_margin": 0.01,
            "heading_margin": 0.01,
        }

    @staticmethod
    def controlled_solver(**kwargs):
        """Evaluate real callbacks at navigation-valid controlled candidates."""
        for speed in (2.5, 3.0):
            if not kwargs["speed_bounds"][0] <= speed <= kwargs["speed_bounds"][1]:
                raise AssertionError("Controlled candidate violates speed bounds")
        kwargs["residual_function"](2.5, 0.1)
        residual = kwargs["residual_function"](3.0, 0.1)
        return EquilibriumResult(
            speed_through_water=3.0,
            heading_offset=0.1,
            residual=residual,
            force_balance_satisfied=False,
            optimizer_success=True,
            optimizer_status=1,
            optimizer_message="Controlled unbalanced test candidate",
            optimizer_nfev=2,
            residual_evaluations=2,
        )

    def run_candidate(self, *, environment=None, navigation=None, **settings):
        """Use real navigation/forces, replacing only the numerical solver."""
        return solve_waypoint_equilibrium(
            self.boat,
            self.environment if environment is None else environment,
            self.navigation if navigation is None else navigation,
            **(self.settings | settings),
        )

    def test_callback_and_final_diagnostics_use_candidate_ctw(self):
        """Recalculate CTW at each speed and independently check final forces."""
        with (
            patch.object(
                simulation_module, "solve_equilibrium",
                side_effect=self.controlled_solver,
            ) as solver,
            patch.object(
                simulation_module, "evaluate_force_residual",
                wraps=evaluate_force_residual,
            ) as evaluator,
        ):
            result = self.run_candidate()

        self.assertEqual(evaluator.call_count, 3)
        for call, speed in zip(evaluator.call_args_list, (2.5, 3.0, 3.0)):
            self.assertEqual(call.kwargs["speed_through_water"], speed)
            self.assertAlmostEqual(
                call.kwargs["heading"], -asin(1.0 / speed) + 0.1, places=12
            )

        expected_heading = -asin(1.0 / 3.0) + 0.1
        expected = evaluate_force_residual(
            speed_through_water=3.0,
            heading=expected_heading,
            target_COG=0.0,
            boat_input=self.boat,
            environment_input=self.environment,
        )
        self.assertEqual(result.force_evaluation, expected)
        self.assertNotEqual(expected.residual, BoatVector(0.0, 0.0))
        self.assertEqual(result.equilibrium_result.residual, expected.residual)
        self.assertFalse(result.equilibrium_result.force_balance_satisfied)
        self.assertAlmostEqual(result.heading, expected_heading, places=12)
        self.assertAlmostEqual(result.velocity_made_good, sqrt(8.0), places=12)
        kwargs = solver.call_args.kwargs
        self.assertEqual(kwargs["speed_bounds"], (1.01, 5.0))
        self.assertEqual(kwargs["initial_guess"], (1.01, 0.0))
        self.assertEqual(
            kwargs["heading_offset_bounds"],
            (-pi / 2 + 0.01, pi / 2 - 0.01),
        )

    def test_previous_speed_below_new_minimum_is_raised(self):
        """Raise the guess, retaining the new navigation bounds and offset."""
        environment = replace(self.environment, current_to_north=-2.0)
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ) as solver:
            for supplied_speed in (0.0, 1.0):
                with self.subTest(speed=supplied_speed):
                    self.run_candidate(
                        environment=environment,
                        initial_guess=(supplied_speed, 0.2),
                    )
                    kwargs = solver.call_args.kwargs
                    minimum = sqrt(5.0) + 0.01
                    self.assertAlmostEqual(kwargs["speed_bounds"][0], minimum)
                    self.assertEqual(kwargs["speed_bounds"][1], 5.0)
                    self.assertAlmostEqual(kwargs["initial_guess"][0], minimum)
                    self.assertEqual(kwargs["initial_guess"][1], 0.2)

    def test_valid_supplied_guess_reaches_solver_unchanged(self):
        """Preserve guesses inside bounds, including offset endpoints."""
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ) as solver:
            for offset in (0.2, -pi / 2 + 0.01, pi / 2 - 0.01):
                with self.subTest(offset=offset):
                    guess = (2.0, offset)
                    self.run_candidate(initial_guess=guess)
                    self.assertEqual(solver.call_args.kwargs["initial_guess"], guess)

    def test_speed_above_maximum_is_rejected_before_solver(self):
        """Do not clip the supplied speed or enlarge the upper bound."""
        with patch.object(simulation_module, "solve_equilibrium") as solver:
            with self.assertRaisesRegex(ValueError, "exceeds the upper search limit"):
                self.run_candidate(initial_guess=(5.01, 0.0))
            solver.assert_not_called()

    def test_invalid_initial_guesses_are_rejected_before_solver(self):
        """Reject negative STW, nonfinite values, and both outside offsets."""
        cases = [(-0.1, 0.0)]
        for value in (float("nan"), float("inf"), -float("inf")):
            cases.extend(((value, 0.0), (2.0, value)))
        limit = pi / 2 - self.settings["heading_margin"]
        cases.extend(((2.0, -limit - 1e-6), (2.0, limit + 1e-6)))
        with patch.object(simulation_module, "solve_equilibrium") as solver:
            for guess in cases:
                with self.subTest(guess=guess):
                    with self.assertRaises(ValueError):
                        self.run_candidate(initial_guess=guess)
            solver.assert_not_called()

    def test_no_speed_interval_is_rejected_before_solver(self):
        """Reject maximum speed equal to or below the navigation minimum."""
        with patch.object(simulation_module, "solve_equilibrium") as solver:
            for maximum in (1.01, 1.0):
                with self.subTest(maximum=maximum):
                    with self.assertRaisesRegex(
                        ValueError, "calculated minimum navigation speed"
                    ):
                        self.run_candidate(maximum_speed=maximum)
            solver.assert_not_called()

    def test_no_current_uses_default_guess_and_target_heading(self):
        """No current gives a 1 m/s starting guess and heading=COG+offset."""
        environment = replace(self.environment, current_to_east=0.0)
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ) as solver:
            result = self.run_candidate(environment=environment)
        self.assertEqual(solver.call_args.kwargs["initial_guess"], (1.0, 0.0))
        self.assertAlmostEqual(result.heading, 0.1, places=12)
        self.assertAlmostEqual(result.velocity_made_good, 3.0, places=12)

    def test_eastward_waypoint_uses_nonzero_target_bearing(self):
        """Reconstruct heading and project VMG along an eastward target."""
        navigation = replace(
            self.navigation, target_latitude=0.0, target_longitude=0.01
        )
        environment = replace(self.environment, current_to_east=0.0)
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ):
            result = self.run_candidate(
                environment=environment, navigation=navigation
            )
        self.assertAlmostEqual(result.heading, pi / 2 + 0.1, places=12)
        self.assertAlmostEqual(result.velocity_made_good, 3.0, places=12)
        ground = result.force_evaluation.velocity_state.velocity_over_ground_enu
        self.assertAlmostEqual(ground.east, 3.0, places=12)
        self.assertAlmostEqual(ground.north, 0.0, places=12)

    def test_invalid_settings_are_rejected_before_solver(self):
        """Check heading margin directly and speed settings via initialization."""
        cases = {
            "heading_margin": (0.0, -0.01, pi / 2, pi),
            "maximum_speed": (0.0, -1.0),
            "speed_margin": (0.0, -0.01),
        }
        with patch.object(simulation_module, "solve_equilibrium") as solver:
            for name, values in cases.items():
                for value in (*values, float("nan"), float("inf"), -float("inf")):
                    with self.subTest(setting=name, value=value):
                        with self.assertRaises(ValueError):
                            self.run_candidate(**{name: value})
            solver.assert_not_called()

    def test_positive_ground_progress_requires_finite_positive_vmg(self):
        """Only finite VMG greater than zero counts as positive progress."""
        with patch.object(
            simulation_module,
            "solve_equilibrium",
            side_effect=self.controlled_solver,
        ):
            result = self.run_candidate()

        cases = (
            (2.0, True),
            (1e-12, True),
            (0.0, False),
            (-1.0, False),
            (float("nan"), False),
            (float("inf"), False),
            (-float("inf"), False),
        )

        for vmg, expected in cases:
            with self.subTest(velocity_made_good=vmg):
                candidate = replace(result, velocity_made_good=vmg)
                self.assertEqual(
                    candidate.has_positive_ground_progress,
                    expected,
                )

    def test_explicit_solver_settings_are_forwarded(self):
        """Pass numerical settings through without substituting defaults."""
        settings = {
            "force_scale": 250.0,
            "force_tolerance": 0.25,
            "max_nfev": 37,
            "diff_step": 0.002,
        }
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ) as solver:
            self.run_candidate(**settings)
        for name, value in settings.items():
            with self.subTest(setting=name):
                self.assertEqual(solver.call_args.kwargs[name], value)


    def test_multiple_attempts_preserve_guesses_settings_and_candidates(self):
        """Retain every candidate and forward each guess and solver setting."""
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ):
            candidate = self.run_candidate()
        numerical_settings = {
            "force_scale": 250.0,
            "force_tolerance": 0.25,
            "max_nfev": 37,
            "diff_step": 0.002,
        }
        with patch.object(
            simulation_module, "solve_waypoint_equilibrium",
            return_value=candidate,
        ) as solve_one:
            attempts = solve_waypoint_equilibria(
                self.boat, self.environment, self.navigation,
                **self.settings, **numerical_settings,
            )
        expected_guesses = (
            (1.01, 0.0),
            *generate_equilibrium_guesses(
                (1.01, 5.0), (-pi / 2 + 0.01, pi / 2 - 0.01)
            ),
        )
        self.assertEqual(len(attempts), 10)
        self.assertEqual(solve_one.call_count, 10)
        for attempt, call, guess in zip(
            attempts, solve_one.call_args_list, expected_guesses
        ):
            with self.subTest(guess=guess):
                self.assertEqual(attempt.initial_guess, guess)
                self.assertEqual(call.kwargs["initial_guess"], guess)
                self.assertIs(attempt.result, candidate)
                self.assertIsNone(attempt.error_message)
                self.assertIs(call.kwargs["boat_input"], self.boat)
                self.assertIs(call.kwargs["environment_input"], self.environment)
                self.assertIs(call.kwargs["nav_input"], self.navigation)
                for name, value in (self.settings | numerical_settings).items():
                    self.assertEqual(call.kwargs[name], value)
                self.assertFalse(
                    attempt.result.equilibrium_result.force_balance_satisfied
                )

    def test_multiple_attempts_continue_after_value_error(self):
        """Retain an attempt error and continue to later guesses."""
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ):
            candidate = self.run_candidate()
        outcomes = [ValueError("Controlled force-model error"), *([candidate] * 9)]
        with patch.object(
            simulation_module, "solve_waypoint_equilibrium",
            side_effect=outcomes,
        ) as solve_one:
            attempts = solve_waypoint_equilibria(
                self.boat, self.environment, self.navigation, **self.settings
            )
        self.assertEqual(solve_one.call_count, 10)
        self.assertIsNone(attempts[0].result)
        self.assertEqual(attempts[0].error_message, "Controlled force-model error")
        for attempt in attempts[1:]:
            self.assertIs(attempt.result, candidate)
            self.assertIsNone(attempt.error_message)

    def test_multiple_attempts_remove_duplicate_guesses(self):
        """Run each exact starting guess only once, preserving order."""
        with (
            patch.object(
                simulation_module, "generate_equilibrium_guesses",
                return_value=((1.01, 0.0), (2.0, 0.1), (2.0, 0.1)),
            ),
            patch.object(
                simulation_module, "solve_waypoint_equilibrium",
                side_effect=ValueError("Controlled error"),
            ) as solve_one,
        ):
            attempts = solve_waypoint_equilibria(
                self.boat, self.environment, self.navigation, **self.settings
            )
        self.assertEqual(solve_one.call_count, 2)
        self.assertEqual(
            tuple(attempt.initial_guess for attempt in attempts),
            ((1.01, 0.0), (2.0, 0.1)),
        )

    def test_multiple_attempts_propagate_unexpected_errors(self):
        """Do not swallow errors outside the recorded ValueError policy."""
        with patch.object(
            simulation_module, "solve_waypoint_equilibrium",
            side_effect=RuntimeError("Unexpected failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Unexpected failure"):
                solve_waypoint_equilibria(
                    self.boat, self.environment, self.navigation, **self.settings
                )


    def grouping_candidate(self, speed=3.0, heading=0.0):
        """Create synthetic metadata for testing grouping, not physical roots."""
        with patch.object(
            simulation_module, "solve_equilibrium",
            side_effect=self.controlled_solver,
        ):
            candidate = self.run_candidate()
        return replace(
            candidate,
            heading=heading,
            equilibrium_result=replace(
                candidate.equilibrium_result,
                speed_through_water=speed,
                force_balance_satisfied=True,
            ),
        )

    def group_test_candidates(self, *candidates, **tolerances):
        """Wrap synthetic candidates in their original attempt records."""
        attempts = tuple(
            EquilibriumAttempt((1.0, 0.0), candidate, None)
            for candidate in candidates
        )
        settings = {"speed_tolerance": 0.01, "heading_tolerance": 0.001}
        return group_equilibrium_candidates(attempts, **(settings | tolerances))

    def test_grouping_combines_nearby_candidates_and_retains_distinct_ones(self):
        """Nearby states share a group; different speed or heading does not."""
        self.assertEqual(
            self.group_test_candidates(
                self.grouping_candidate(3.0, 0.0),
                self.grouping_candidate(3.005, 0.0005),
                self.grouping_candidate(4.0, 0.0),
                self.grouping_candidate(3.0, 0.2),
            ),
            ((0, 1), (2,), (3,)),
        )

    def test_grouping_handles_heading_wraparound(self):
        """Equivalent headings near north or separated by full turns match."""
        for first, second in (
            (0.0002, 2 * pi - 0.0002),
            (-0.0002, 0.0002),
            (0.2, 0.2 + 4 * pi),
        ):
            with self.subTest(first=first, second=second):
                self.assertEqual(
                    self.group_test_candidates(
                        self.grouping_candidate(heading=first),
                        self.grouping_candidate(heading=second),
                    ),
                    ((0, 1),),
                )

    def test_grouping_excludes_failed_unbalanced_and_nonprogress_candidates(self):
        """Excluded attempts remain in the input and original indices survive."""
        candidate = self.grouping_candidate()
        unbalanced = replace(
            candidate,
            equilibrium_result=replace(
                candidate.equilibrium_result, force_balance_satisfied=False
            ),
        )
        excluded = tuple(
            replace(candidate, velocity_made_good=value)
            for value in (
                0.0, -1.0, float("nan"), float("inf"), -float("inf")
            )
        )
        attempts = (
            EquilibriumAttempt((1.0, 0.0), None, "Controlled error"),
            EquilibriumAttempt((1.0, 0.0), unbalanced, None),
            *(EquilibriumAttempt((1.0, 0.0), item, None) for item in excluded),
            EquilibriumAttempt((1.0, 0.0), candidate, None),
        )
        self.assertEqual(
            group_equilibrium_candidates(
                attempts, speed_tolerance=0.01, heading_tolerance=0.001
            ),
            ((7,),),
        )
        self.assertIs(attempts[7].result, candidate)
        self.assertEqual(attempts[0].error_message, "Controlled error")
        self.assertEqual(
            group_equilibrium_candidates(
                attempts[:-1], speed_tolerance=0.01, heading_tolerance=0.001
            ),
            (),
        )

    def test_grouping_does_not_merge_chains(self):
        """Every pair in a group must satisfy speed and heading tolerances."""
        cases = (
            ((3.0, 0.0), (3.007, 0.0), (3.014, 0.0)),
            ((3.0, 0.0), (3.0, 0.0007), (3.0, 0.0014)),
        )
        for states in cases:
            with self.subTest(states=states):
                self.assertEqual(
                    self.group_test_candidates(
                        *(self.grouping_candidate(*state) for state in states)
                    ),
                    ((0, 1), (2,)),
                )

    def test_grouping_tolerance_boundaries_are_inclusive(self):
        """Accept exact tolerance equality; reject a larger difference."""
        for speed, heading, expected in (
            (3.125, 0.0, ((0, 1),)),
            (3.0, 0.125, ((0, 1),)),
            (3.126, 0.0, ((0,), (1,))),
            (3.0, 0.126, ((0,), (1,))),
        ):
            with self.subTest(speed=speed, heading=heading):
                self.assertEqual(
                    self.group_test_candidates(
                        self.grouping_candidate(),
                        self.grouping_candidate(speed, heading),
                        speed_tolerance=0.125,
                        heading_tolerance=0.125,
                    ),
                    expected,
                )

    def test_grouping_retains_all_identical_candidates(self):
        """Grouping preserves member indices, including exact repeats."""
        candidate = self.grouping_candidate()
        self.assertEqual(self.group_test_candidates(candidate), ((0,),))
        self.assertEqual(
            self.group_test_candidates(candidate, candidate, candidate),
            ((0, 1, 2),),
        )

    def test_grouping_preserves_group_and_member_input_order(self):
        """A later match joins its earlier group without renumbering attempts."""
        self.assertEqual(
            self.group_test_candidates(
                self.grouping_candidate(4.0, 0.0),
                self.grouping_candidate(3.0, 0.0),
                self.grouping_candidate(4.005, 0.0005),
            ),
            ((0, 2), (1,)),
        )

    def test_grouping_uses_force_acceptance_not_optimizer_success(self):
        """An accepted force balance can survive an unsuccessful optimizer flag."""
        candidate = self.grouping_candidate()
        candidate = replace(
            candidate,
            equilibrium_result=replace(
                candidate.equilibrium_result, optimizer_success=False
            ),
        )
        self.assertEqual(self.group_test_candidates(candidate), ((0,),))

    def test_grouping_rejects_nonfinite_eligible_candidate_states(self):
        """Nonfinite candidate speed/heading is an error, not a new root."""
        for value in (float("nan"), float("inf"), -float("inf")):
            for field in ("speed", "heading"):
                with self.subTest(field=field, value=value):
                    candidate = self.grouping_candidate(**{field: value})
                    with self.assertRaisesRegex(ValueError, "finite"):
                        self.group_test_candidates(candidate)

    def test_grouping_rejects_invalid_tolerances(self):
        """Validate settings even when no attempts are supplied."""
        cases = {
            "speed_tolerance": (0.0, -1.0),
            "heading_tolerance": (0.0, -1.0, pi, pi + 0.1),
        }
        for name, values in cases.items():
            for value in (*values, float("nan"), float("inf"), -float("inf")):
                settings = {"speed_tolerance": 0.01, "heading_tolerance": 0.001}
                settings[name] = value
                with self.subTest(setting=name, value=value):
                    with self.assertRaises(ValueError):
                        group_equilibrium_candidates((), **settings)

    def test_grouping_empty_input_returns_no_groups(self):
        self.assertEqual(self.group_test_candidates(), ())


    def test_selection_prefers_vmg_not_speed_through_water(self):
        """Greater STW alone must not determine selection."""
        faster_stw = replace(
            self.grouping_candidate(speed=4.0), velocity_made_good=1.0
        )
        greater_vmg = replace(
            self.grouping_candidate(speed=3.0), velocity_made_good=2.0
        )
        attempts = (
            EquilibriumAttempt((1.0, 0.0), faster_stw, None),
            EquilibriumAttempt((2.0, 0.0), greater_vmg, None),
        )
        self.assertEqual(select_equilibrium_candidate(attempts), 1)

    def test_selection_excludes_errors_unbalanced_and_nonprogress_results(self):
        """A high VMG cannot compensate for failed force balance."""
        candidate = self.grouping_candidate()
        unbalanced = replace(
            candidate,
            velocity_made_good=100.0,
            equilibrium_result=replace(
                candidate.equilibrium_result, force_balance_satisfied=False
            ),
        )
        excluded = tuple(
            replace(candidate, velocity_made_good=value)
            for value in (
                0.0, -1.0, float("nan"), float("inf"), -float("inf")
            )
        )
        attempts = (
            EquilibriumAttempt((1.0, 0.0), None, "Controlled error"),
            EquilibriumAttempt((1.0, 0.0), unbalanced, None),
            *(EquilibriumAttempt((1.0, 0.0), item, None) for item in excluded),
            EquilibriumAttempt((1.0, 0.0), candidate, None),
        )
        self.assertEqual(select_equilibrium_candidate(attempts), 7)
        self.assertIsNone(select_equilibrium_candidate(attempts[:-1]))

    def test_selection_keeps_first_candidate_on_exact_vmg_tie(self):
        """Duplicate solutions or equal VMG do not replace the first."""
        first = self.grouping_candidate(heading=0.1)
        second = replace(first, heading=0.2)
        attempts = (
            EquilibriumAttempt((1.0, 0.0), first, None),
            EquilibriumAttempt((2.0, 0.0), second, None),
            EquilibriumAttempt((3.0, 0.0), first, None),
        )
        self.assertEqual(select_equilibrium_candidate(attempts), 0)

    def test_selection_uses_force_acceptance_not_optimizer_success(self):
        """Optimizer failure alone does not override accepted force balance."""
        candidate = self.grouping_candidate()
        candidate = replace(
            candidate,
            equilibrium_result=replace(
                candidate.equilibrium_result, optimizer_success=False
            ),
        )
        self.assertEqual(
            select_equilibrium_candidate(
                (EquilibriumAttempt((1.0, 0.0), candidate, None),)
            ),
            0,
        )

    def test_selection_empty_input_returns_none(self):
        self.assertIsNone(select_equilibrium_candidate(()))

    def test_selection_retains_middle_maximum_and_original_attempts(self):
        """Later lower VMG must not replace the maximum or reorder inputs."""
        base = self.grouping_candidate()
        attempts = tuple(
            EquilibriumAttempt(
                (1.0, 0.0), replace(base, velocity_made_good=vmg), None
            )
            for vmg in (1.0, 3.0, 2.0)
        )
        snapshot = tuple(attempts)
        self.assertEqual(select_equilibrium_candidate(attempts), 1)
        for original, current in zip(snapshot, attempts):
            self.assertIs(current, original)
        self.assertEqual(
            tuple(item.result.velocity_made_good for item in attempts),
            (1.0, 3.0, 2.0),
        )

    def test_selection_accepts_tiny_positive_vmg_without_hidden_cutoff(self):
        """Strictly positive progress has no implicit practical-speed limit."""
        candidate = replace(
            self.grouping_candidate(), velocity_made_good=1e-12
        )
        self.assertEqual(
            select_equilibrium_candidate(
                (EquilibriumAttempt((1.0, 0.0), candidate, None),)
            ),
            0,
        )


    def test_bound_diagnostics_cover_each_bound_and_tolerance_boundary(self):
        """Report each bound independently, including tolerance equality."""
        base = self.grouping_candidate()
        cases = (
            (3.0, 0.0, ()),
            (1.0, 0.0, ("NEAR_MINIMUM_SPEED_BOUND",)),
            (5.0, 0.0, ("NEAR_MAXIMUM_SPEED_BOUND",)),
            (3.0, -1.0, ("NEAR_MINIMUM_OFFSET_BOUND",)),
            (3.0, 1.0, ("NEAR_MAXIMUM_OFFSET_BOUND",)),
            (1.125, 0.0, ("NEAR_MINIMUM_SPEED_BOUND",)),
            (4.875, 0.0, ("NEAR_MAXIMUM_SPEED_BOUND",)),
            (3.0, -0.875, ("NEAR_MINIMUM_OFFSET_BOUND",)),
            (3.0, 0.875, ("NEAR_MAXIMUM_OFFSET_BOUND",)),
            (1.126, 0.0, ()),
            (4.874, 0.0, ()),
            (3.0, -0.874, ()),
            (3.0, 0.874, ()),
            (5.0, 1.0, ("NEAR_MAXIMUM_SPEED_BOUND", "NEAR_MAXIMUM_OFFSET_BOUND")),
        )
        for speed, offset, expected in cases:
            with self.subTest(speed=speed, offset=offset):
                candidate = replace(
                    base,
                    equilibrium_result=replace(
                        base.equilibrium_result,
                        speed_through_water=speed,
                        heading_offset=offset,
                    ),
                )
                self.assertEqual(
                    diagnose_equilibrium_bounds(
                        candidate, (1.0, 5.0), (-1.0, 1.0),
                        speed_tolerance=0.125, heading_tolerance=0.125,
                    ),
                    expected,
                )

    def test_bound_diagnostics_reject_invalid_inputs(self):
        """Reject bad settings and out-of-bounds/nonfinite states."""
        base = self.grouping_candidate()
        defaults = {
            "candidate": base,
            "speed_bounds": (1.0, 5.0),
            "heading_offset_bounds": (-1.0, 1.0),
            "speed_tolerance": 0.125,
            "heading_tolerance": 0.125,
        }
        cases = []
        for name in ("speed_tolerance", "heading_tolerance"):
            for value in (0.0, -1.0, float("nan"), float("inf"), -float("inf")):
                cases.append({name: value})
        for name in ("speed_bounds", "heading_offset_bounds"):
            for bounds in (
                (1.0, 1.0), (2.0, 1.0),
                (float("nan"), 5.0), (1.0, float("inf")),
            ):
                cases.append({name: bounds})
        for field, values in (
            ("speed_through_water", (0.9, 5.1, float("nan"), float("inf"))),
            ("heading_offset", (-1.1, 1.1, float("nan"), float("inf"))),
        ):
            for value in values:
                cases.append({
                    "candidate": replace(
                        base,
                        equilibrium_result=replace(
                            base.equilibrium_result, **{field: value}
                        ),
                    ),
                })
        for case in cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    diagnose_equilibrium_bounds(**(defaults | case))


class TestGenerateEquilibriumGuesses(unittest.TestCase):
    def test_expected_nine_guesses(self):
        """Sample three speeds, each with negative, zero and positive offset."""
        guesses = generate_equilibrium_guesses(
            speed_bounds=(1.0, 5.0),
            heading_offset_bounds=(-1.0, 1.0),
        )
        self.assertEqual(
            guesses,
            (
                (2.0, -0.1), (2.0, 0.0), (2.0, 0.1),
                (3.0, -0.1), (3.0, 0.0), (3.0, 0.1),
                (4.0, -0.1), (4.0, 0.0), (4.0, 0.1),
            ),
        )

    def test_narrow_asymmetric_bounds_reduce_offset_step(self):
        """Use the tighter offset bound to keep every guess inside."""
        guesses = generate_equilibrium_guesses(
            speed_bounds=(2.0, 4.0),
            heading_offset_bounds=(-0.04, 0.2),
        )
        self.assertEqual(len(guesses), 9)
        self.assertEqual(len(set(guesses)), 9)
        for index, (speed, offset) in enumerate(guesses):
            with self.subTest(index=index):
                self.assertTrue(2.0 < speed < 4.0)
                self.assertTrue(-0.04 < offset < 0.2)
                self.assertAlmostEqual(
                    offset, (-0.02, 0.0, 0.02)[index % 3]
                )

    def test_invalid_bound_ordering_is_rejected(self):
        """Require positive ordered speeds and offsets spanning zero."""
        cases = (
            ((0.0, 5.0), (-1.0, 1.0)),
            ((-1.0, 5.0), (-1.0, 1.0)),
            ((5.0, 5.0), (-1.0, 1.0)),
            ((5.0, 1.0), (-1.0, 1.0)),
            ((1.0, 5.0), (0.0, 1.0)),
            ((1.0, 5.0), (-1.0, 0.0)),
            ((1.0, 5.0), (0.1, 1.0)),
            ((1.0, 5.0), (-1.0, -0.1)),
            ((1.0, 5.0), (1.0, -1.0)),
        )
        for speed_bounds, offset_bounds in cases:
            with self.subTest(
                speed_bounds=speed_bounds, offset_bounds=offset_bounds
            ):
                with self.assertRaises(ValueError):
                    generate_equilibrium_guesses(speed_bounds, offset_bounds)

    def test_nonfinite_bounds_are_rejected(self):
        """Reject nonfinite values in each of the four bound positions."""
        for value in (float("nan"), float("inf"), -float("inf")):
            for index in range(4):
                bounds = [1.0, 5.0, -1.0, 1.0]
                bounds[index] = value
                with self.subTest(value=value, index=index):
                    with self.assertRaisesRegex(ValueError, "finite"):
                        generate_equilibrium_guesses(
                            tuple(bounds[:2]), tuple(bounds[2:])
                        )


class TestMirroredWindForces(unittest.TestCase):
    def test_mirrored_wind_and_heading_mirror_force_components(self):
        """Mirror lateral forces while preserving forward forces."""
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

        westward_air = EnvironmentInput(
            wind_to_east=-5.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.225,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )
        eastward_air = replace(westward_air, wind_to_east=5.0)

        cases = (
            (2.806019, 54.473600),
            (7.739738, 14.847798),
            (3.0, 30.0),
        )

        for speed, heading_degrees in cases:
            with self.subTest(
                speed_m_per_s=speed,
                heading_degrees=heading_degrees,
            ):
                heading = radians(heading_degrees)

                west = evaluate_force_residual(
                    speed_through_water=speed,
                    heading=heading,
                    target_COG=0.0,
                    boat_input=boat,
                    environment_input=westward_air,
                )
                east = evaluate_force_residual(
                    speed_through_water=speed,
                    heading=-heading,
                    target_COG=0.0,
                    boat_input=boat,
                    environment_input=eastward_air,
                )

                self.assertAlmostEqual(
                    east.velocity_state.leeway_angle,
                    -west.velocity_state.leeway_angle,
                    delta=1e-12,
                )
                self.assertAlmostEqual(
                    east.velocity_state.apparent_wind_angle,
                    -west.velocity_state.apparent_wind_angle,
                    delta=1e-12,
                )
                self.assertAlmostEqual(
                    east.velocity_state.apparent_wind_speed,
                    west.velocity_state.apparent_wind_speed,
                    delta=1e-12,
                )

                # In these cases wind comes from starboard:
                # sails push portward; hulls oppose portward motion.
                self.assertLess(west.sail_force.starboard, 0.0)
                self.assertGreater(west.hull_force.starboard, 0.0)
                self.assertLess(west.hull_force.forward, 0.0)

                west_forces = (
                    west.sail_force,
                    west.hull_force,
                    west.residual,
                    *west.per_sail_forces,
                    *west.per_hull_forces,
                )
                east_forces = (
                    east.sail_force,
                    east.hull_force,
                    east.residual,
                    *east.per_sail_forces,
                    *east.per_hull_forces,
                )

                for index, (original, mirrored) in enumerate(
                    zip(west_forces, east_forces, strict=True)
                ):
                    with self.subTest(force_index=index):
                        self.assertAlmostEqual(
                            mirrored.starboard,
                            -original.starboard,
                            delta=1e-8,  # N
                        )
                        self.assertAlmostEqual(
                            mirrored.forward,
                            original.forward,
                            delta=1e-8,  # N
                        )

                self.assertAlmostEqual(
                    hypot(*east.residual),
                    hypot(*west.residual),
                    delta=1e-8,  # N
                )


if __name__ == "__main__":
    unittest.main()
