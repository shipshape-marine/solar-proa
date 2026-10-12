import unittest
from math import pi, radians

from src.voyage_simulation.inputs import (
    EARTH_RADIUS,
    EnvironmentInput,
    NavInput,
    SailInput,
    interpolate_table,
)


class TestNavInput(unittest.TestCase):
    def make_nav(self, **overrides) -> NavInput:
        """Provide a valid default case, overriding fields for each test."""
        values = {
            "current_latitude": 0.0,
            "current_longitude": 0.0,
            "target_latitude": 1.0,
            "target_longitude": 0.0,
            "arrival_tolerance": 0.0,
        }
        values.update(overrides)
        return NavInput(**values)

    def test_coordinate_boundaries_are_accepted(self):
        nav = self.make_nav(
            current_latitude=-90.0,
            current_longitude=-180.0,
            target_latitude=90.0,
            target_longitude=180.0,
        )

        self.assertEqual(nav.current_latitude, -90.0)
        self.assertEqual(nav.target_longitude, 180.0)

    def test_out_of_range_coordinates_are_rejected(self):
        limits = {
            "current_latitude": 90.0,
            "target_latitude": 90.0,
            "current_longitude": 180.0,
            "target_longitude": 180.0,
        }

        for name, limit in limits.items():
            for value in (-limit - 0.1, limit + 0.1):
                with self.subTest(field=name, value=value):
                    with self.assertRaisesRegex(ValueError, name):
                        self.make_nav(**{name: value})

    def test_nonfinite_values_are_rejected(self):
        fields = (
            "current_latitude",
            "current_longitude",
            "target_latitude",
            "target_longitude",
            "arrival_tolerance",
        )

        for name in fields:
            for value in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(field=name, value=value):
                    with self.assertRaisesRegex(ValueError, f"{name} must be finite"):
                        self.make_nav(**{name: value})

    def test_negative_arrival_tolerance_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "arrival_tolerance cannot be negative"):
            self.make_nav(arrival_tolerance=-1.0)

    def test_simple_distance_and_bearing_cases(self):
        # One degree along a meridian or the equator on the chosen sphere.
        expected_distance = EARTH_RADIUS * radians(1.0)

        cases = (
            ("north", 1.0, 0.0, 0.0),
            ("east", 0.0, 1.0, pi / 2.0),
        )

        for name, latitude, longitude, expected_bearing in cases:
            with self.subTest(direction=name):
                nav = self.make_nav(
                    target_latitude=latitude,
                    target_longitude=longitude,
                )

                self.assertAlmostEqual(nav.distance_to_target(), expected_distance, places=6)
                self.assertAlmostEqual(nav.target_COG(), expected_bearing, places=12)

    def test_arrival_tolerance_is_inclusive(self):
        distance = self.make_nav().distance_to_target()

        self.assertFalse(self.make_nav(arrival_tolerance=distance - 1.0).has_arrived())
        self.assertTrue(self.make_nav(arrival_tolerance=distance).has_arrived())
        self.assertTrue(self.make_nav(arrival_tolerance=distance + 1.0).has_arrived())

    def test_identical_positions_mean_arrived_with_undefined_bearing(self):
        nav = self.make_nav(target_latitude=0.0)

        self.assertEqual(nav.distance_to_target(), 0.0)
        self.assertTrue(nav.has_arrived())

        with self.assertRaisesRegex(ValueError, "undefined"):
            nav.target_COG()


class TestEnvironmentInput(unittest.TestCase):
    def make_environment(self, **overrides) -> EnvironmentInput:
        """Create a valid synthetic fixture, overriding selected fields."""
        values = {
            "wind_to_east": 3.0,
            "wind_to_north": 4.0,
            "current_to_east": 0.6,
            "current_to_north": 0.8,
            "air_density": 1.2,
            "water_density": 1000.0,
            "water_kinematic_viscosity": 1e-6,
        }
        values.update(overrides)
        return EnvironmentInput(**values)

    def test_signed_velocity_components_and_speeds(self):
        environment = self.make_environment(
            wind_to_east=-3.0,
            wind_to_north=-4.0,
            current_to_east=-0.6,
            current_to_north=-0.8,
        )

        self.assertAlmostEqual(environment.wind_speed(), 5.0)
        self.assertAlmostEqual(environment.current_speed(), 1.0)

    def test_nonfinite_values_are_rejected(self):
        fields = (
            "wind_to_east",
            "wind_to_north",
            "current_to_east",
            "current_to_north",
            "air_density",
            "water_density",
            "water_kinematic_viscosity",
        )

        for name in fields:
            for value in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(field=name, value=value):
                    with self.assertRaisesRegex(ValueError, f"{name} must be finite"):
                        self.make_environment(**{name: value})

    def test_material_properties_must_be_positive(self):
        fields = (
            "air_density",
            "water_density",
            "water_kinematic_viscosity",
        )

        for name in fields:
            for value in (None, 0.0, -1.0):
                with self.subTest(field=name, value=value):
                    with self.assertRaisesRegex(ValueError, f"{name} must be finite and positive"):
                        self.make_environment(**{name: value})

    def test_viscosity_is_required(self):
        with self.assertRaisesRegex(TypeError, "water_kinematic_viscosity"):
            EnvironmentInput(
                wind_to_east=3.0,
                wind_to_north=4.0,
                current_to_east=0.6,
                current_to_north=0.8,
                air_density=1.2,
                water_density=1000.0,
            )

    def test_cardinal_direction_helpers(self):
        # Components describe motion TOWARD a direction.
        cases = (
            ("east", 1.0, 0.0, pi / 2.0, 3.0 * pi / 2.0),
            ("north", 0.0, 1.0, 0.0, pi),
            ("west", -1.0, 0.0, 3.0 * pi / 2.0, pi / 2.0),
            ("south", 0.0, -1.0, pi, 0.0),
        )

        for name, east, north, expected_to, expected_from in cases:
            with self.subTest(direction=name):
                environment = self.make_environment(
                    wind_to_east=east,
                    wind_to_north=north,
                    current_to_east=2.0 * east,
                    current_to_north=2.0 * north,
                )

                self.assertAlmostEqual(environment.wind_direction_to(), expected_to)
                self.assertAlmostEqual(environment.wind_direction_from(), expected_from)
                self.assertAlmostEqual(environment.current_direction_to(), expected_to)

    def test_zero_vectors_have_undefined_directions(self):
        environment = self.make_environment(
            wind_to_east=0.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
        )

        self.assertEqual(environment.wind_speed(), 0.0)
        self.assertEqual(environment.current_speed(), 0.0)
        self.assertIsNone(environment.wind_direction_to())
        self.assertIsNone(environment.wind_direction_from())
        self.assertIsNone(environment.current_direction_to())


class TestCoefficientLookup(unittest.TestCase):
    def setUp(self):
        # Synthetic values with simple expected results for interpolation.
        self.lift_table = [
            (0.0, 0.0),
            (pi / 2, 1.0),
            (pi, -0.5),
        ]
        self.drag_table = [
            (0.0, 0.1),
            (pi / 2, 0.3),
            (pi, 0.9),
        ]
        self.sail = SailInput(
            sail_height=5.0,
            sail_width=4.0,
            reefing_percentage=0.0,
            lift_table=self.lift_table,
            drag_table=self.drag_table,
        )

    def test_exact_table_angles(self):
        for angle, expected in self.lift_table:
            with self.subTest(angle=angle):
                self.assertEqual(
                    interpolate_table(self.lift_table, angle), expected
                )

    def test_intermediate_angles(self):
        # Midpoints and a point inside the negative-lift region.
        cases = (
            (pi / 4, 0.5),
            (3 * pi / 4, 0.25),
            (7 * pi / 8, -0.125),
        )
        for angle, expected in cases:
            with self.subTest(angle=angle):
                self.assertAlmostEqual(
                    interpolate_table(self.lift_table, angle),
                    expected,
                    places=12,
                )

    def test_uncovered_angles_are_rejected(self):
        # This table covers only 30 to 90 degrees.
        table = [(pi / 6, 0.2), (pi / 2, 0.8)]
        for angle in (0.0, 3 * pi / 4):
            with self.subTest(angle=angle):
                with self.assertRaisesRegex(ValueError, "outside"):
                    interpolate_table(table, angle)

    def test_nonfinite_angles_are_rejected(self):
        for angle in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(angle=angle):
                with self.assertRaisesRegex(ValueError, "finite"):
                    interpolate_table(self.lift_table, angle)

    def test_signed_awa_uses_the_same_coefficients(self):
        # Wind-side sign is retained separately for constructing forces.
        for angle in (pi / 4, -pi / 4):
            with self.subTest(angle=angle):
                self.assertAlmostEqual(
                    self.sail.lift_coefficient(angle), 0.5, places=12
                )
                self.assertAlmostEqual(
                    self.sail.drag_coefficient(angle), 0.2, places=12
                )

        for angle in (pi, -pi):
            with self.subTest(angle=angle):
                self.assertEqual(self.sail.lift_coefficient(angle), -0.5)
                self.assertEqual(self.sail.drag_coefficient(angle), 0.9)

    def test_invalid_tables_are_rejected(self):
        tables = (
            [],
            [(0.0, 0.0)],
            [(0.0, 0.0), (pi,)],
            [(0.0, 0.0), (0.0, 1.0)],
            [(pi, 1.0), (0.0, 0.0)],
            [(-0.1, 0.0), (pi, 1.0)],
            [(0.0, 0.0), (pi + 0.1, 1.0)],
            [(0.0, 0.0), (pi, float("nan"))],
        )
        for table in tables:
            with self.subTest(table=table):
                with self.assertRaises(ValueError):
                    interpolate_table(table, 0.0)

    def test_negative_drag_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            SailInput(
                sail_height=5.0,
                sail_width=4.0,
                reefing_percentage=0.0,
                lift_table=self.lift_table,
                drag_table=[(0.0, 0.1), (pi, -0.1)],
            )

    def test_changed_drag_table_is_rechecked(self):
        # Frozen dataclasses still contain mutable lists.
        # A later table edit must also obey the nonnegative-drag rule.
        self.sail.drag_table[-1] = (pi, -0.1)
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            self.sail.drag_coefficient(pi)


if __name__ == "__main__":
    unittest.main()
