"""Check shared Reynolds arithmetic and unchanged hull-friction integration."""

import unittest
from unittest.mock import patch

from src.voyage_simulation import hydrodynamic as hydro
from src.voyage_simulation.inputs import EnvironmentInput, HullInput
from src.voyage_simulation.vector import BoatVector


class TestSharedHullReynoldsCalculation(unittest.TestCase):
    def test_known_reynolds_values(self):
        self.assertAlmostEqual(
            hydro._calculate_hull_reynolds_number(1.0, 10.0, 1e-6),
            1e7,
        )
        # Computing Re=100 is allowed; ITTC friction rejects it.
        self.assertEqual(
            hydro._calculate_hull_reynolds_number(1.0, 1.0, 0.01),
            100.0,
        )

    def test_zero_speed_or_length_returns_zero(self):
        for speed, length in ((0.0, 10.0), (1.0, 0.0), (0.0, 0.0)):
            with self.subTest(speed=speed, length=length):
                self.assertEqual(
                    hydro._calculate_hull_reynolds_number(speed, length, 1e-6),
                    0.0,
                )

    def test_arithmetic_overflow_and_underflow_are_rejected(self):
        for speed, length, viscosity in (
            (1e308, 10.0, 1e-6),
            (1e-300, 1e-300, 1.0),
        ):
            with self.subTest(speed=speed, length=length):
                with self.assertRaisesRegex(ValueError, "Calculated Reynolds number"):
                    hydro._calculate_hull_reynolds_number(speed, length, viscosity)

    def test_friction_reuses_helper_without_changing_resistance(self):
        with patch.object(
            hydro,
            "_calculate_hull_reynolds_number",
            wraps=hydro._calculate_hull_reynolds_number,
        ) as calculate_reynolds:
            resistance = hydro.calculate_hull_skin_friction(
                boat_water_velocity=BoatVector(0.0, 1.0),
                submerged_length=10.0,
                wetted_surface_area=20.0,
                water_density=1025.0,
                water_kinematic_viscosity=1e-6,
            )

        calculate_reynolds.assert_called_once_with(
            forward_speed=1.0,
            submerged_length=10.0,
            water_kinematic_viscosity=1e-6,
        )
        self.assertAlmostEqual(resistance, 30.75, places=9)


class TestHullModelDiagnostics(unittest.TestCase):
    def setUp(self):
        self.environment = EnvironmentInput(
            wind_to_east=0.0,
            wind_to_north=0.0,
            current_to_east=0.0,
            current_to_north=0.0,
            air_density=1.2,
            water_density=1025.0,
            water_kinematic_viscosity=1e-6,
        )
        self.vaka = HullInput(0.3, 10.0, 20.0)
        self.ama = HullInput(0.2, 5.0, 10.0)

    def test_known_values_reuse_shared_calculation(self):
        with patch.object(
            hydro,
            "_calculate_hull_reynolds_number",
            wraps=hydro._calculate_hull_reynolds_number,
        ) as calculate_reynolds:
            result = hydro.diagnose_hull_model(
                BoatVector(0.0, 1.0), self.vaka, self.ama, self.environment
            )
        self.assertEqual(calculate_reynolds.call_count, 2)
        self.assertAlmostEqual(result.vaka_reynolds_number, 1e7)
        self.assertAlmostEqual(result.ama_reynolds_number, 5e6)
        self.assertEqual(
            result.limitations,
            (
                "ITTC_LOW_RE_APPLICABILITY_UNRESOLVED",
                "SMALL_LEEWAY_VALIDITY_RANGE_UNESTABLISHED",
                "RP2_PREDICTIVE_ACCURACY_UNVALIDATED",
            ),
        )

    def test_stationary_immersed_hulls_have_zero_reynolds_numbers(self):
        result = hydro.diagnose_hull_model(
            BoatVector(0.0, 0.0), self.vaka, self.ama, self.environment
        )
        self.assertEqual(result.vaka_reynolds_number, 0.0)
        self.assertEqual(result.ama_reynolds_number, 0.0)

    def test_dry_hull_has_no_reynolds_number(self):
        dry = HullInput(0.0, 0.0, 0.0)
        for vaka, ama, expected in (
            (self.vaka, dry, (1e7, None)),
            (dry, self.ama, (None, 5e6)),
        ):
            with self.subTest(expected=expected):
                result = hydro.diagnose_hull_model(
                    BoatVector(0.0, 1.0), vaka, ama, self.environment
                )
                for actual, value in zip(
                    (result.vaka_reynolds_number, result.ama_reynolds_number),
                    expected,
                ):
                    if value is None:
                        self.assertIsNone(actual)
                    else:
                        self.assertAlmostEqual(actual, value)

    def test_reynolds_diagnostic_uses_forward_component_not_total_speed(self):
        """Match the existing V1 friction approximation."""
        result = hydro.diagnose_hull_model(
            BoatVector(0.1, 1.0), self.vaka, self.ama, self.environment
        )
        self.assertAlmostEqual(result.vaka_reynolds_number, 1e7)
        self.assertAlmostEqual(result.ama_reynolds_number, 5e6)

    def test_invalid_forward_speed_is_rejected(self):
        for speed in (-1.0, float("nan"), float("inf"), -float("inf")):
            with self.subTest(speed=speed):
                with self.assertRaisesRegex(ValueError, "forward_speed"):
                    hydro.diagnose_hull_model(
                        BoatVector(0.0, speed),
                        self.vaka, self.ama, self.environment,
                    )


if __name__ == "__main__":
    unittest.main()
