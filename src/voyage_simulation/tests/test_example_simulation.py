"""Check the simulation example's display and start-time forwarding."""

from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from math import radians
import unittest
from unittest.mock import Mock, patch

from src.voyage_simulation import example_simulation as example_module
from src.voyage_simulation.vector import ENUVector
from src.voyage_simulation.voyage import LegResult


class TestExampleLegDisplay(unittest.TestCase):
    def test_example_displays_leg_outcomes_and_forwards_start_time(self):
        """Check display/forwarding using controlled leg results."""
        cases = (
            ("ARRIVED", 0.0, "Conditional duration: 0 s"),
            ("EXPLORATORY_DRIFT", 600.0, "Conditional duration: 600 s"),
            ("OFF_TRACK_DRIFT", None, "Conditional duration: unavailable"),
        )

        for status, duration, expected_text in cases:
            with self.subTest(status=status):
                start = (
                    datetime(2026, 10, 21, 8, 0, tzinfo=timezone.utc)
                    if duration is not None
                    else None
                )
                arrived = status == "ARRIVED"

                controlled_result = LegResult(
                    status=status,
                    start_position=(0.0, 0.0),
                    target_position=(
                        (0.0, 0.0) if arrived else (0.01, 0.0)
                    ),
                    distance_metres=0.0 if arrived else 600.0,
                    duration_seconds=duration,
                    ground_velocity=None if arrived else ENUVector(0.0, 1.0),
                    attempts=(),
                    selected_attempt_index=None,
                    start_time=start,
                )
                output = StringIO()

                with (
                    patch.object(
                        example_module,
                        "simulate_leg",
                        return_value=controlled_result,
                    ) as simulate,
                    redirect_stdout(output),
                ):
                    attempts = example_module.main(start_time=start)

                simulate.assert_called_once()
                self.assertEqual(
                    simulate.call_args.kwargs["start_time"], start
                )
                self.assertEqual(attempts, ())

                displayed = output.getvalue()
                self.assertIn(f"Leg status: {status}", displayed)
                self.assertIn(expected_text, displayed)

                if start is None:
                    self.assertNotIn("Conditional arrival (UTC):", displayed)
                else:
                    self.assertIn(
                        "Conditional arrival (UTC): "
                        + controlled_result.estimated_arrival_time.isoformat(),
                        displayed,
                    )


class TestLegNavigationDisplay(unittest.TestCase):
    def test_available_navigation_values_are_formatted(self):
        # Display-only test double, not an equilibrium prediction.
        result = Mock(
            spec=LegResult,
            speed_through_water=2.0,
            speed_over_ground=1.5,
            velocity_made_good=1.5,
            cross_track_ground_velocity=0.0,
            target_bearing=0.0,
            heading=radians(361.0),
            course_through_water=radians(358.0),
            course_over_ground=0.0,
            leeway_angle=radians(-3.0),
        )
        output = StringIO()

        with redirect_stdout(output):
            example_module.print_leg_navigation(result)

        lines = output.getvalue().splitlines()

        for expected in (
            "STW: 2.000 m/s",
            "SOG: 1.500 m/s",
            "Waypoint VMG: 1.500 m/s",
            "Cross-track ground velocity: 0.000 m/s",
            "Target bearing: 0.000 deg",
            "Heading: 1.000 deg",
            "CTW: 358.000 deg",
            "COG: 0.000 deg",
            "Leeway: -3.000 deg",
        ):
            self.assertIn(expected, lines)

    def test_zero_and_unavailable_values_are_distinguished(self):
        for stationary in (False, True):
            with self.subTest(stationary=stationary):
                result = LegResult(
                    status="STATIONARY" if stationary else "ARRIVED",
                    start_position=(0.0, 0.0),
                    target_position=(
                        (0.01, 0.0) if stationary else (0.0, 0.0)
                    ),
                    distance_metres=100.0 if stationary else 0.0,
                    duration_seconds=None if stationary else 0.0,
                    ground_velocity=(
                        ENUVector(0.0, 0.0) if stationary else None
                    ),
                    attempts=(),
                    selected_attempt_index=None,
                    target_bearing=0.0 if stationary else None,
                    velocity_made_good=0.0 if stationary else None,
                    cross_track_ground_velocity=(
                        0.0 if stationary else None
                    ),
                )
                output = StringIO()

                with redirect_stdout(output):
                    example_module.print_leg_navigation(result)

                lines = output.getvalue().splitlines()

                self.assertIn("Heading: unavailable", lines)
                self.assertIn("CTW: unavailable", lines)
                self.assertIn("COG: unavailable", lines)
                self.assertIn("Leeway: unavailable", lines)

                for label in (
                    "STW",
                    "SOG",
                    "Waypoint VMG",
                    "Cross-track ground velocity",
                ):
                    expected = (
                        f"{label}: 0.000 m/s"
                        if stationary
                        else f"{label}: unavailable"
                    )
                    self.assertIn(expected, lines)
