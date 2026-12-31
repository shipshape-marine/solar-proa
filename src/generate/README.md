# CAD generation and numerical geometry — research prototype

This module lives on the separate `solar-modelling` branch (audited code baseline
`623fdb0`). It is not integrated into the voyage branch. Its job is to invoke
the existing parametric CAD model and prepare reusable numerical/display output.

## Two Python environments

`generate.py` runs in normal Python and imports NumPy/Trimesh. It launches
`build.py` using the supplied FreeCAD command-line executable. The worker
imports FreeCAD and the existing design code. Normal Python then packages the
display mesh as GLB. Do not run the FreeCAD worker as an ordinary Python script.

The branch requirements declare `shipshape==0.10.0`, NumPy, Matplotlib and
`trimesh==5.0.0`. FreeCAD must also have the appropriate project dependencies in
its own environment. This handover does not supply a portable FreeCAD installer
or incorporate the excluded local Windows/WSL build experiments.

## Input and entry point

Supply a **computed parameter JSON** from the existing parameter pipeline,
including `boat_name` and `configuration_name`. A raw
`constant/boat/rp2.json` design file or configuration-only JSON is insufficient.
An example computed filename is `artifact/rp2.beaching.parameter.json`.

From the root of an actual solar-branch checkout:

```text
python -B -m src.generate "/path/to/FreeCADCmd" artifact/rp2.beaching.parameter.json artifact/generated
```

On Windows pass the installed FreeCADCmd.exe path. The positional arguments are
the FreeCAD executable, computed parameter path and output parent directory.
The Python API is `generate_model(freecad_executable, config_path, output_dir)`.
The accepted `color` option is currently unused; colour preservation is unfinished.

The launcher passes `--pass` to FreeCAD so the JSON/output arguments are not
opened as documents. It creates a unique UTC-timestamped directory and checks
that the expected FCStd, NPZ and GLB exist. It returns a mapping with
`fcstd`, `geometry` and `glb` paths. Existence checks are not full geometry
or electrical validation.

## Geometry contract

| NPZ array | Meaning |
| --- | --- |
| `display_vertices`, `display_faces` | Merged display triangle mesh |
| `shadow_caster_vertices`, `shadow_caster_faces` | Selected two-rig caster mesh |
| `panel_corners` | Four boundary points per panel |
| `panel_names` | Corresponding panel identifiers |

Numerical geometry stays in metres in boat coordinates: +x starboard, +y forward,
+z up. GLB export alone applies minus 90 degrees about X for Y-up display:
boat X → GLB X, boat Z → GLB Y, boat Y → GLB minus Z. Do not apply that display
rotation to NPZ geometry used in shadow calculations.

The historical extraction applied inherited placements during tessellation,
removed degenerate triangles and excluded air-labelled display objects.
The selected panel extraction asserts eight panels and chooses an upper face.
Its boundary placements, face choice and generic applicability need further
checking; mesh validity alone does not establish CAD correctness.

## Limits and next work

- The display is one merged mesh; materials and named components are unfinished.
- `geometry.material_color()` has unfinished return handling.
- The worker expects the supported launcher invocation; argument/exit handling
  needs review before treating it as a general command-line utility.
- Generation overhead, parameter provenance and repeatable geometry checks need
  attention before repeated use in voyage optimisation.
- Fresh end-to-end FreeCAD generation was not performed during this cleanup.

Use the exported NPZ with [the shadow prototype](../shadow/README.md).
The [solar overview](../solar/README.md) distinguishes supported building blocks
from historical experiments.
