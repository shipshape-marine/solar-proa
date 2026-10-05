from math import pi
import unittest

from src.voyage_simulation.vector import BoatVector, ENUVector, boat_to_earth, compass_to_enu
from src.voyage_simulation.vector import earth_to_boat, enu_to_compass, wrap_angle


class TestCompassConversions(unittest.TestCase):
    def test_cardinal_directions_to_enu(self):
        cases = [
            (0.0, ENUVector(0.0, 10.0)),
            (pi / 2.0, ENUVector(10.0, 0.0)),
            (pi, ENUVector(0.0, -10.0)),
            (3.0 * pi / 2.0, ENUVector(-10.0, 0.0)),
        ]

        for direction, expected in cases:
            with self.subTest(direction=direction):
                result = compass_to_enu(10.0, direction)
                self.assertAlmostEqual(result.east, expected.east, places=12)
                self.assertAlmostEqual(result.north, expected.north, places=12)

    def test_enu_to_compass(self):
        cases = [
            (ENUVector(0.0, 10.0), 0.0),
            (ENUVector(10.0, 0.0), pi / 2.0),
            (ENUVector(0.0, -10.0), pi),
            (ENUVector(-10.0, 0.0), 3.0 * pi / 2.0),
        ]

        for vector, expected_direction in cases:
            with self.subTest(vector=vector):
                magnitude, direction = enu_to_compass(vector)
                self.assertAlmostEqual(magnitude, 10.0, places=12)
                self.assertAlmostEqual(direction, expected_direction, places=12)

    def test_zero_vector_has_no_direction(self):
        magnitude, direction = enu_to_compass(ENUVector(0.0, 0.0))
        self.assertEqual(magnitude, 0.0)
        self.assertIsNone(direction)

    def test_negative_magnitude_is_rejected(self):
        with self.assertRaises(ValueError):
            compass_to_enu(-1.0, 0.0)


class TestCoordinateTransformations(unittest.TestCase):
    def test_north_facing_boat(self):
        result = earth_to_boat(ENUVector(3.0, 4.0), heading=0.0)
        self.assertAlmostEqual(result.starboard, 3.0, places=12)
        self.assertAlmostEqual(result.forward, 4.0, places=12)

    def test_east_facing_boat(self):
        result = earth_to_boat(ENUVector(3.0, 4.0), heading=pi / 2.0)
        self.assertAlmostEqual(result.starboard, -4.0, places=12)
        self.assertAlmostEqual(result.forward, 3.0, places=12)

    def test_earth_to_boat_to_earth_round_trip(self):
        vectors = [
            ENUVector(3.0, 4.0),
            ENUVector(-2.5, 7.1),
            ENUVector(0.0, 0.0),
        ]
        headings = [0.0, pi / 6.0, pi / 2.0, pi, 7.0]

        for vector in vectors:
            for heading in headings:
                with self.subTest(vector=vector, heading=heading):
                    boat_vector = earth_to_boat(vector, heading)
                    result = boat_to_earth(boat_vector, heading)
                    self.assertAlmostEqual(result.east, vector.east, places=12)
                    self.assertAlmostEqual(result.north, vector.north, places=12)

    def test_boat_to_earth_to_boat_round_trip(self):
        vector = BoatVector(starboard=-1.5, forward=6.0)
        heading = 2.3

        earth_vector = boat_to_earth(vector, heading)
        result = earth_to_boat(earth_vector, heading)

        self.assertAlmostEqual(result.starboard, vector.starboard, places=12)
        self.assertAlmostEqual(result.forward, vector.forward, places=12)


class TestAngleWrapping(unittest.TestCase):
    def test_wrap_angle(self):
        cases = [
            (0.0, 0.0),
            (pi, -pi),
            (-pi, -pi),
            (2.0 * pi, 0.0),
            (3.0 * pi / 2.0, -pi / 2.0),
            (-3.0 * pi / 2.0, pi / 2.0),
        ]

        for angle, expected in cases:
            with self.subTest(angle=angle):
                self.assertAlmostEqual(wrap_angle(angle), expected, places=12)


if __name__ == "__main__":
    unittest.main()