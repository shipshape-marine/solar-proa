import hashlib
import json
from pathlib import Path
from uuid import uuid4

import FreeCAD

from shipshape.physics.center_of_buoyancy import load_hull

from src.voyage_simulation.hull_values_worker import (
    prepare_submerged_components,
    build_submerged_hull_envelopes,
)


root = Path(
    r"C:\Users\phert\OneDrive - National University of Singapore\FYP\solar-proa"
)
prepared_path = root / (
    "artifact/rp2.closehaul.hulls.20261018T101726Z.2fb84d9b.json"
)

with prepared_path.open(encoding="utf-8") as file:
    prepared = json.load(file)

design = Path(prepared["sources"]["design"])

# Ensure we inspect the same FCStd used in the successful checkpoint.
expected_hash = (
    "327798d7ec3302fd1ac36dfdd293d13c6"
    "eeadc908a6ae4a8e37b4863b439c1e2"
)
assert hashlib.sha256(design.read_bytes()).hexdigest() == expected_hash

with Path(prepared["sources"]["hull_groups"]).open(
    encoding="utf-8"
) as file:
    groups = json.load(file)

hull_data = load_hull(str(design), hull_groups=groups)

print("\nSelected source components:")
for component in hull_data["hull_shapes"]:
    print(component["group"], ":", component["label"])

submerged = prepare_submerged_components(
    hull_data,
    groups,
    prepared["flotation"]["z_offset_mm"],
)
envelopes = build_submerged_hull_envelopes(submerged)

inspection = FreeCAD.newDocument("RP2HullInspection")

for index, (name, shape) in enumerate(envelopes.items()):
    if shape is None:
        print(name, ": dry")
        continue

    assert not shape.isNull()
    assert shape.isValid()

    feature = inspection.addObject("Part::Feature", f"Hull{index}")
    feature.Label = f"{name} — submerged envelope"
    feature.Shape = shape.copy()

    print(name, ": solid count =", len(shape.Solids))

inspection.recompute()

inspection_path = root / "artifact" / (
    f"rp2.closehaul.hull_inspection.{uuid4().hex}.FCStd"
)
if inspection_path.exists():
    raise FileExistsError(inspection_path)

inspection.saveAs(str(inspection_path))

assert hashlib.sha256(design.read_bytes()).hexdigest() == expected_hash
print("\nOpen this inspection file in FreeCAD:", inspection_path)