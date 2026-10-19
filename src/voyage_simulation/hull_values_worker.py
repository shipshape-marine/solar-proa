"""FreeCAD worker for preparing voyage-simulation hull inputs."""

import argparse
import json
import sys
from importlib.metadata import version
from math import isfinite
from pathlib import Path

from shipshape.gz.compute import find_equilibrium_z_at_heel
from shipshape.mass.analyze import analyze_mass
from shipshape.physics.center_of_buoyancy import (
    load_hull,
    transform_shape,
    compute_submerged_volume,
)
from shipshape.physics.geometry import get_backend


def require_input_file(path: Path, suffix: str) -> Path:
    """Return an absolute existing file path with the expected extension."""
    resolved = path.resolve(strict=True)

    if not resolved.is_file():
        raise ValueError(f"Input must be a file: {resolved}")

    if resolved.suffix.lower() != suffix.lower():
        raise ValueError(f"Expected a {suffix} file: {resolved}")

    return resolved


def load_json_object(path: Path) -> dict[str, object]:
    """Read a JSON file and require an object at its root."""
    with path.open(encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError(f"JSON must contain an object: {path}")

    return data


def validate_materials(data: dict[str, object]) -> None:
    """Require named materials with finite nonnegative densities, kg/m^3.

    Expects JSON-loaded data, whose object keys are strings.
    Zero density is permitted for nonphysical display indicators.
    This does not verify CAD material assignments or loading completeness.
    """
    definitions = data.get("materials")

    if not isinstance(definitions, dict) or not definitions:
        raise ValueError("'materials' must be a nonempty object")

    for identifier, material in definitions.items():
        if not identifier.strip():
            raise ValueError("Material identifiers must be nonempty strings")

        if not isinstance(material, dict):
            raise ValueError(f"Material '{identifier}' must be an object")

        name = material.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Material '{identifier}' needs a nonempty name")

        density = material.get("density_kg_m3")

        try:
            valid_density = (
                type(density) in (int, float)
                and isfinite(density)
                and density >= 0.0
            )
        except OverflowError:
            valid_density = False

        if not valid_density:
            raise ValueError(
                f"Material '{identifier}' density_kg_m3 must be a finite nonnegative number"
            )


def validate_hull_groups(data: dict[str, object]) -> None:
    """Validate JSON-loaded hull groups without requiring specific names.

    Checks structure only, not CAD matches, placements or overlaps.
    """
    if not data:
        raise ValueError("Hull groups must contain at least one group")

    for hull_name, patterns in data.items():
        if not hull_name.strip():
            raise ValueError("Hull group names must be nonempty strings")

        if not isinstance(patterns, list) or not patterns:
            raise ValueError(f"Hull group '{hull_name}' must contain a nonempty list")

        for index, pattern in enumerate(patterns):
            if not isinstance(pattern, str) or not pattern.strip():
                raise ValueError(f"Hull group '{hull_name}' pattern {index} must be a nonempty string")


def validate_hull_selection(hull_data: dict, hull_groups: dict) -> None:
    """Require selected components for every configured hull group.

    Checks presence only, not placements, overlaps or immersion.
    """
    selected_groups = {
        component["group"] for component in hull_data["hull_shapes"]
    }

    for hull_name in hull_groups:
        if hull_name not in selected_groups:
            raise ValueError(f"No buoyancy components selected for '{hull_name}'")


def prepare_submerged_components(
    hull_data: dict,
    hull_groups: dict,
    z_offset_mm: float,
) -> dict[str, list]:
    """Return submerged component copies, keyed by configured hull group.

    Geometry and displacement use millimetres; world water level is z=0.
    Components remain separate; their areas are not yet wetted hull areas.
    """
    backend = get_backend()
    submerged_groups = {name: [] for name in hull_groups}

    for component in hull_data["hull_shapes"]:
        positioned = transform_shape(
            component["shape"],
            z_displacement=z_offset_mm,
            pitch_deg=0.0,
            roll_deg=0.0,
            rotation_center=hull_data["rotation_center"],
        )

        bounds = backend.bounding_box(positioned)
        z_min, z_max = bounds[2], bounds[5]

        if z_min >= 0.0:
            continue  # Entire component is above or touching the water.

        if z_max <= 0.0:
            submerged = positioned  # Entire component is underwater.
        else:
            result = compute_submerged_volume(positioned, water_level_z=0.0)
            submerged = result["submerged_shape"]

            if submerged is None:
                raise RuntimeError(
                    f"Clipping returned no shape for '{component['label']}' despite crossing the waterline"
                )

        submerged_groups[component["group"]].append(submerged)

    return submerged_groups


def build_submerged_hull_envelopes(
    submerged_components: dict[str, list],
) -> dict[str, object | None]:
    """Return a Boolean union of each group's submerged components.

    Geometry remains in millimetres. Empty groups return None.
    Assumes the components together represent a filled displacement body.
    Waterline-cut faces remain and must be excluded from wetted area.
    """
    envelopes = {}

    for hull_name, components in submerged_components.items():
        if not components:
            envelopes[hull_name] = None
            continue

        envelope = components[0].copy()
        for component in components[1:]:
            envelope = envelope.fuse(component)
        if envelope.isNull():
            raise RuntimeError(f"Could not build submerged envelope for '{hull_name}'")

        envelopes[hull_name] = envelope

    return envelopes


def calculate_hull_wetted_areas(
    submerged_envelopes: dict[str, object | None],
) -> dict[str, float]:
    """Return provisional wetted surface areas in m^2 per hull group.

    Input envelopes use millimetres, with the waterline at z=0.
    Excludes faces lying within 0.0001 mm of that plane.
    Empty hull groups return zero.

    Assumes filled hull envelopes without unwetted internal faces.
    """
    # Allow small numerical deviations from z=0 after clipping.
    # The tolerance is tiny relative to hull dimensions.
    waterline_tolerance_mm = 0.0001
    wetted_areas = {}

    for hull_name, envelope in submerged_envelopes.items():
        if envelope is None:
            wetted_areas[hull_name] = 0.0
            continue

        wetted_area_mm2 = 0.0

        for face in envelope.Faces:
            bounds = face.BoundBox

            # Cutting the hull solid at the waterline creates an artificial horizontal
            # face at z = 0, called a cap. This face closes the submerged solid for CAD
            # calculations, but does not represent actual hull skin. Its area is
            # therefore excluded from the wetted surface area.
            is_waterline_face = (
                abs(bounds.ZMin) <= waterline_tolerance_mm
                and abs(bounds.ZMax) <= waterline_tolerance_mm
            )
            if is_waterline_face:
                continue

            wetted_area_mm2 += face.Area

        wetted_areas[hull_name] = wetted_area_mm2 / 1_000_000.0

    return wetted_areas


def calculate_submerged_hull_dimensions(
    submerged_components: dict[str, list],
) -> dict[str, dict[str, float]]:
    """Return draft and submerged fore-aft extent in metres per hull group.

    Input shapes are upright, positioned below world water level z=0.
    Backend bounding boxes use millimetres. Empty groups return zeros.
    Assumes selected components represent the hull body's extents.
    Wetted surface area is calculated separately.
    """
    # backend = get_backend()
    dimensions = {}

    for hull_name, components in submerged_components.items():
        if not components:
            dimensions[hull_name] = {
                "draft": 0.0,
                "submerged_length": 0.0,
            }
            continue

        # bounds = [backend.bounding_box(shape) for shape in components]

        # z_min = min(box[2] for box in bounds)
        # y_min = min(box[1] for box in bounds)
        # y_max = max(box[4] for box in bounds)
        bounds = [
            shape.optimalBoundingBox(False, False) for shape in components
        ]

        z_min = min(box.ZMin for box in bounds)
        y_min = min(box.YMin for box in bounds)
        y_max = max(box.YMax for box in bounds)

        dimensions[hull_name] = {
            "draft": -z_min / 1000.0,
            "submerged_length": (y_max - y_min) / 1000.0,
        }

    return dimensions


def main(argv: list[str] | None = None) -> None:
    """Calculate modelled mass, upright flotation and submerged hull geometry."""
    arguments = list(sys.argv[1:] if argv is None else argv)

    # Ignore FreeCAD arguments before its pass-through boundary, if present.
    if "--pass" in arguments:
        arguments = arguments[arguments.index("--pass") + 1:]

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--materials", type=Path, required=True)
    parser.add_argument("--hull-groups", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(arguments)

    design_path = require_input_file(args.design, ".FCStd")
    materials_path = require_input_file(args.materials, ".json")
    hull_groups_path = require_input_file(args.hull_groups, ".json")

    materials = load_json_object(materials_path)
    validate_materials(materials)
    hull_groups = load_json_object(hull_groups_path)
    validate_hull_groups(hull_groups)
    

    # Check availability in this worker's interpreter.
    import FreeCAD

    shipshape_version = version("shipshape")
    if shipshape_version != "0.10.0":
        raise RuntimeError(
            f"Expected shipshape 0.10.0, found {shipshape_version}"
        )

    backend = get_backend()

    print(f"Design: {design_path}")
    print(f"Materials: {materials_path}")
    print(f"Hull groups: {hull_groups_path}")
    print(f"FreeCAD: {'.'.join(FreeCAD.Version()[:3])}")
    print(f"Shipshape: {shipshape_version}")
    print(f"Geometry backend: {type(backend).__name__}")

    mass_result = analyze_mass(str(design_path), materials)
    total_mass_kg = mass_result["total_mass_kg"]
    print(f"Total modelled vessel mass: {total_mass_kg:.2f} kg")

    if not isfinite(total_mass_kg) or total_mass_kg <= 0.0:
        raise ValueError("Total vessel mass must be finite and positive")

    hull_data = load_hull(str(design_path), hull_groups=hull_groups)
    validate_hull_selection(hull_data, hull_groups)
    
    print("Hull-data fields:", list(hull_data))

    target_weight_N = total_mass_kg * 9.81
    flotation_tolerance = 0.01  # 1% relative force-balance tolerance

    flotation_result = find_equilibrium_z_at_heel(
        hull=hull_data,
        target_weight_N=target_weight_N,
        pitch_deg=0.0,
        roll_deg=0.0,
        tolerance=flotation_tolerance,
    )

    if not flotation_result["converged"]:
        raise RuntimeError(
            f"Upright flotation failed: {flotation_result.get('error')}"
        )

    z_offset_mm = flotation_result["z_mm"]
    waterline_z_m = -z_offset_mm / 1000.0

    buoyancy_N = flotation_result["cob_result"]["buoyancy_force_N"]
    relative_force_error = abs(buoyancy_N - target_weight_N) / target_weight_N

    print(f"Vertical boat displacement: {z_offset_mm:.2f} mm")
    print(f"Waterline in original boat coordinates: {waterline_z_m:.4f} m")
    print(f"Relative force-balance error: {relative_force_error:.3%}")

    submerged_components = prepare_submerged_components(
        hull_data=hull_data,
        hull_groups=hull_groups,
        z_offset_mm=z_offset_mm,
    )

    submerged_envelopes = build_submerged_hull_envelopes(submerged_components)

    hull_wetted_areas = calculate_hull_wetted_areas(submerged_envelopes)
    print("Hull wetted areas (m^2):", hull_wetted_areas)

    hull_dimensions = calculate_submerged_hull_dimensions(submerged_components)
    print("Hull dimensions (m):", hull_dimensions)

    print("Draft, submerged length and wetted area calculated.")

    output_data = {
        "schema_version": 1,
        "sources": {
            "design": str(design_path),
            "materials": str(materials_path),
            "hull_groups": str(hull_groups_path),
            "shipshape_version": shipshape_version,
        },
        "units": {
            "draft": "m",
            "submerged_length": "m",
            "wetted_surface_area": "m^2",
        },
        "flotation": {
            "total_mass_kg": total_mass_kg,
            # Shipshape's current buoyancy calculation uses this fixed density.
            "water_density_kg_m3": 1025.0,
            "heel_deg": 0.0,
            "pitch_deg": 0.0,
            "z_offset_mm": z_offset_mm,
            "waterline_z_m": waterline_z_m,
            "relative_force_tolerance": flotation_tolerance,
            "relative_force_error": relative_force_error,
        },
        "hulls": {
            hull_name: {
                **hull_dimensions[hull_name],
                "wetted_surface_area": hull_wetted_areas[hull_name],
            } for hull_name in hull_groups
        },
    }

    # Reject nonfinite numbers before creating the output file.
    output_text = json.dumps(output_data, indent=2, allow_nan=False)

    # Create a new file without overwriting an existing result.
    with args.output.open("x", encoding="utf-8") as file:
        file.write(output_text + "\n")

    print(f"Hull geometry written to: {args.output.resolve()}")

if __name__ == "__main__":
    main()
