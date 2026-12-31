# CAD-based shadow sampling — preliminary implementation

This module belongs to `solar-modelling` (audited baseline `623fdb0`).
It estimates geometric blockage of direct sunlight using extracted CAD triangles.
It does not calculate solar irradiance or electrical power loss.

## Current entry point

From a normal Python environment at the root of a solar-branch checkout:

```python
from src.shadow.shadow import calculate_shadow_percentage

percentage = calculate_shadow_percentage(
    "artifact/generated/run/boat.configuration.npz",
    sun_vector=(1.0, 0.0, 1.0),
    approx_sample_spacing=0.1,
)
```

The path is illustrative: substitute an NPZ produced by
[the generator](../generate/README.md). Spacing is in metres. The Sun vector
points from the panels towards the Sun in boat coordinates (+x starboard,
+y forward, +z up); it is normalized internally. Do not pass the incoming-light
direction or the Y-up GLB display vector.

The code uses NumPy and Trimesh. A working ray-intersection backend must be
available in the selected environment; backend availability was not established
by this documentation cleanup. Do not infer a complete dependency setup from
an import or syntax check.

## What the code does

It loads caster vertices/faces, panel corners and names from NPZ; samples the
centres of panel cells with spacing no greater than the requested value;
constructs the caster mesh; and casts a ray from each sample toward the Sun.
Each sample produces one blocked/unblocked result.

The returned float is 100 times the blocked fraction of **all samples**.
There is no per-panel result. It is not an explicit area-weighted array
calculation for unequal panels; sample counts and rounding can affect weighting.
It does not convert shadow coverage to PV-system power.

## Known defects and unsupported cases

- `__init__.py.__all__` advertises `load_geometry`, but that public name is
  absent. Use the named function above; wildcard exports need correction.
- The panel loop repeatedly raycasts all accumulated samples. The final result
  uses all panels, but earlier calculations are unnecessarily repeated.
- Ray origins have no self-intersection offset.
- Below-horizon Sun, nonfinite directions, degenerate panels and empty panel
  sets need explicit handling/validation. The caller must not treat those
  cases as supported physical results.
- The selected caster set covers the rig assemblies, not a verified inventory
  of every possible obstruction.
- Sampling/mesh convergence, inherited panel placement and predictable coverage
  cases remain to be checked.

The code was intentionally left unchanged during handover cleanup. These defects
are recorded for a successor, not silently treated as completed validation.
Sun-direction and prototype context are in [the solar overview](../solar/README.md).
