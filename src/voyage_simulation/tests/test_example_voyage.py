from contextlib import redirect_stdout
import io
import unittest
from unittest.mock import patch

from src.voyage_simulation import example_voyage as example_module
from src.voyage_simulation.voyage import LegResult, VoyageResult


class TestExampleVoyage(unittest.TestCase):
    def test_complete_and_partial_results_are_reported(self):
        for complete in (True, False):
            with self.subTest(complete=complete):
                def controlled_simulation(
                    voyage_input,
                    segment_environments,
                    **settings,
                ):
                    self.assertEqual(
                        len(segment_environments),
                        len(voyage_input.segments),
                    )
                    self.assertEqual(settings["maximum_speed"], 8.0)

                    segments = (
                        voyage_input.segments
                        if complete
                        else voyage_input.segments[:1]
                    )

                    # Synthetic records for display testing only.
                    records = tuple(
                        LegResult(
                            status=(
                                "EXPLORATORY_DRIFT"
                                if complete else "STATIONARY"
                            ),
                            start_position=segment.navigation.current_position(),
                            target_position=segment.navigation.target_position(),
                            distance_metres=segment.navigation.distance_to_target(),
                            duration_seconds=60.0 if complete else None,
                            ground_velocity=None,
                            attempts=(),
                            selected_attempt_index=None,
                        )
                        for segment in segments
                    )
                    return VoyageResult(voyage_input, records)

                output = io.StringIO()

                with patch.object(
                    example_module,
                    "simulate_voyage",
                    side_effect=controlled_simulation,
                ) as simulator:
                    with redirect_stdout(output):
                        result = example_module.main()

                simulator.assert_called_once()
                self.assertEqual(result.is_complete, complete)

                text = output.getvalue()
                self.assertIn(f"Complete: {complete}", text)

                if complete:
                    self.assertIn("Conditional arrival (UTC):", text)
                    self.assertNotIn("ETA: unavailable", text)
                else:
                    self.assertIn("Complete-voyage ETA: unavailable", text)
                    self.assertNotIn("Conditional arrival (UTC):", text)
