"""Load sail coefficient tables and their original-file provenance."""

import json
from dataclasses import dataclass
from hashlib import sha256
from math import radians
from pathlib import Path

from src.voyage_simulation.inputs import (
    CoefficientProvenance,
    CoefficientTable,
    validate_coefficient_table,
)


@dataclass(frozen=True)
class CoefficientDataset:
    """Tables and their source record.

    Frozen fields do not make the contained lists/dictionary immutable.
    If coefficients are edited, their provenance must be updated before
    reporting them as a derived dataset.
    """

    lift_table: CoefficientTable
    drag_table: CoefficientTable
    provenance: CoefficientProvenance


def load_coefficient_dataset(path: str | Path) -> CoefficientDataset:
    """Load tables and provenance from the same original file bytes."""
    source_path = Path(path).resolve()
    source_bytes = source_path.read_bytes()
    content = source_bytes.decode("utf-8")

    if not content.strip():
        raise ValueError("coefficient json is empty")

    data = json.loads(content)

    if data is None or data == {}:
        raise ValueError("coefficient json is empty")

    if not isinstance(data, dict):
        raise ValueError("Coefficient JSON must contain an object")

    angle_unit = data.get("angle_unit")
    if angle_unit not in ("degrees", "radians"):
        raise ValueError("angle_unit must be 'degrees' or 'radians'")

    tables = []

    for name in ("lift", "drag"):
        rows = data.get(name)
        if rows is None or rows == []:
            raise ValueError(f"{name} rows are empty")

        if not isinstance(rows, list):
            raise ValueError(f"{name} must be a list of coefficient rows")

        table = []

        for index, row in enumerate(rows):
            if not isinstance(row, list) or len(row) != 2:
                raise ValueError(f"{name}[{index}] must contain angle and coefficient")
            if any(type(value) not in (int, float) for value in row):
                raise ValueError(f"{name}[{index}] must contain numbers")

            angle, coefficient = row

            if angle_unit == "degrees":
                try:
                    angle = radians(angle)
                except OverflowError as error:
                    raise ValueError(f"{name} angles must be finite") from error

            table.append((angle, coefficient))

        validate_coefficient_table(
            table,
            name=name,
            require_nonnegative=(name == "drag"),
        )
        tables.append(table)

    dataset_name = data.get("dataset")
    if dataset_name is not None and (not isinstance(dataset_name, str) or not dataset_name.strip()):
        raise ValueError("dataset must be a nonempty string when supplied")

    source = data.get("source", {})
    if not isinstance(source, dict):
        raise ValueError("source must be an object when supplied")

    limitations = data.get("limitations", [])
    if not isinstance(limitations, list) or any(not isinstance(note, str) for note in limitations):
        raise ValueError("limitations must be a list of strings")

    provenance = CoefficientProvenance(
        dataset=dataset_name,
        source_file=str(source_path),
        source_sha256=sha256(source_bytes).hexdigest(),
        source=source,
        limitations=tuple(limitations),
    )

    return CoefficientDataset(
        lift_table=tables[0],
        drag_table=tables[1],
        provenance=provenance,
    )


def load_coefficient_tables(
    path: str | Path,
) -> tuple[CoefficientTable, CoefficientTable]:
    """Compatibility interface returning only lift and drag tables."""
    dataset = load_coefficient_dataset(path)
    return dataset.lift_table, dataset.drag_table
