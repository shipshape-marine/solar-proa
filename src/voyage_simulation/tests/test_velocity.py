from math import atan2, cos, hypot, pi, radians, sin, sqrt
import unittest

from src.voyage_simulation.vector import ENUVector
from src.voyage_simulation.velocity import (
    calculate_minimum_navigation_speed,
    calculate_target_velocities,
    calculate_velocity_state,
)


class TestTargetVelocities(unittest.TestCase):
    def test_cross_current_is_cancelled(self):
        water, ground, ctw = calculate_target_velocities(
            current=ENUVector(1.0, 0.0),
            target_COG=0.0,
            boat_water_speed=2.0,
        )

        self.assertAlmostEqual(water.east, -1.0, places=12)
        self.assertAlmostEqual(water.north, sqrt(3.0), places=12)
        self.assertAlmostEqual(ground.east, 0.0, places=12)
        self.assertAlmostEqual(ground.north, sqrt(3.0), places=12)
        self.assertAlmostEqual(ctw, -pi / 6.0, places=12)

    def test_oblique_target_with_current(self):
        target_cog = pi / 6.0  # 30 degrees clockwise from north

        water, ground, ctw = calculate_target_velocities(
            current=ENUVector(0.6, 0.2),
            target_COG=target_cog,
            boat_water_speed=1.0,
        )

        self.assertAlmostEqual(
            ctw * 180.0 / pi, 5.189701, places=5
        )
        self.assertAlmostEqual(
            hypot(water.east, water.north), 1.0, places=12
        )
        self.assertAlmostEqual(
            hypot(ground.east, ground.north), 1.380907, places=5
        )

        cross_track = (
            ground.east * cos(target_cog)
            - ground.north * sin(target_cog)
        )
        along_track = (
            ground.east * sin(target_cog)
            + ground.north * cos(target_cog)
        )

        self.assertAlmostEqual(cross_track, 0.0, places=12)
        self.assertGreater(along_track, 0.0)

    def test_zero_and_negative_progress_are_returned(self):
        cases = [
            (-2.0, 0.0),
            (-3.0, -1.0),
        ]

        for current_north, expected_ground_north in cases:
            with self.subTest(current_north=current_north):
                water, ground, ctw = calculate_target_velocities(
                    current=ENUVector(0.0, current_north),
                    target_COG=0.0,
                    boat_water_speed=2.0,
                )

                self.assertEqual(water, ENUVector(0.0, 2.0))
                self.assertEqual(
                    ground, ENUVector(0.0, expected_ground_north)
                )
                self.assertEqual(ctw, 0.0)

    def test_zero_water_speed_has_no_ctw(self):
        current = ENUVector(0.0, -1.0)

        water, ground, ctw = calculate_target_velocities(
            current=current,
            target_COG=0.0,
            boat_water_speed=0.0,
        )

        self.assertEqual(water, ENUVector(0.0, 0.0))
        self.assertEqual(ground, current)
        self.assertIsNone(ctw)

    def test_equal_cross_current_bound_is_allowed(self):
        water, ground, ctw = calculate_target_velocities(
            current=ENUVector(2.0, 1.0),
            target_COG=0.0,
            boat_water_speed=2.0,
        )

        self.assertAlmostEqual(water.east, -2.0, places=12)
        self.assertAlmostEqual(water.north, 0.0, places=12)
        self.assertAlmostEqual(ground.east, 0.0, places=12)
        self.assertAlmostEqual(ground.north, 1.0, places=12)
        self.assertAlmostEqual(ctw, -pi / 2.0, places=12)

    def test_insufficient_cross_current_cancellation_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_target_velocities(
                current=ENUVector(3.0, 0.0),
                target_COG=0.0,
                boat_water_speed=2.0,
            )

    def test_no_current_and_following_current(self):
        cases = [(0.0, 2.0), (1.0, 3.0)]

        for current_north, expected_ground_north in cases:
            with self.subTest(current_north=current_north):
                water, ground, ctw = calculate_target_velocities(
                    current=ENUVector(0.0, current_north),
                    target_COG=0.0,
                    boat_water_speed=2.0,
                )

                self.assertEqual(water, ENUVector(0.0, 2.0))
                self.assertEqual(
                    ground, ENUVector(0.0, expected_ground_north)
                )
                self.assertEqual(ctw, 0.0)

    def test_negative_water_speed_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            calculate_target_velocities(
                current=ENUVector(0.0, 0.0),
                target_COG=0.0,
                boat_water_speed=-1.0,
            )

    def test_nonfinite_inputs_are_rejected(self):
        for bad_value in (float("nan"), float("inf"), -float("inf")):
            cases = [
                ("current.east", ENUVector(bad_value, 0.0), 0.0, 2.0),
                ("current.north", ENUVector(0.0, bad_value), 0.0, 2.0),
                ("target_COG", ENUVector(0.0, 0.0), bad_value, 2.0),
                ("boat_water_speed", ENUVector(0.0, 0.0), 0.0, bad_value),
            ]

            for name, current, cog, speed in cases:
                with self.subTest(input=name, value=bad_value):
                    with self.assertRaisesRegex(ValueError, "must be finite"):
                        calculate_target_velocities(
                            current=current,
                            target_COG=cog,
                            boat_water_speed=speed,
                        )

    def test_zero_water_speed_with_cross_current_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "cannot cancel"):
            calculate_target_velocities(
                current=ENUVector(0.5, 0.0),
                target_COG=0.0,
                boat_water_speed=0.0,
            )


class TestMinimumNavigationSpeed(unittest.TestCase):
    def test_known_bounds_and_resulting_ground_progress(self):
        margin = 0.01  # Numerical margin in m/s, for these tests only.

        # current, target COG, boundary before adding the margin
        cases = [
            (ENUVector(0.0, 0.0), 0.0, 0.0),        # No current.
            (ENUVector(0.0, 2.0), 0.0, 0.0),        # Following current.
            (ENUVector(1.0, 0.0), 0.0, 1.0),        # Cross-current.
            (ENUVector(0.0, -2.0), 0.0, 2.0),       # Opposing current.
            (ENUVector(1.0, -2.0), 0.0, sqrt(5.0)), # Both constraints.
            (ENUVector(1.0, 2.0), 0.0, 1.0),        # Cross + following.
            (ENUVector(-2.0, 1.0), pi / 2, sqrt(5.0)),
        ]

        for current, target_cog, boundary in cases:
            with self.subTest(current=current, target_cog=target_cog):
                speed = calculate_minimum_navigation_speed(
                    current=current,
                    target_COG=target_cog,
                    speed_margin=margin,
                )

                self.assertAlmostEqual(
                    speed, boundary + margin, places=12
                )

                _, ground, _ = calculate_target_velocities(
                    current=current,
                    target_COG=target_cog,
                    boat_water_speed=speed,
                )

                cross_track = (
                    ground.east * cos(target_cog)
                    - ground.north * sin(target_cog)
                )
                along_track = (
                    ground.east * sin(target_cog)
                    + ground.north * cos(target_cog)
                )

                self.assertAlmostEqual(cross_track, 0.0, places=12)
                self.assertGreater(along_track, 0.0)

    def test_rejects_invalid_speed_margin(self):
        for margin in (0.0, -0.01, float("nan"),
                       float("inf"), -float("inf")):
            with self.subTest(margin=margin):
                with self.assertRaises(ValueError):
                    calculate_minimum_navigation_speed(
                        current=ENUVector(0.0, 0.0),
                        target_COG=0.0,
                        speed_margin=margin,
                    )

    def test_rejects_nonfinite_current_or_target(self):
        for invalid in (float("nan"), float("inf"), -float("inf")):
            cases = [
                (ENUVector(invalid, 0.0), 0.0),
                (ENUVector(0.0, invalid), 0.0),
                (ENUVector(0.0, 0.0), invalid),
            ]

            for current, target_cog in cases:
                with self.subTest(current=current, target_cog=target_cog):
                    with self.assertRaises(ValueError):
                        calculate_minimum_navigation_speed(
                            current=current,
                            target_COG=target_cog,
                            speed_margin=0.01,
                        )


class TestVelocityState(unittest.TestCase):
    """
    Check velocity relationships, coordinate rotations, and derived angles.
    """

    def _make_state(self, **overrides):
        """Build a northbound candidate; override inputs for each case."""
        inputs = {
            "current": ENUVector(0.0, 0.0),
            "wind_velocity": ENUVector(-3.0, -4.0),
            "target_COG": 0.0,
            "speed_through_water": 2.0,
            "heading": 0.0,
        }
        inputs.update(overrides)
        return calculate_velocity_state(**inputs)

    def _assert_vectors(self, state, expected_vectors):
        """Compare vector components and identify failures by field."""
        for field, expected in expected_vectors.items():
            actual = getattr(state, field)
            for component in (0, 1):
                with self.subTest(field=field, component=component):
                    self.assertAlmostEqual(
                        actual[component], expected[component], places=12
                    )

    def test_cardinal_headings(self):
        # Each case describes the same motion in different Earth directions.
        # No current: CTW equals heading, and leeway is zero.
        # Rotating Earth inputs should preserve the boat-frame outputs.
        cases = (
            ("north", 0.0, ENUVector(-3.0, -4.0), (0.0, 2.0)),
            ("east", pi / 2, ENUVector(-4.0, 3.0), (2.0, 0.0)),
            ("south", pi, ENUVector(3.0, 4.0), (0.0, -2.0)),
            ("west", 3 * pi / 2, ENUVector(4.0, -3.0), (-2.0, 0.0)),
        )

        for name, heading, wind, earth_velocity in cases:
            with self.subTest(heading=name):
                state = self._make_state(
                    heading=heading,
                    target_COG=heading,
                    wind_velocity=wind,
                )
                self._assert_vectors(state, {
                    "velocity_through_water_enu": earth_velocity,
                    "velocity_over_ground_enu": earth_velocity,
                    "velocity_through_water_boat_frame": (0.0, 2.0),
                    "velocity_over_ground_boat_frame": (0.0, 2.0),
                    "apparent_current_velocity_boat_frame": (0.0, -2.0),
                    "apparent_wind_velocity_boat_frame": (-3.0, -6.0),
                })
                # Apparent air velocity is (-3, -6) in boat axes.
                # Its opposite, (3, 6), is the wind FROM direction.
                self.assertAlmostEqual(
                    state.apparent_wind_speed, sqrt(45), places=12
                )
                self.assertAlmostEqual(
                    state.apparent_wind_angle, atan2(3, 6), places=12
                )
                self.assertAlmostEqual(
                    state.course_through_water, heading, places=12
                )
                self.assertAlmostEqual(state.leeway_angle, 0.0, places=12)

    def test_cross_current_updates_relative_velocities(self):
        # Eastward current requires westward water-relative motion.
        # STW = 2: cancelling 1 east leaves sqrt(2**2 - 1**2) north.
        # The air input makes apparent air velocity exactly (-3, -4).
        # CTW is -30 degrees relative to true north, equivalent to 330 degrees.
        # Heading is 0 degrees, so leeway is -30 degrees toward port.
        # This case verifies the navigation mathematics.
        north_speed = sqrt(3)
        state = self._make_state(
            current=ENUVector(1.0, 0.0),
            wind_velocity=ENUVector(-3.0, north_speed - 4.0),
        )
        self._assert_vectors(state, {
            "velocity_through_water_enu": (-1.0, north_speed),
            "velocity_over_ground_enu": (0.0, north_speed),
            "velocity_through_water_boat_frame": (-1.0, north_speed),
            "velocity_over_ground_boat_frame": (0.0, north_speed),
            "apparent_current_velocity_boat_frame": (1.0, -north_speed),
            "apparent_wind_velocity_boat_frame": (-3.0, -4.0),
        })
        self.assertAlmostEqual(state.apparent_wind_speed, 5.0, places=12)
        self.assertAlmostEqual(
            state.apparent_wind_angle, atan2(3, 4), places=12
        )
        self.assertAlmostEqual(
            state.course_through_water, -pi / 6, places=12
        )
        self.assertAlmostEqual(state.leeway_angle, -pi / 6, places=12)

    def test_apparent_wind_angle_uses_signed_from_direction(self):
        # At rest, apparent air velocity equals environmental air velocity.
        # Reverse that vector to get the wind FROM direction.
        # Starboard angles are positive; port angles are negative.
        # Stern is -pi because the wrapping interval is [-pi, pi).
        cases = (
            ("bow", ENUVector(0.0, -1.0), 0.0),
            ("starboard", ENUVector(-1.0, 0.0), pi / 2),
            ("port", ENUVector(1.0, 0.0), -pi / 2),
            ("stern", ENUVector(0.0, 1.0), -pi),
            ("starboard bow", ENUVector(-1.0, -1.0), pi / 4),
            ("port bow", ENUVector(1.0, -1.0), -pi / 4),
        )

        for name, wind, expected_angle in cases:
            with self.subTest(wind_from=name):
                state = self._make_state(
                    speed_through_water=0.0,
                    wind_velocity=wind,
                )
                self.assertAlmostEqual(
                    state.apparent_wind_angle, expected_angle, places=12
                )

    def test_leeway_wraps_across_north(self):
        # Course, heading, and expected leeway in degrees.
        cases = (
            (350.0, 10.0, -20.0),  # Cross north toward port.
            (10.0, 350.0, 20.0),   # Cross north toward starboard.
            (1.0, 361.0, 0.0),     # Heading may exceed 360 degrees.
            (350.0, -10.0, 0.0),   # Negative heading is also equivalent.
        )

        for course, heading, expected_leeway in cases:
            with self.subTest(course=course, heading=heading):
                state = self._make_state(
                    target_COG=radians(course),
                    heading=radians(heading),
                )
                self.assertAlmostEqual(
                    state.course_through_water, radians(course), places=12
                )
                self.assertAlmostEqual(
                    state.leeway_angle, radians(expected_leeway), places=12
                )

    def test_zero_apparent_wind_has_no_angle(self):
        # Air and boat share the same ground velocity: relative wind is zero.
        # AWA must be None, while CTW and leeway remain defined.
        state = self._make_state(wind_velocity=ENUVector(0.0, 2.0))
        self._assert_vectors(state, {
            "apparent_wind_velocity_boat_frame": (0.0, 0.0),
        })
        self.assertEqual(state.apparent_wind_speed, 0.0)
        self.assertIsNone(state.apparent_wind_angle)
        self.assertAlmostEqual(state.course_through_water, 0.0, places=12)
        self.assertAlmostEqual(state.leeway_angle, 0.0, places=12)

    def test_zero_stw_drift_has_no_ctw_or_leeway(self):
        # The boat drifts with the water, so hull-relative water is stationary.
        # Ground drift is (0, 0.5); air minus drift gives (2, 0).
        # Air moves toward starboard, so wind comes FROM port: AWA = -90.
        # Zero STW leaves CTW and leeway undefined despite ground motion.
        state = self._make_state(
            speed_through_water=0.0,
            current=ENUVector(0.0, 0.5),
            wind_velocity=ENUVector(2.0, 0.5),
        )
        self._assert_vectors(state, {
            "velocity_through_water_enu": (0.0, 0.0),
            "velocity_over_ground_enu": (0.0, 0.5),
            "velocity_through_water_boat_frame": (0.0, 0.0),
            "velocity_over_ground_boat_frame": (0.0, 0.5),
            "apparent_current_velocity_boat_frame": (0.0, 0.0),
            "apparent_wind_velocity_boat_frame": (2.0, 0.0),
        })
        self.assertAlmostEqual(state.apparent_wind_speed, 2.0, places=12)
        self.assertAlmostEqual(
            state.apparent_wind_angle, -pi / 2, places=12
        )
        self.assertIsNone(state.course_through_water)
        self.assertIsNone(state.leeway_angle)

    def test_zero_and_negative_ground_progress_are_preserved(self):
        # Keep candidates even without progress; the solver decides acceptance.
        # Water-relative velocity stays northward at 2 in both cases.
        # Air is stationary relative to Earth.
        cases = (
            (-2.0, 0.0, None),  # Stationary over ground: no apparent wind.
            (-3.0, -1.0, -pi),  # Southward over ground: wind FROM stern.
        )

        for current_north, ground_north, expected_angle in cases:
            with self.subTest(current_north=current_north):
                state = self._make_state(
                    current=ENUVector(0.0, current_north),
                    wind_velocity=ENUVector(0.0, 0.0),
                )
                self._assert_vectors(state, {
                    "velocity_through_water_enu": (0.0, 2.0),
                    "velocity_over_ground_enu": (0.0, ground_north),
                    "velocity_through_water_boat_frame": (0.0, 2.0),
                    "velocity_over_ground_boat_frame": (0.0, ground_north),
                    "apparent_current_velocity_boat_frame": (0.0, -2.0),
                    "apparent_wind_velocity_boat_frame": (0.0, -ground_north),
                })
                self.assertAlmostEqual(
                    state.apparent_wind_speed, abs(ground_north), places=12
                )
                self.assertAlmostEqual(
                    state.course_through_water, 0.0, places=12
                )
                self.assertAlmostEqual(state.leeway_angle, 0.0, places=12)

                if expected_angle is None:
                    self.assertIsNone(state.apparent_wind_angle)
                else:
                    self.assertAlmostEqual(
                        state.apparent_wind_angle, expected_angle, places=12
                    )

    def test_nonfinite_heading_and_wind_are_rejected(self):
        # Current, target COG, and STW validation are covered by helper tests.
        # Here we check the extra inputs validated by the shared function.
        # Try each field with NaN and both positive and negative infinity.
        for bad in (float("nan"), float("inf"), -float("inf")):
            cases = (
                ("heading", {"heading": bad}),
                ("wind.east", {"wind_velocity": ENUVector(bad, 0.0)}),
                ("wind.north", {"wind_velocity": ENUVector(0.0, bad)}),
            )
            for field, overrides in cases:
                with self.subTest(field=field, value=bad):
                    with self.assertRaisesRegex(ValueError, "finite"):
                        self._make_state(**overrides)

    def test_rejects_insufficient_speed(self):
        # The default target is north and STW is 2 m/s.
        # An eastward current of 3 m/s requires 3 m/s westward through water.
        # Expect an error because the supplied STW cannot cancel that current.
        with self.assertRaisesRegex(ValueError, "cannot cancel"):
            self._make_state(current=ENUVector(3.0, 0.0))


if __name__ == "__main__":
    unittest.main()
