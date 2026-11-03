import copy
import json
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import patch

from src.voyage_simulation.inputs import (
    BoatInput,
    EnvironmentInput,
    HullInput,
)
from src.voyage_simulation.voyage_inputs import load_voyage_inputs


class TestLoadVoyageInputs(unittest.TestCase):
    def setUp(self):
        self.path = (
            Path(__file__).resolve().parents[1]
            / "mock_inputs"
            / "voyage.test1.json"
        )
        self.data = json.loads(self.path.read_text(encoding="utf-8"))

        # Input-processing fixture, not a performance prediction.
        self.boat = BoatInput(
            sails=(),
            vaka=HullInput(0.3, 10.0, 20.0),
            ama=HullInput(0.0, 0.0, 0.0),
        )

    def load_modified(self, data):
        """Process modified JSON without writing a temporary file."""
        with patch(
            "src.voyage_simulation.voyage_inputs.Path.read_text",
            return_value=json.dumps(data),
        ):
            return load_voyage_inputs(self.path, self.boat)

    def test_conditions_match_every_segment(self):
        """Each segment receives its original leg's conditions."""
        voyage, environments = load_voyage_inputs(
            self.path,
            self.boat,
        )

        self.assertIs(voyage.boat_input, self.boat)
        self.assertEqual(len(voyage.segments), 6)
        self.assertEqual(len(environments), 6)
        self.assertEqual(
            tuple(segment.leg_index for segment in voyage.segments),
            (0, 0, 0, 1, 1, 1),
        )

        for segment, environment in zip(
            voyage.segments, environments
        ):
            with self.subTest(
                leg=segment.leg_index,
                segment=segment.segment_index,
            ):
                expected = EnvironmentInput(
                    **self.data["conditions_by_leg"][segment.leg_index]
                )
                self.assertEqual(environment, expected)

    def test_departure_time_is_normalized_and_must_be_aware(self):
        voyage, _ = load_voyage_inputs(self.path, self.boat)

        self.assertEqual(
            voyage.departure_time,
            datetime(2026, 10, 21, tzinfo=timezone.utc),
        )
        self.assertIs(voyage.departure_time.tzinfo, timezone.utc)

        data = copy.deepcopy(self.data)
        data["departure_time"] = "2026-10-21T08:00:00"

        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            self.load_modified(data)

    def test_missing_or_extra_leg_conditions_are_rejected(self):
        for count in (0, 1, 3):
            with self.subTest(count=count):
                data = copy.deepcopy(self.data)
                row = data["conditions_by_leg"][0]
                data["conditions_by_leg"] = [
                    copy.deepcopy(row) for _ in range(count)
                ]

                with self.assertRaisesRegex(
                    ValueError, "exactly one entry"
                ):
                    self.load_modified(data)

    def test_invalid_environmental_properties_are_rejected(self):
        cases = (
            ("air_density", 0.0),
            ("water_density", -1.0),
            ("water_kinematic_viscosity", 0.0),
        )

        # Validate both original legs, not just the first.
        for leg_index in (0, 1):
            for name, value in cases:
                with self.subTest(leg=leg_index, field=name):
                    data = copy.deepcopy(self.data)
                    data["conditions_by_leg"][leg_index][name] = value

                    with self.assertRaisesRegex(ValueError, name):
                        self.load_modified(data)
