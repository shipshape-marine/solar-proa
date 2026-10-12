"""Load sail coefficient tables from JSON."""

import json
from math import radians
from pathlib import Path

from src.voyage_simulation.inputs import CoefficientTable, validate_coefficient_table


def load_coefficient_tables(
    path: str | Path,
) -> tuple[CoefficientTable, CoefficientTable]:
    """Read lift and drag rows, returning angles in radians."""
    with Path(path).open(encoding="utf-8") as file:
        content = file.read()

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

    return tables[0], tables[1]
