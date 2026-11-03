from math import isclose

import FreeCAD
import Part

from src.voyage_simulation.hull_values_worker import (
    build_submerged_hull_envelopes,
    calculate_hull_wetted_areas,
    calculate_submerged_hull_dimensions,
)


# FreeCAD dimensions below are millimetres.
# Both boxes extend from z=-500 to z=+500.
first = Part.makeBox(
    1000, 2500, 1000,
    FreeCAD.Vector(1200, -700, -500),
)
second = Part.makeBox(
    1000, 2500, 1000,
    FreeCAD.Vector(1200, 800, -500),
)

# An oversized underwater region, with its top at z=0.
water = Part.makeBox(
    5000, 10000, 2000,
    FreeCAD.Vector(-1000, -3000, -2000),
)

# Clip each box to the underwater region.
submerged = [shape.common(water) for shape in (first, second)]

for shape in submerged:
    assert not shape.isNull()
    assert shape.isValid()
    assert shape.Volume > 0.0

components = {
    "test_hull": submerged,
    "dry_hull": [],
}

dimensions = calculate_submerged_hull_dimensions(components)
envelopes = build_submerged_hull_envelopes(components)
areas = calculate_hull_wetted_areas(envelopes)

assert envelopes["test_hull"].isValid()

assert isclose(
    dimensions["test_hull"]["draft"], 0.5, abs_tol=1e-6
)
assert isclose(
    dimensions["test_hull"]["submerged_length"], 4.0, abs_tol=1e-6
)

# Union must remove the overlap rather than count it twice.
assert isclose(
    envelopes["test_hull"].Volume / 1_000_000_000.0,
    2.0,
    abs_tol=1e-6,
)

# Includes bottom and sides, but not the artificial waterline cap.
assert isclose(areas["test_hull"], 9.0, abs_tol=1e-6)

assert dimensions["dry_hull"] == {
    "draft": 0.0,
    "submerged_length": 0.0,
}
assert envelopes["dry_hull"] is None
assert areas["dry_hull"] == 0.0

print("Dimensions:", dimensions)
print("Wetted areas:", areas)
print("FreeCAD geometry test passed.")



import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.voyage_simulation.hull_values_worker import main
from src.voyage_simulation.hull_inputs import load_hull_inputs


root = Path(
    r"C:\Users\phert\OneDrive - National University of Singapore\FYP\solar-proa"
)

design = root / "artifact/rp2.closehaul.design.FCStd"
materials = root / "constant/material/proa.json"
groups = root / "constant/hull_groups.json"

stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
output = root / "artifact" / (
    f"rp2.closehaul.hulls.{stamp}.{uuid4().hex[:8]}.json"
)

source_hash = hashlib.sha256(design.read_bytes()).hexdigest()
print("Source FCStd SHA-256:", source_hash)

main([
    "--design", str(design),
    "--materials", str(materials),
    "--hull-groups", str(groups),
    "--output", str(output),
])

assert hashlib.sha256(design.read_bytes()).hexdigest() == source_hash

with output.open(encoding="utf-8") as file:
    prepared = json.load(file)

flotation = prepared["flotation"]
assert flotation["heel_deg"] == 0.0
assert flotation["pitch_deg"] == 0.0
assert (
    flotation["relative_force_error"]
    <= flotation["relative_force_tolerance"]
)

hulls = load_hull_inputs(output)

print("\nFresh output:", output)
print("Flotation:", flotation)

for name, hull in hulls.items():
    print(name, hull)

print("Fresh RP2 preparation and loading checkpoint passed.")