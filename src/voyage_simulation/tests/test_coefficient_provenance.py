"""Verify coefficient provenance loading and compatibility."""

import json
import tempfile
import unittest
from hashlib import sha256
from math import pi
from pathlib import Path

from src.voyage_simulation.coefficients import (
    load_coefficient_dataset,
    load_coefficient_tables,
)


class TestCoefficientProvenance(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "coefficients.json"

        self.data = {
            "dataset": "synthetic_fixture",
            "angle_unit": "degrees",
            "source": {"document": "Synthetic test coefficients"},
            "limitations": ["Software-test data, not RP2 measurements"],
            "lift": [[0, 0.0], [90, 1.0], [180, 0.0]],
            "drag": [[0, 0.2], [180, 0.2]],
        }
        self.path.write_text(json.dumps(self.data), encoding="utf-8")

    def test_loader_preserves_metadata_and_file_fingerprint(self):
        provenance = load_coefficient_dataset(self.path).provenance

        self.assertEqual(provenance.dataset, "synthetic_fixture")
        self.assertEqual(provenance.source_file, str(self.path.resolve()))
        self.assertEqual(
            provenance.source_sha256,
            sha256(self.path.read_bytes()).hexdigest(),
        )
        self.assertEqual(provenance.source, self.data["source"])
        self.assertEqual(
            provenance.limitations,
            tuple(self.data["limitations"]),
        )

    def test_existing_two_table_interface_remains_compatible(self):
        dataset = load_coefficient_dataset(self.path)
        lift, drag = load_coefficient_tables(self.path)

        self.assertEqual(lift, dataset.lift_table)
        self.assertEqual(drag, dataset.drag_table)
        self.assertAlmostEqual(lift[1][0], pi / 2.0)

    def test_missing_metadata_does_not_invent_a_source(self):
        data = {
            key: value
            for key, value in self.data.items()
            if key not in ("dataset", "source", "limitations")
        }
        self.path.write_text(json.dumps(data), encoding="utf-8")

        provenance = load_coefficient_dataset(self.path).provenance

        self.assertIsNone(provenance.dataset)
        self.assertEqual(provenance.source, {})
        self.assertEqual(provenance.limitations, ())
        self.assertEqual(provenance.source_file, str(self.path.resolve()))

    def test_malformed_metadata_is_rejected(self):
        for field, invalid in (
            ("dataset", 123),
            ("dataset", ""),
            ("source", []),
            ("limitations", "not a list"),
            ("limitations", [123]),
        ):
            with self.subTest(field=field, value=invalid):
                data = dict(self.data)
                data[field] = invalid
                self.path.write_text(json.dumps(data), encoding="utf-8")

                with self.assertRaises(ValueError):
                    load_coefficient_dataset(self.path)


if __name__ == "__main__":
    unittest.main()
