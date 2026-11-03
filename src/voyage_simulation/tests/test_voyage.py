"""Check timing behaviour of the leg-result record."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from math import pi
import unittest
from unittest.mock import patch

from src.voyage_simulation import voyage as voyage_module
from src.voyage_simulation.equilibrium import EquilibriumResult
from src.voyage_simulation.inputs import (
    BoatInput,
    EnvironmentInput,
    HullInput,
    NavInput,
)
from src.voyage_simulation.simulation import (
    EquilibriumAttempt,
    WaypointEquilibriumResult,
    evaluate_force_residual,
)
from src.voyage_simulation.voyage import (
    LegResult,
    VoyageInput,
    VoyageResult,
    VoyageSegment,
    build_voyage_segments,
)
from src.voyage_simulation.vector import ENUVector


class TestLegResult(unittest.TestCase):
    def test_navigation_values_without_selected_equilibrium(self):
        cases = (
            ("EXPLORATORY_DRIFT", 0.0),
            ("STATIONARY", 0.0),
            ("OFF_TRACK_DRIFT", 0.0),
            ("ARRIVED", None),
            ("NO_NUMERICAL_SOLUTION", None),
        )

        for status, expected_stw in cases:
            with self.subTest(status=status):
                # Controlled records: test reporting semantics only.
                result = replace(self.result, status=status)

                self.assertIsNone(result.selected_equilibrium)
                self.assertIsNone(result.heading)
                self.assertIsNone(result.course_through_water)
                self.assertIsNone(result.leeway_angle)
                self.assertEqual(
                    result.speed_through_water,
                    expected_stw,
                )

    def test_ground_speed_and_course(self):
        cases = (
            (ENUVector(0.0, 2.0), 2.0, 0.0),
            (ENUVector(2.0, 0.0), 2.0, pi / 2.0),
            (ENUVector(0.0, -2.0), 2.0, pi),
            (ENUVector(-2.0, 0.0), 2.0, 3.0 * pi / 2.0),
            (ENUVector(3.0, 4.0), 5.0, 0.6435011087932844),
        )

        for velocity, speed, course in cases:
            with self.subTest(velocity=velocity):
                result = replace(self.result, ground_velocity=velocity)

                self.assertAlmostEqual(result.speed_over_ground, speed)
                self.assertAlmostEqual(result.course_over_ground, course)

    def test_zero_ground_speed_has_no_course(self):
        result = replace(
            self.result,
            ground_velocity=ENUVector(0.0, 0.0),
        )

        self.assertEqual(result.speed_over_ground, 0.0)
        self.assertIsNone(result.course_over_ground)

    def test_unavailable_ground_velocity_has_no_speed_or_course(self):
        result = replace(self.result, ground_velocity=None)

        self.assertIsNone(result.speed_over_ground)
        self.assertIsNone(result.course_over_ground)

    def setUp(self):
        # Synthetic record for checking timestamp behaviour.
        self.result = LegResult(
            status="EXPLORATORY_DRIFT",
            start_position=(0.0, 0.0),
            target_position=(0.03, 0.0),
            distance_metres=3600.0,
            duration_seconds=3600.0,
            ground_velocity=ENUVector(0.0, 1.0),
            attempts=(),
            selected_attempt_index=None,
        )
        self.start = datetime(
            2026, 10, 20, 12, 0,
            tzinfo=timezone(timedelta(hours=8)),
        )

    def test_missing_start_or_duration_has_no_arrival_time(self):
        """Both quantities are required for an arrival timestamp."""
        self.assertIsNone(self.result.estimated_arrival_time)

        result = replace(
            self.result,
            start_time=self.start,
            duration_seconds=None,
        )
        self.assertIsNone(result.estimated_arrival_time)

    def test_arrival_time_is_derived_in_utc(self):
        """12:00 at UTC+8 plus one hour is 05:00 UTC."""
        result = replace(self.result, start_time=self.start)

        self.assertEqual(
            result.estimated_arrival_time,
            datetime(2026, 10, 20, 5, 0, tzinfo=timezone.utc),
        )
        self.assertIs(
            result.estimated_arrival_time.tzinfo,
            timezone.utc,
        )

    def test_zero_duration_preserves_start_instant(self):
        """An already-arrived result adds no elapsed time."""
        result = replace(
            self.result,
            status="ARRIVED",
            target_position=self.result.start_position,
            distance_metres=0.0,
            duration_seconds=0.0,
            ground_velocity=None,
            start_time=self.start,
        )
        self.assertEqual(
            result.estimated_arrival_time,
            self.start.astimezone(timezone.utc),
        )

    def test_invalid_duration_is_rejected(self):
        """Reject negative and nonfinite elapsed times."""
        for duration in (
            -1.0, float("nan"), float("inf"), -float("inf"),
        ):
            with self.subTest(duration=duration):
                with self.assertRaisesRegex(
                    ValueError, "duration_seconds"
                ):
                    replace(self.result, duration_seconds=duration)

    def test_naive_start_time_is_rejected(self):
        """Do not silently assume the computer's local timezone."""
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            replace(
                self.result,
                start_time=datetime(2026, 10, 20, 12, 0),
            )


class TestSimulateLeg(unittest.TestCase):
    def test_selected_candidate_reporting_is_retained(self):
        with patch.object(
            voyage_module,
            "solve_waypoint_equilibria",
            return_value=(self.attempt,),
        ):
            result = voyage_module.simulate_leg(
                self.boat,
                self.environment,
                self.navigation,
                **self.settings,
            )

        self.assertEqual(
            result.velocity_made_good,
            self.candidate.velocity_made_good,
        )
        self.assertAlmostEqual(result.target_bearing, 0.0)
        self.assertAlmostEqual(
            result.cross_track_ground_velocity, 0.0
        )

    def test_drift_reporting_retains_signed_components(self):
        # Northward target: north component is VMG; east is cross-track.
        cases = (
            (ENUVector(0.0, 2.0), 2.0, 0.0),
            (ENUVector(3.0, 4.0), 4.0, 3.0),
            (ENUVector(0.0, -2.0), -2.0, 0.0),
            (ENUVector(0.0, 0.0), 0.0, 0.0),
        )

        for current, expected_vmg, expected_cross in cases:
            with self.subTest(current=current):
                environment = replace(
                    self.environment,
                    wind_to_east=current.east,
                    wind_to_north=current.north,
                    current_to_east=current.east,
                    current_to_north=current.north,
                )
                result = voyage_module.simulate_leg(
                    self.boat,
                    environment,
                    self.navigation,
                    **self.settings,
                )

                self.assertAlmostEqual(
                    result.velocity_made_good, expected_vmg
                )
                self.assertAlmostEqual(
                    result.cross_track_ground_velocity, expected_cross
                )

    def test_unsolved_reporting_does_not_invent_velocity(self):
        with patch.object(
            voyage_module,
            "solve_waypoint_equilibria",
            return_value=(),
        ):
            result = voyage_module.simulate_leg(
                self.boat,
                self.environment,
                self.navigation,
                **self.settings,
            )

        self.assertAlmostEqual(result.target_bearing, 0.0)
        self.assertIsNone(result.velocity_made_good)
        self.assertIsNone(result.cross_track_ground_velocity)

    def test_selected_navigation_values_are_exposed(self):
        # First attempt fails; the selected candidate is at index 1.
        failed = EquilibriumAttempt(
            initial_guess=(1.0, 0.0),
            result=None,
            error_message="Controlled failure",
        )
        result = LegResult(
            status="EXPLORATORY_EQUILIBRIUM",
            start_position=self.navigation.current_position(),
            target_position=self.navigation.target_position(),
            distance_metres=self.navigation.distance_to_target(),
            duration_seconds=100.0,
            ground_velocity=ENUVector(0.0, 2.0),
            attempts=(failed, self.attempt),
            selected_attempt_index=1,
        )

        state = self.candidate.force_evaluation.velocity_state

        self.assertIs(result.selected_equilibrium, self.candidate)
        self.assertEqual(result.heading, self.candidate.heading)
        self.assertEqual(
            result.course_through_water,
            state.course_through_water,
        )
        self.assertEqual(result.leeway_angle, state.leeway_angle)
        self.assertEqual(
            result.speed_through_water,
            self.candidate.equilibrium_result.speed_through_water,
        )

    def setUp(self):
        self.navigation = NavInput(0.0, 0.0, 0.01, 0.0)
        self.environment = EnvironmentInput(
            wind_to_east=-5.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.225,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )

        # Artificial geometry and controlled optimizer metadata:
        # these tests check orchestration, not RP2 performance.
        self.boat = BoatInput(
            sails=(),
            vaka=HullInput(0.3, 10.0, 20.0),
            ama=HullInput(0.0, 0.0, 0.0),
        )
        self.settings = dict(
            maximum_speed=8.0,
            speed_margin=0.01,
            heading_margin=0.01,
        )

        evaluation = evaluate_force_residual(
            2.0, 0.0, 0.0, self.boat, self.environment
        )
        numerical = EquilibriumResult(
            speed_through_water=2.0,
            heading_offset=0.0,
            residual=evaluation.residual,
            force_balance_satisfied=True,
            optimizer_success=True,
            optimizer_status=1,
            optimizer_message="Controlled test result",
            optimizer_nfev=0,
            residual_evaluations=0,
        )
        self.candidate = WaypointEquilibriumResult(
            equilibrium_result=numerical,
            heading=0.0,
            force_evaluation=evaluation,
            velocity_made_good=2.0,
        )
        self.attempt = EquilibriumAttempt(
            (2.0, 0.0), self.candidate, None
        )

    def test_arrival_and_drift_cases_skip_optimizer(self):
        """Check arrival, stationary, on-track and unsuitable drift."""
        arrived = replace(
            self.navigation, target_latitude=0.0
        )
        distance = self.navigation.distance_to_target()

        cases = (
            (arrived, ENUVector(0.0, 0.0), "ARRIVED", 0.0),
            (self.navigation, ENUVector(0.0, 0.0), "STATIONARY", None),
            (
                self.navigation,
                ENUVector(0.0, 1.0),
                "EXPLORATORY_DRIFT",
                distance,
            ),
            (self.navigation, ENUVector(1.0, 0.0), "OFF_TRACK_DRIFT", None),
            (self.navigation, ENUVector(0.0, -1.0), "OFF_TRACK_DRIFT", None),
        )

        for navigation, current, status, duration in cases:
            with self.subTest(status=status, current=current):
                environment = replace(
                    self.environment,
                    wind_to_east=current.east,
                    wind_to_north=current.north,
                    current_to_east=current.east,
                    current_to_north=current.north,
                )
                with patch.object(
                    voyage_module, "solve_waypoint_equilibria"
                ) as solver:
                    result = voyage_module.simulate_leg(
                        self.boat,
                        environment,
                        navigation,
                        **self.settings,
                    )

                solver.assert_not_called()
                self.assertEqual(result.status, status)
                self.assertEqual(result.duration_seconds, duration)
                self.assertEqual(result.attempts, ())
                self.assertIsNone(result.selected_attempt_index)

    def test_selected_candidate_produces_conditional_duration(self):
        """Use actual ground velocity to calculate distance / progress."""
        with patch.object(
            voyage_module,
            "solve_waypoint_equilibria",
            return_value=(self.attempt,),
        ) as solver:
            result = voyage_module.simulate_leg(
                self.boat,
                self.environment,
                self.navigation,
                **self.settings,
            )

        solver.assert_called_once()
        self.assertEqual(result.status, "EXPLORATORY_EQUILIBRIUM")
        self.assertAlmostEqual(
            result.duration_seconds,
            self.navigation.distance_to_target() / 2.0,
        )
        self.assertEqual(result.ground_velocity, ENUVector(0.0, 2.0))
        self.assertEqual(result.attempts, (self.attempt,))
        self.assertEqual(result.selected_attempt_index, 0)

    def test_failed_attempts_are_preserved_without_duration(self):
        """No numerical candidate is not proof of physical infeasibility."""
        failed = EquilibriumAttempt(
            (1.0, 0.0), None, "Controlled failure"
        )
        with patch.object(
            voyage_module,
            "solve_waypoint_equilibria",
            return_value=(failed,),
        ):
            result = voyage_module.simulate_leg(
                self.boat,
                self.environment,
                self.navigation,
                **self.settings,
            )

        self.assertEqual(result.status, "NO_NUMERICAL_SOLUTION")
        self.assertEqual(result.attempts, (failed,))
        self.assertIsNone(result.duration_seconds)
        self.assertIsNone(result.selected_attempt_index)

    def test_selected_off_track_velocity_is_rejected(self):
        """Positive VMG alone does not establish direct-track alignment."""
        state = replace(
            self.candidate.force_evaluation.velocity_state,
            velocity_over_ground_enu=ENUVector(0.1, 2.0),
        )
        evaluation = replace(
            self.candidate.force_evaluation,
            velocity_state=state,
        )
        candidate = replace(
            self.candidate, force_evaluation=evaluation
        )
        attempt = replace(self.attempt, result=candidate)

        with patch.object(
            voyage_module,
            "solve_waypoint_equilibria",
            return_value=(attempt,),
        ):
            with self.assertRaisesRegex(ValueError, "target direction"):
                voyage_module.simulate_leg(
                    self.boat,
                    self.environment,
                    self.navigation,
                    **self.settings,
                )

    def test_invalid_cross_track_tolerance_is_rejected(self):
        """Reject invalid numerical tolerances before searching."""
        for tolerance in (-1.0, float("nan"), float("inf")):
            with self.subTest(tolerance=tolerance):
                with patch.object(
                    voyage_module, "solve_waypoint_equilibria"
                ) as solver:
                    with self.assertRaisesRegex(
                        ValueError, "cross_track_tolerance"
                    ):
                        voyage_module.simulate_leg(
                            self.boat,
                            self.environment,
                            self.navigation,
                            cross_track_tolerance=tolerance,
                            **self.settings,
                        )

                solver.assert_not_called()



class TestVoyageSegment(unittest.TestCase):
    def test_segment_identity_and_navigation_are_preserved(self):
        """Distinguish an artificial boundary from an original waypoint."""
        first_navigation = NavInput(
            current_latitude=0.0,
            current_longitude=0.0,
            target_latitude=0.01,
            target_longitude=0.0,
            arrival_radius=0.0,
        )
        final_navigation = NavInput(
            current_latitude=0.01,
            current_longitude=0.0,
            target_latitude=0.02,
            target_longitude=0.0,
            arrival_radius=5.0,
        )

        first = VoyageSegment(0, 0, first_navigation, False)
        final = VoyageSegment(0, 1, final_navigation, True)

        self.assertEqual((first.leg_index, first.segment_index), (0, 0))
        self.assertEqual((final.leg_index, final.segment_index), (0, 1))
        self.assertIs(first.navigation, first_navigation)
        self.assertIs(final.navigation, final_navigation)
        self.assertFalse(first.is_final_segment)
        self.assertTrue(final.is_final_segment)
        self.assertEqual(
            first.navigation.target_position(),
            final.navigation.current_position(),
        )


class TestBuildVoyageSegments(unittest.TestCase):
    def test_high_latitude_route_follows_great_circle(self):
        """The midpoint lies north of both endpoints, not at 60°N."""
        start = (60.0, -45.0)
        target = (60.0, 45.0)
        original = NavInput(*start, *target)
        distance = original.distance_to_target()

        segments = build_voyage_segments(
            (start, target),
            maximum_segment_length=0.6 * distance,
        )

        self.assertEqual(len(segments), 2)

        first = segments[0].navigation
        second = segments[1].navigation
        midpoint = first.target_position()

        self.assertEqual(first.current_position(), start)
        self.assertEqual(second.target_position(), target)
        self.assertEqual(midpoint, second.current_position())

        # Independent reference: latitude = atan(sqrt(6)).
        self.assertAlmostEqual(
            midpoint[0], 67.7923457014035, places=9
        )
        self.assertAlmostEqual(midpoint[1], 0.0, places=9)

        for segment in segments:
            self.assertAlmostEqual(
                segment.navigation.distance_to_target(),
                distance / 2.0,
                delta=1e-6,
            )

    def test_all_high_latitude_intermediate_points(self):
        """Check all four interior boundaries of a five-segment arc."""
        start = (60.0, -45.0)
        target = (60.0, 45.0)
        distance = NavInput(*start, *target).distance_to_target()
        maximum_length = 0.21 * distance

        segments = build_voyage_segments(
            (start, target),
            maximum_segment_length=maximum_length,
            arrival_radius=5.0,
        )

        # Independent analytic reference for this symmetric great circle:
        # unit position = (cos(theta)/sqrt(7), sin(theta),
        #                  sqrt(6/7)*cos(theta)),
        # theta = (2*f - 1)*asin(1/sqrt(8)).
        # Reference fractions are 0.2, 0.4, 0.6, 0.8; no production
        # interpolation helper is used to calculate expected positions.
        expected_boundaries = (
            (64.70815156848464, -30.23423857555509),
            (67.42878465376116, -10.843720055116357),
            (67.42878465376116, 10.843720055116357),
            (64.70815156848464, 30.234238575555093),
        )

        self.assertEqual(len(segments), 5)
        self.assertEqual(segments[0].navigation.current_position(), start)
        self.assertEqual(segments[-1].navigation.target_position(), target)

        for index, expected in enumerate(expected_boundaries):
            with self.subTest(boundary=index + 1):
                actual = segments[index].navigation.target_position()
                self.assertAlmostEqual(actual[0], expected[0], places=9)
                self.assertAlmostEqual(actual[1], expected[1], places=9)
                self.assertEqual(
                    actual,
                    segments[index + 1].navigation.current_position(),
                )

        total_distance = 0.0
        for index, segment in enumerate(segments):
            with self.subTest(segment=index):
                self.assertEqual(segment.leg_index, 0)
                self.assertEqual(segment.segment_index, index)
                self.assertEqual(segment.is_final_segment, index == 4)
                self.assertEqual(
                    segment.navigation.arrival_radius,
                    5.0 if index == 4 else 0.0,
                )
                length = segment.navigation.distance_to_target()
                self.assertAlmostEqual(length, distance / 5.0, delta=1e-6)
                self.assertLessEqual(length, maximum_length + 1e-6)
                total_distance += length

        self.assertAlmostEqual(total_distance, distance, delta=1e-6)

    def test_exact_length_limits_do_not_add_extra_segments(self):
        """A leg of length D needs one segment at D, two at D/2."""
        points = ((1.0, 2.0), (1.01, 2.02))
        original = NavInput(*points[0], *points[1])
        distance = original.distance_to_target()

        cases = (
            (distance, 1),
            (distance / 2.0, 2),
            (distance * 2.0, 1),
        )

        for maximum_length, expected_count in cases:
            with self.subTest(maximum_length=maximum_length):
                segments = build_voyage_segments(
                    points,
                    maximum_segment_length=maximum_length,
                )

                self.assertEqual(len(segments), expected_count)
                self.assertEqual(
                    segments[0].navigation.current_position(),
                    points[0],
                )
                self.assertEqual(
                    segments[-1].navigation.target_position(),
                    points[1],
                )

    def test_subdivision_preserves_order_endpoints_and_distance(self):
        """Split A → B → C without losing original waypoint boundaries."""
        a = (0.0, 0.0)
        b = (0.01, 0.0)
        c = (0.01, 0.02)

        segments = build_voyage_segments(
            (a, b, c),
            maximum_segment_length=500.0,
            arrival_radius=5.0,
        )

        self.assertIsInstance(segments, tuple)
        self.assertTrue(
            all(isinstance(segment, VoyageSegment) for segment in segments)
        )
        self.assertEqual(
            tuple(segment.leg_index for segment in segments),
            (0, 0, 0, 1, 1, 1, 1, 1),
        )

        for leg_index, (start, target) in enumerate(((a, b), (b, c))):
            group = tuple(
                segment
                for segment in segments
                if segment.leg_index == leg_index
            )

            self.assertEqual(group[0].navigation.current_position(), start)
            self.assertEqual(group[-1].navigation.target_position(), target)
            self.assertEqual(
                tuple(segment.segment_index for segment in group),
                tuple(range(len(group))),
            )

            total_distance = 0.0

            for index, segment in enumerate(group):
                navigation = segment.navigation
                is_final = index == len(group) - 1

                self.assertEqual(segment.is_final_segment, is_final)
                self.assertEqual(
                    navigation.arrival_radius,
                    5.0 if is_final else 0.0,
                )
                self.assertLessEqual(
                    navigation.distance_to_target(),
                    500.0 + 1e-6,
                )
                total_distance += navigation.distance_to_target()

                if index > 0:
                    self.assertEqual(
                        group[index - 1].navigation.target_position(),
                        navigation.current_position(),
                    )

            original = NavInput(*start, *target)
            self.assertAlmostEqual(
                total_distance,
                original.distance_to_target(),
                delta=1e-6,
            )

    def test_short_leg_produces_one_final_segment(self):
        segments = build_voyage_segments(
            ((0.0, 0.0), (0.001, 0.0)),
            maximum_segment_length=500.0,
        )

        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].leg_index, 0)
        self.assertEqual(segments[0].segment_index, 0)
        self.assertTrue(segments[0].is_final_segment)

    def test_coincident_and_already_arrived_legs_are_retained(self):
        """Do not subdivide a leg requiring no travel."""
        a = (0.0, 0.0)
        b = (0.001, 0.0)

        segments = build_voyage_segments(
            (a, a, b),
            maximum_segment_length=10.0,
            arrival_radius=200.0,
        )

        self.assertEqual(len(segments), 2)

        for index, segment in enumerate(segments):
            self.assertEqual(segment.leg_index, index)
            self.assertEqual(segment.segment_index, 0)
            self.assertTrue(segment.is_final_segment)
            self.assertTrue(segment.navigation.has_arrived())

        self.assertEqual(segments[-1].navigation.target_position(), b)

    def test_date_line_crossing_uses_short_arc(self):
        """179.9°E → 179.9°W crosses the date line, not Greenwich."""
        start = (0.0, 179.9)
        target = (0.0, -179.9)

        segments = build_voyage_segments(
            (start, target),
            maximum_segment_length=10_000.0,
        )

        self.assertEqual(len(segments), 3)
        self.assertEqual(
            segments[-1].navigation.target_position(),
            target,
        )

        for segment in segments:
            self.assertGreater(
                abs(segment.navigation.target_longitude),
                179.0,
            )
            self.assertLessEqual(
                segment.navigation.distance_to_target(),
                10_000.0 + 1e-6,
            )

    def test_antipodal_endpoints_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Antipodal"):
            build_voyage_segments(
                ((0.0, 0.0), (0.0, 180.0)),
                maximum_segment_length=500.0,
            )

    def test_invalid_segment_lengths_are_rejected(self):
        for length in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(length=length):
                with self.assertRaisesRegex(
                    ValueError, "maximum_segment_length"
                ):
                    build_voyage_segments(
                        ((0.0, 0.0), (0.01, 0.0)),
                        maximum_segment_length=length,
                    )

    def test_invalid_routes_and_arrival_radii_are_rejected(self):
        valid = ((0.0, 0.0), (0.01, 0.0))
        cases = [
            ((), 0.0),
            (((0.0, 0.0),), 0.0),
            (((0.0, 0.0), (1.0,)), 0.0),
            (((0.0, 0.0), (1.0, 2.0, 3.0)), 0.0),
        ]

        for radius in (-1.0, float("nan"), float("inf")):
            cases.append((valid, radius))

        for invalid in (
            (91.0, 0.0),
            (0.0, 181.0),
            (float("nan"), 0.0),
            (0.0, float("inf")),
        ):
            for index in range(3):
                points = [(0.0, 0.0), (0.01, 0.0), (0.02, 0.0)]
                points[index] = invalid
                cases.append((tuple(points), 0.0))

        for points, radius in cases:
            with self.subTest(points=points, radius=radius):
                with self.assertRaises(ValueError):
                    build_voyage_segments(
                        points,
                        maximum_segment_length=500.0,
                        arrival_radius=radius,
                    )


class TestVoyageInput(unittest.TestCase):
    def setUp(self):
        # Input-validation fixture, not a boat-performance prediction.
        self.boat = BoatInput(
            sails=(),
            vaka=HullInput(0.3, 10.0, 20.0),
            ama=HullInput(0.0, 0.0, 0.0),
        )
        self.settings = {
            "waypoints": ((0.0, 0.0), (0.01, 0.0)),
            "boat_input": self.boat,
            "departure_time": datetime(
                2026, 10, 21, 0, 0, tzinfo=timezone.utc
            ),
            "maximum_segment_length": 500.0,
        }

    def test_inputs_are_preserved(self):
        """Retain the supplied route, boat and distance settings."""
        voyage = VoyageInput(
            **self.settings,
            arrival_radius=5.0,
        )

        self.assertEqual(voyage.waypoints, self.settings["waypoints"])
        self.assertIs(voyage.boat_input, self.boat)
        self.assertEqual(voyage.maximum_segment_length, 500.0)
        self.assertEqual(voyage.arrival_radius, 5.0)
        self.assertEqual(
            voyage.segments,
            build_voyage_segments(
                self.settings["waypoints"],
                maximum_segment_length=500.0,
                arrival_radius=5.0,
            ),
        )

    def test_segments_cannot_be_supplied_independently(self):
        """Derived segments cannot contradict the supplied route."""
        with self.assertRaises(TypeError):
            VoyageInput(**self.settings, segments=())

    def test_equivalent_departure_times_are_normalized_to_utc(self):
        """08:00 UTC+8 and 00:00 UTC represent the same departure."""
        local_settings = {
            **self.settings,
            "departure_time": datetime(
                2026, 10, 21, 8, 0,
                tzinfo=timezone(timedelta(hours=8)),
            ),
        }

        utc_voyage = VoyageInput(**self.settings)
        local_voyage = VoyageInput(**local_settings)

        self.assertEqual(
            local_voyage.departure_time,
            utc_voyage.departure_time,
        )
        self.assertIs(local_voyage.departure_time.tzinfo, timezone.utc)

    def test_naive_departure_time_is_rejected(self):
        settings = {
            **self.settings,
            "departure_time": datetime(2026, 10, 21),
        }

        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            VoyageInput(**settings)

    def test_invalid_segment_lengths_are_rejected(self):
        for length in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(length=length):
                settings = {
                    **self.settings,
                    "maximum_segment_length": length,
                }

                with self.assertRaisesRegex(
                    ValueError, "maximum_segment_length"
                ):
                    VoyageInput(**settings)

    def test_navigation_validation_is_reused(self):
        """Reject invalid routes and radii through the existing helper."""
        invalid_settings = (
            {"waypoints": ((0.0, 0.0),)},
            {"waypoints": ((0.0, 0.0), (91.0, 0.0))},
            {"arrival_radius": -1.0},
            {"arrival_radius": float("nan")},
        )

        for overrides in invalid_settings:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    VoyageInput(**{**self.settings, **overrides})

    def test_coincident_waypoints_remain_allowed(self):
        points = ((0.0, 0.0), (0.0, 0.0), (0.01, 0.0))

        voyage = VoyageInput(
            **{**self.settings, "waypoints": points}
        )

        self.assertEqual(voyage.waypoints, points)
        self.assertEqual(len(voyage.segments), 4)

        first = voyage.segments[0]
        self.assertEqual(first.leg_index, 0)
        self.assertTrue(first.navigation.has_arrived())
        self.assertTrue(first.is_final_segment)

        self.assertEqual(
            tuple(segment.leg_index for segment in voyage.segments[1:]),
            (1, 1, 1),
        )
        self.assertEqual(
            voyage.segments[-1].navigation.target_position(),
            points[-1],
        )


class TestVoyageResult(unittest.TestCase):
    def setUp(self):
        boat = BoatInput(
            sails=(),
            vaka=HullInput(0.3, 10.0, 20.0),
            ama=HullInput(0.0, 0.0, 0.0),
        )
        self.voyage = VoyageInput(
            waypoints=(
                (0.0, 0.0),
                (0.001, 0.0),
                (0.002, 0.0),
            ),
            boat_input=boat,
            departure_time=datetime(
                2026, 10, 21, tzinfo=timezone.utc
            ),
            maximum_segment_length=500.0,
        )

        # Controlled records for testing aggregation, not force balance.
        self.first = self.make_segment_result(0)
        self.second = self.make_segment_result(1)

    def make_segment_result(self, index):
        navigation = self.voyage.segments[index].navigation

        return LegResult(
            status="EXPLORATORY_DRIFT",
            start_position=navigation.current_position(),
            target_position=navigation.target_position(),
            distance_metres=navigation.distance_to_target(),
            duration_seconds=60.0,
            ground_velocity=ENUVector(0.0, 1.0),
            attempts=(),
            selected_attempt_index=None,
            start_time=(
                self.voyage.departure_time
                + timedelta(seconds=60.0 * index)
            ),
        )

    def test_complete_voyage_has_total_duration_and_arrival(self):
        result = VoyageResult(
            voyage_input=self.voyage,
            segment_results=(self.first, self.second),
        )

        self.assertTrue(result.is_complete)
        self.assertEqual(result.duration_seconds, 120.0)
        self.assertEqual(
            result.estimated_arrival_time,
            self.voyage.departure_time + timedelta(seconds=120.0),
        )

    def test_unresolved_segment_prevents_complete_eta(self):
        unresolved = replace(
            self.second,
            status="STATIONARY",
            duration_seconds=None,
            ground_velocity=ENUVector(0.0, 0.0),
        )
        result = VoyageResult(
            voyage_input=self.voyage,
            segment_results=(self.first, unresolved),
        )

        self.assertFalse(result.is_complete)
        self.assertIsNone(result.duration_seconds)
        self.assertIsNone(result.estimated_arrival_time)
        self.assertIs(result.segment_results[-1], unresolved)

    def test_unattempted_segments_prevent_complete_eta(self):
        for attempted in ((), (self.first,)):
            with self.subTest(attempt_count=len(attempted)):
                result = VoyageResult(
                    voyage_input=self.voyage,
                    segment_results=attempted,
                )

                self.assertFalse(result.is_complete)
                self.assertIsNone(result.duration_seconds)
                self.assertIsNone(result.estimated_arrival_time)


class TestSimulateVoyage(unittest.TestCase):
    def setUp(self):
        boat = BoatInput(
            sails=(),
            vaka=HullInput(0.3, 10.0, 20.0),
            ama=HullInput(0.0, 0.0, 0.0),
        )
        self.voyage = VoyageInput(
            waypoints=(
                (0.0, 0.0),
                (0.001, 0.0),
                (0.002, 0.0),
                (0.003, 0.0),
            ),
            boat_input=boat,
            departure_time=datetime(
                2026, 10, 21, tzinfo=timezone.utc
            ),
            maximum_segment_length=500.0,
        )
        self.environments = tuple(
            self.drift_environment(speed)
            for speed in (1.0, 2.0, 3.0)
        )
        self.settings = {
            "maximum_speed": 8.0,
            "speed_margin": 0.01,
            "heading_margin": 0.01,
        }

    @staticmethod
    def drift_environment(north_speed):
        # Equal air/current velocities: zero-STW equilibrium.
        return EnvironmentInput(
            wind_to_east=0.0,
            wind_to_north=north_speed,
            current_to_east=0.0,
            current_to_north=north_speed,
            air_density=1.225,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )

    def test_complete_voyage_uses_conditions_and_advances_time(self):
        result = voyage_module.simulate_voyage(
            self.voyage,
            self.environments,
            **self.settings,
        )

        self.assertTrue(result.is_complete)
        self.assertEqual(len(result.segment_results), 3)

        elapsed = 0.0

        for index, segment_result in enumerate(result.segment_results):
            with self.subTest(segment=index):
                navigation = self.voyage.segments[index].navigation
                expected_duration = (
                    navigation.distance_to_target()
                    / self.environments[index].current_to_north
                )

                self.assertEqual(
                    segment_result.status,
                    "EXPLORATORY_DRIFT",
                )
                self.assertEqual(
                    segment_result.start_position,
                    navigation.current_position(),
                )
                self.assertEqual(
                    segment_result.target_position,
                    navigation.target_position(),
                )
                self.assertEqual(
                    segment_result.start_time,
                    self.voyage.departure_time
                    + timedelta(seconds=elapsed),
                )
                self.assertAlmostEqual(
                    segment_result.duration_seconds,
                    expected_duration,
                )
                elapsed += expected_duration

        self.assertAlmostEqual(result.duration_seconds, elapsed)
        self.assertEqual(
            result.estimated_arrival_time,
            self.voyage.departure_time
            + timedelta(seconds=elapsed),
        )

    def test_unresolved_segment_stops_later_calls(self):
        for speed, status in (
            (0.0, "STATIONARY"),
            (-1.0, "OFF_TRACK_DRIFT"),
        ):
            with self.subTest(status=status):
                environments = (
                    self.environments[0],
                    self.drift_environment(speed),
                    self.environments[2],
                )

                with patch.object(
                    voyage_module,
                    "simulate_leg",
                    wraps=voyage_module.simulate_leg,
                ) as simulator:
                    result = voyage_module.simulate_voyage(
                        self.voyage,
                        environments,
                        **self.settings,
                    )

                self.assertEqual(simulator.call_count, 2)
                self.assertEqual(len(result.segment_results), 2)
                self.assertEqual(
                    result.segment_results[-1].status,
                    status,
                )
                self.assertFalse(result.is_complete)
                self.assertIsNone(result.duration_seconds)
                self.assertIsNone(result.estimated_arrival_time)

    def test_arrived_segment_does_not_advance_clock(self):
        voyage = replace(
            self.voyage,
            waypoints=(
                (0.0, 0.0),
                (0.0, 0.0),
                (0.001, 0.0),
            ),
        )

        result = voyage_module.simulate_voyage(
            voyage,
            self.environments[:2],
            **self.settings,
        )

        self.assertTrue(result.is_complete)
        first, second = result.segment_results

        self.assertEqual(first.status, "ARRIVED")
        self.assertEqual(first.duration_seconds, 0.0)
        self.assertEqual(first.start_time, voyage.departure_time)
        self.assertEqual(second.start_time, voyage.departure_time)

    def test_environment_count_mismatch_is_rejected_before_solving(self):
        for count in (0, 2, 4):
            with self.subTest(count=count):
                environments = (self.environments[0],) * count

                with patch.object(
                    voyage_module, "simulate_leg"
                ) as simulator:
                    with self.assertRaisesRegex(
                        ValueError, "exactly one entry"
                    ):
                        voyage_module.simulate_voyage(
                            self.voyage,
                            environments,
                            **self.settings,
                        )

                simulator.assert_not_called()

