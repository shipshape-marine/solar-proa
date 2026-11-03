"""Check numerical roots, acceptance rules and invalid solver inputs.

All residual functions are synthetic fixtures, not RP2 performance models.
These tests require SciPy and target the public solve_equilibrium interface.
"""

import unittest

import numpy as np

from src.voyage_simulation.equilibrium import solve_equilibrium
from src.voyage_simulation.vector import BoatVector


class TestEquilibriumSolver(unittest.TestCase):
    @staticmethod
    def linear_forces(speed, heading_offset):
        # Known root: speed=2 m/s, heading offset=0.2 rad. Multipliers have
        # units N/rad and N/(m/s), respectively.
        return BoatVector(
            100.0 * (heading_offset - 0.2),
            200.0 * (speed - 2.0),
        )

    def _solve(
        self,
        residual_function=None,
        *,
        initial_guess=(1.0, 0.0),
        speed_bounds=(0.1, 4.0),
        heading_offset_bounds=(-1.0, 1.0),
        **settings,
    ):
        settings.setdefault("force_tolerance", 1e-6)

        return solve_equilibrium(
            residual_function=(
                self.linear_forces
                if residual_function is None
                else residual_function
            ),
            initial_guess=initial_guess,
            speed_bounds=speed_bounds,
            heading_offset_bounds=heading_offset_bounds,
            **settings,
        )

    def test_finds_known_root(self):
        """Recover a prescribed interior root and check both forces in N."""
        result = self._solve()

        self.assertTrue(result.force_balance_satisfied)
        self.assertAlmostEqual(result.speed_through_water, 2.0, places=6)
        self.assertAlmostEqual(result.heading_offset, 0.2, places=6)
        self.assertLessEqual(abs(result.residual.starboard), 1e-6)
        self.assertLessEqual(abs(result.residual.forward), 1e-6)

    def test_optimizer_success_does_not_prove_force_balance(self):
        """A flat nonzero minimum may stop successfully without force balance."""
        def constant_forces(speed, heading_offset):
            return BoatVector(2.0, -3.0)

        result = self._solve(constant_forces)

        self.assertTrue(result.optimizer_success)
        self.assertFalse(result.force_balance_satisfied)
        self.assertEqual(result.residual, BoatVector(2.0, -3.0))

    def test_root_outside_bounds_is_not_reported_as_balanced(self):
        """The nearest bounded candidate must not be mistaken for an excluded root."""
        result = self._solve(speed_bounds=(0.1, 1.5))

        self.assertFalse(result.force_balance_satisfied)
        self.assertLessEqual(result.speed_through_water, 1.5)
        self.assertAlmostEqual(result.residual.forward, -100.0, places=4)

    def test_root_near_lower_bound(self):
        """Recover a root just inside the speed bound within the stated tolerance."""
        def forces(speed, heading_offset):
            return BoatVector(
                100.0 * (heading_offset - 0.2),
                100.0 * (speed - 0.11),
            )

        result = self._solve(
            forces,
            initial_guess=(0.5, 0.0),
            speed_bounds=(0.1, 1.0),
            force_tolerance=0.01,
        )

        self.assertTrue(result.force_balance_satisfied)
        self.assertAlmostEqual(result.speed_through_water, 0.11, places=3)
        self.assertGreaterEqual(result.speed_through_water, 0.1)

    def test_different_starts_can_find_different_roots(self):
        """Opposite starting offsets can find the fixture's two distinct roots."""
        def forces(speed, heading_offset):
            return BoatVector(
                100.0 * (heading_offset**2 - 0.04),
                100.0 * (speed - 2.0),
            )

        heading_offsets = []

        for initial_heading_offset in (-0.3, 0.3):
            with self.subTest(initial_heading_offset=initial_heading_offset):
                result = self._solve(
                    forces,
                    initial_guess=(1.0, initial_heading_offset),
                )
                self.assertTrue(result.force_balance_satisfied)
                self.assertAlmostEqual(result.speed_through_water, 2.0, places=5)
                heading_offsets.append(result.heading_offset)

        self.assertEqual(len(heading_offsets), 2)
        self.assertAlmostEqual(heading_offsets[0], -0.2, places=5)
        self.assertAlmostEqual(heading_offsets[1], 0.2, places=5)

    def test_negative_heading_offset_is_preserved(self):
        """Return a negative offset without converting it to a compass angle."""
        def forces(speed, heading_offset):
            return BoatVector(
                100.0 * (heading_offset + 0.2),
                100.0 * (speed - 2.0),
            )

        result = self._solve(
            forces,
            initial_guess=(1.0, 0.0),
            heading_offset_bounds=(-0.5, 0.5),
        )

        self.assertTrue(result.force_balance_satisfied)
        self.assertAlmostEqual(
            result.speed_through_water, 2.0, places=6
        )
        self.assertAlmostEqual(
            result.heading_offset, -0.2, places=6
        )

    def test_rank_deficient_root_does_not_establish_unique_offset(self):
        """Dependent force equations can determine speed but leave the offset free."""
        def forces(speed, heading_offset):
            return BoatVector(
                100.0 * (speed - 2.0),
                200.0 * (speed - 2.0),
            )

        result = self._solve(forces)

        self.assertTrue(result.force_balance_satisfied)
        self.assertAlmostEqual(result.speed_through_water, 2.0, places=5)
        # Neither equation identifies the offset, so no unique offset is asserted.

    def test_halving_relative_difference_step_preserves_known_root(self):
        """Two relative Jacobian step sizes should recover the same nonlinear root."""
        def forces(speed, heading_offset):
            return BoatVector(
                100.0 * (heading_offset - 0.2),
                100.0 * (speed**2 - 4.0),
            )

        for step in (1e-4, 5e-5):
            with self.subTest(diff_step=step):
                result = self._solve(
                    forces,
                    initial_guess=(1.0, 0.1),
                    diff_step=step,
                )
                self.assertTrue(result.force_balance_satisfied)
                self.assertAlmostEqual(result.speed_through_water, 2.0, places=5)
                self.assertAlmostEqual(result.heading_offset, 0.2, places=5)

    def test_invalid_residual_outputs_are_rejected(self):
        """Reject nonfinite forces and residual vectors with the wrong length."""
        for invalid in (
            (float("nan"), 0.0),
            (0.0, float("inf")),
            (0.0, 0.0, 0.0),
        ):
            with self.subTest(residual=invalid):
                with self.assertRaisesRegex(ValueError, "two finite force components"):
                    self._solve(lambda speed, heading_offset: invalid)

    def test_callback_errors_propagate(self):
        """A residual calculation failure must reach the caller unchanged."""
        def forces(speed, heading_offset):
            raise ValueError("fixture failure")

        with self.assertRaisesRegex(ValueError, "fixture failure"):
            self._solve(forces)

    def test_evaluation_limit_is_not_reported_as_force_balance(self):
        """Exhausting the budget far from a root must leave both flags false."""
        result = self._solve(max_nfev=1)

        self.assertFalse(result.optimizer_success)
        self.assertFalse(result.force_balance_satisfied)
        self.assertEqual(result.optimizer_status, 0)
        self.assertEqual(result.optimizer_nfev, 1)
        self.assertGreater(result.residual_evaluations, result.optimizer_nfev)

    def test_invalid_settings_are_rejected(self):
        """Reject bad scales, tolerances, steps, budgets, starting points and bounds."""
        cases = (
            ("zero force scale", {"force_scale": 0.0}),
            ("infinite force scale", {"force_scale": float("inf")}),
            ("zero force tolerance", {"force_tolerance": 0.0}),
            ("nonfinite force tolerance", {"force_tolerance": float("nan")}),
            ("zero difference step", {"diff_step": 0.0}),
            ("negative difference step", {"diff_step": -1.0}),
            ("outside initial speed", {"initial_guess": (9.0, 0.0)}),
            ("reversed speed bounds", {"speed_bounds": (2.0, 1.0)}),
            ("zero evaluation budget", {"max_nfev": 0}),
            ("negative evaluation budget", {"max_nfev": -1}),
            ("fractional evaluation budget", {"max_nfev": 1.5}),
            ("boolean true budget", {"max_nfev": True}),
            ("boolean false budget", {"max_nfev": False}),
            ("NaN evaluation budget", {"max_nfev": float("nan")}),
            ("infinite evaluation budget", {"max_nfev": float("inf")}),
            ("equal speed bounds", {"speed_bounds": (1.0, 1.0)}),
            ("equal heading offset bounds", {"heading_offset_bounds": (0.0, 0.0)}),
            ("NaN lower speed bound", {"speed_bounds": (float("nan"), 4.0)}),
            ("NaN upper speed bound", {"speed_bounds": (0.1, float("nan"))}),
            ("NaN lower heading offset bound", {"heading_offset_bounds": (float("nan"), 1.0)}),
            ("NaN upper heading offset bound", {"heading_offset_bounds": (-1.0, float("nan"))}),
        )

        for name, settings in cases:
            with self.subTest(case=name, settings=settings):
                with self.assertRaises(ValueError):
                    self._solve(**settings)

        for value in (float("nan"), float("inf"), -float("inf")):
            for index, name in enumerate(("speed", "heading_offset")):
                with self.subTest(nonfinite_initial_component=name, value=value):
                    initial_guess = [1.0, 0.0]
                    initial_guess[index] = value
                    with self.assertRaises(ValueError):
                        self._solve(initial_guess=tuple(initial_guess))

    def test_force_tolerance_includes_both_signed_boundaries(self):
        """Exactly +/- tolerance is accepted on either axis, including together."""
        tolerance = 0.5
        for forces in (
            BoatVector(tolerance, 0.0),
            BoatVector(-tolerance, 0.0),
            BoatVector(0.0, tolerance),
            BoatVector(0.0, -tolerance),
            BoatVector(tolerance, -tolerance),
            BoatVector(-tolerance, tolerance),
        ):
            with self.subTest(forces=forces):
                result = self._solve(
                    lambda speed, heading_offset: forces,
                    force_tolerance=tolerance,
                )
                self.assertEqual(result.residual, forces)
                self.assertTrue(result.force_balance_satisfied)

    def test_force_just_outside_either_signed_boundary_is_rejected(self):
        """One representable float beyond either signed component limit fails."""
        tolerance = 0.5
        positive_outside = float(np.nextafter(tolerance, np.inf))
        negative_outside = float(np.nextafter(-tolerance, -np.inf))

        for forces in (
            BoatVector(positive_outside, 0.0),
            BoatVector(negative_outside, 0.0),
            BoatVector(0.0, positive_outside),
            BoatVector(0.0, negative_outside),
        ):
            with self.subTest(forces=forces):
                result = self._solve(
                    lambda speed, heading_offset: forces,
                    force_tolerance=tolerance,
                )
                self.assertEqual(result.residual, forces)
                self.assertFalse(result.force_balance_satisfied)

    def test_force_scale_does_not_change_acceptance_of_fixed_physical_residuals(self):
        """Scaling cannot change the N-based acceptance of the same final forces."""
        tolerance = 0.5
        outside = float(np.nextafter(tolerance, np.inf))
        cases = (
            (BoatVector(tolerance, -tolerance), True),
            (BoatVector(outside, 0.0), False),
            (BoatVector(0.0, -outside), False),
        )

        # Constant residuals hold final physical forces fixed. This does not
        # require arbitrary nonlinear searches to follow identical paths.
        for scale in (1.0, 100.0, 1_000_000.0):
            for forces, expected_acceptance in cases:
                with self.subTest(force_scale=scale, forces=forces):
                    result = self._solve(
                        lambda speed, heading_offset: forces,
                        force_scale=scale,
                        force_tolerance=tolerance,
                    )
                    self.assertEqual(result.residual, forces)
                    self.assertEqual(
                        result.force_balance_satisfied, expected_acceptance
                    )

    def test_budget_exhaustion_can_coexist_with_acceptable_forces(self):
        """A budget-limited candidate may meet our force tolerance independently."""
        # Initial residuals are approximately (0.1, 0.2) N: acceptable at
        # 1 N tolerance, but the nonzero gradient does not meet SciPy's gtol.
        result = self._solve(
            initial_guess=(2.001, 0.201),
            force_tolerance=1.0,
            max_nfev=1,
        )

        self.assertFalse(result.optimizer_success)
        self.assertEqual(result.optimizer_status, 0)
        self.assertEqual(result.optimizer_nfev, 1)
        self.assertTrue(result.force_balance_satisfied)
        self.assertAlmostEqual(result.residual.starboard, 0.1, places=9)
        self.assertAlmostEqual(result.residual.forward, 0.2, places=9)

    def test_initial_equilibrium_needs_no_meaningful_state_change(self):
        """An already balanced interior starting point is accepted without movement."""
        initial_guess = (2.0, 0.2)
        result = self._solve(initial_guess=initial_guess)

        self.assertTrue(result.force_balance_satisfied)
        self.assertAlmostEqual(result.speed_through_water, initial_guess[0], places=12)
        self.assertAlmostEqual(result.heading_offset, initial_guess[1], places=12)
        self.assertEqual(result.residual, BoatVector(0.0, 0.0))

    def test_bound_start_reports_actual_candidate_and_honest_force_acceptance(self):
        """Boundary starts, including zero speed, retain honest results if stalled."""
        cases = (
            ("zero lower speed", (0.0, 0.0), (0.0, 4.0)),
            ("positive lower speed", (0.1, 0.0), (0.1, 4.0)),
            ("upper speed", (4.0, 0.0), (0.1, 4.0)),
            ("lower heading offset", (1.0, -1.0), (0.1, 4.0)),
            ("upper heading offset", (1.0, 1.0), (0.1, 4.0)),
        )

        for name, initial_guess, speed_bounds in cases:
            with self.subTest(case=name):
                result = self._solve(
                    initial_guess=initial_guess,
                    speed_bounds=speed_bounds,
                )

                self.assertGreaterEqual(result.speed_through_water, speed_bounds[0])
                self.assertLessEqual(result.speed_through_water, speed_bounds[1])
                self.assertGreaterEqual(result.heading_offset, -1.0)
                self.assertLessEqual(result.heading_offset, 1.0)

                expected = self.linear_forces(
                    result.speed_through_water, result.heading_offset
                )
                self.assertAlmostEqual(result.residual.starboard, expected.starboard, places=9)
                self.assertAlmostEqual(result.residual.forward, expected.forward, places=9)
                self.assertEqual(
                    result.force_balance_satisfied,
                    all(abs(force) <= 1e-6 for force in expected),
                )
                # Do not demand escape from every boundary start or claim
                # force balance solely because SciPy reports success.

    def test_nearly_singular_full_rank_forces_weakly_identify_the_state(self):
        """A full-rank ill-conditioned fixture admits far-apart tolerance-equivalent states."""
        epsilon = 1e-8
        tolerance = 1e-6
        jacobian = np.array(
            [[100.0, 100.0], [100.0, 100.0 * (1.0 + epsilon)]]
        )
        self.assertEqual(np.linalg.matrix_rank(jacobian), 2)
        self.assertGreater(np.linalg.cond(jacobian), 1e8)

        def forces(speed, heading_offset):
            speed_difference = speed - 2.0
            heading_offset_difference = heading_offset - 0.2
            return BoatVector(
                100.0 * (speed_difference + heading_offset_difference),
                100.0 * (
                    speed_difference + (1.0 + epsilon) * heading_offset_difference
                ),
            )

        # Both states are far from (2, 0.2), yet both satisfy the force
        # tolerance. This demonstrates sensitivity, not statistical confidence.
        initial_guesses = ((1.5, 0.7), (2.5, -0.3))
        self.assertGreater(abs(initial_guesses[0][0] - initial_guesses[1][0]), 0.5)
        self.assertGreater(abs(initial_guesses[0][1] - initial_guesses[1][1]), 0.5)

        for initial_guess in initial_guesses:
            with self.subTest(initial_guess=initial_guess):
                initial_forces = forces(*initial_guess)
                self.assertTrue(all(abs(force) <= tolerance for force in initial_forces))

                result = self._solve(
                    forces,
                    initial_guess=initial_guess,
                    force_tolerance=tolerance,
                )
                self.assertTrue(result.force_balance_satisfied)
                expected = forces(result.speed_through_water, result.heading_offset)
                self.assertAlmostEqual(result.residual.starboard, expected.starboard, places=12)
                self.assertAlmostEqual(result.residual.forward, expected.forward, places=12)
                self.assertTrue(all(abs(force) <= tolerance for force in expected))
                # Do not require the optimizer to retain its starting point,
                # recover a precise state, or emit an unimplemented warning.


if __name__ == "__main__":
    unittest.main()
