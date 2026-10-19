"""Load prepared hull measurements obtained from FreeCAD worker"""

import json
from pathlib import Path

from src.voyage_simulation.inputs import HullInput


def load_hull_inputs(path: str | Path) -> dict[str, HullInput]:
    """Read schema-v1 hull geometry in metres and square metres.

    Source and flotation metadata remain in the original JSON.
    Validates and loads the parameters from the JSON.

    Returns a dictionary containing one HullInput object per hull component,
    indexed by the component name (e.g. ama, vaka).
    """
    with Path(path).open(encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Hull JSON must contain an object")

    schema_version = data.get("schema_version")
    if type(schema_version) is not int or schema_version != 1:
        raise ValueError("Unsupported hull JSON schema_version")

    expected_units = {
        "draft": "m",
        "submerged_length": "m",
        "wetted_surface_area": "m^2",
    }
    units = data.get("units")

    if not isinstance(units, dict) or any(
        units.get(name) != unit
        for name, unit in expected_units.items()
    ):
        raise ValueError("Hull geometry must use metres and square metres")

    hulls = data.get("hulls")
    if not isinstance(hulls, dict) or not hulls:
        raise ValueError("'hulls' must be a nonempty object")

    result = {}

    for name, record in hulls.items():
        if not name.strip():
            raise ValueError("Hull names must be nonempty")

        if not isinstance(record, dict):
            raise ValueError(f"Hull '{name}' must contain an object")

        values = {
            field: record.get(field)
            for field in expected_units
        }

        # Reject missing fields, strings and booleans.
        if any(type(value) not in (int, float) for value in values.values()):
            raise ValueError(f"Hull '{name}' geometry must contain numbers")

        try:
            # HullInput checks finite, nonnegative values and requires
            # either fully positive immersed geometry or all-zero dry geometry.
            result[name] = HullInput(**values)
        except (ValueError, OverflowError) as error:
            raise ValueError(f"Invalid geometry for hull '{name}': {error}") from error

    return result



"""
Expected JSON schema
See hull_values_worker.py

{
  "schema_version": <version number>,
  "sources": {
    "design": "<path>",
    "materials": "<path>",
    "hull_groups": "<path>",
    "shipshape_version": "<version number>"
  },
  "units": {
    "draft": "m",
    "submerged_length": "m",
    "wetted_surface_area": "m^2"
  },
  "flotation": {
    "total_mass_kg": <float>,
    "water_density_kg_m3": <float>,
    "heel_deg": <float>,
    "pitch_deg": <float>,
    "z_offset_mm": <float>,
    "waterline_z_m": <float>,
    "relative_force_tolerance": <float>,
    "relative_force_error": <float>
  },
  "hulls": {
    "ama": {
      "draft": <float>,
      "submerged_length": <float>,
      "wetted_surface_area": <float>
    },
    "vaka": {
      "draft": 0.2788085938500001,
      "submerged_length": <float>,
      "wetted_surface_area": <float>
    }
  }
}
"""


