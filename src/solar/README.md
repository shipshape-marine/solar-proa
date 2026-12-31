# Solar modelling — unfinished research checkpoint

The `solar-modelling` feature branch (audited code baseline `623fdb0`) contains
solar position, an adapted interactive prototype, CAD extraction and preliminary
shadow sampling. It remains separate from `voyage-simulation`. There is no
integrated voyage solar-generation or battery model.

## Start here

| Entry point | Purpose and status |
| --- | --- |
| `position.get_sun_vector()` | Approximate observer-to-Sun ENU unit direction |
| `python -B -m src.solar.model_prototype2` | Interactive Matplotlib demo with simplified geometry and location/time controls |
| `python -B -m src.generate ...` | On-demand CAD/NPZ/GLB pipeline; see generator README |
| `shadow.calculate_shadow_percentage()` | Preliminary aggregate CAD-raycasting estimate; see shadow README |

Run module commands from the root of a checkout containing this branch.
The branch's requirements include NumPy, Matplotlib and Trimesh; CAD workers need
FreeCAD's own environment. The older `loick_model.py` additionally imports
Shapely, which is not explicitly declared in the branch requirements.
Interactive demos need a working display. This cleanup does not install packages
or establish all backend/environment combinations.

## Solar direction

```python
from datetime import datetime, timezone
from src.solar.position import get_sun_vector

direction_enu = get_sun_vector(
    1.29, 103.85, datetime(2026, 8, 14, 4, 0, tzinfo=timezone.utc)
)
```

Latitude/longitude are degrees (east-positive longitude); the timestamp must be
timezone-aware. Output is (east, north, up), pointing towards the Sun.
Incoming sunlight travels in the opposite direction. This is a usage example,
not an independently established accuracy reference.

`model_prototype2.enu_to_boat_frame()` converts ENU using true-north heading to
+x starboard, +y forward, +z up. CAD shadow sampling needs this boat frame.
The GLB Y-up display rotation is separate and must not change numerical NPZ data.
Zenith azimuth is undefined; the position implementation uses a stable north
convention there.

The position code adapts the NOAA approximate solar equations and the US Naval
Observatory azimuth relationship credited in source. Independent accuracy
validation across dates/locations remains outstanding.

## Related modules

- [generate](../generate/README.md): computed-parameter input, two Python
  environments, FCStd/NPZ/GLB contract and coordinate handling.
- [shadow](../shadow/README.md): actual sampling API, result interpretation and
  known defects.

The adapted simplified sail/panel demo builds on prior Solar Proa work by Loick
Le Goff, including the 2025 M.Sc. thesis *Power Management System for a Wind- and
Solar-Powered Boat*, National University of Singapore. The reconstruction in
`loick_model.py` records the supplied-PDF origin; attribution is not proof of
a licence grant. Preserve notices and confirm original permissions before reuse.

## Historical experiments

- `model.py` has a hardcoded local CAD path and indexes an empty sail list.
  It is a broken experiment, not a supported entry point.
- `export_webgl.py` also embeds a local CAD path.
- `__main__.py` contains abandoned/commented code; `python -m src.solar`
  is not a useful application entry point.
- `extract_boat_mesh.py`, `trimesh_export.py`, `view_boat_matplotlib.py`,
  `model_prototype.py` and `trimesh_raycast_demo.py` retain exploratory work.
  Review their paths, environment assumptions and side effects before execution.
- `viewer.html` depends on an unpinned external script, so offline availability
  is not assured.
- `plan.md` is an older design/meeting record, not the current voyage roadmap.

## Remaining work

Verify the Sun direction independently, audit CAD placements/panel boundaries,
complete robust per-panel shading and assess sampling/mesh sensitivity.
Materials and named GLB components are unfinished. Electrical generation needs
irradiance and PV-system modelling; shaded area alone does not specify power
loss. A consistent choice of sail configuration is still needed to connect
aerodynamic assumptions to shadow geometry.

No new solar formulas, geometry algorithms or raycasting behaviour were added
during this cleanup. Source documentation changes do not establish new physical
validation or a fresh successful FreeCAD pipeline run.
