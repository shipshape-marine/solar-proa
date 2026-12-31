# RP2 voyage simulation — research prototype

This unfinished sailing-only estimator combines provisional sail/hull forces,
finds numerical steady equilibria and estimates progress along a supplied route.
It demonstrates the software pipeline, not validated RP2 performance.

Start with [HANDOVER.md](HANDOVER.md). This work stays on the
`voyage-simulation` feature branch. The separate `solar-modelling` branch
contains solar position, CAD extraction and shading prototypes; those modules
are not integrated here.

## Run the supplied example

Use a normal Python environment with the repository
[requirements.txt](../../requirements.txt). Run commands from the checkout root.
For example, on Windows:

```powershell
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -B -m src.voyage_simulation.example_voyage
```

On Linux/macOS use the corresponding environment's `python` or
`.venv/bin/python`. The example consumes a prepared hull snapshot; it does not
launch FreeCAD. Re-preparing geometry requires FreeCAD Python and CAD artifacts.

The example selects [voyage.test2.json](mock_inputs/voyage.test2.json): two
original legs, three segments each. Its wind/current are synthetic and rotate
with the second leg to preserve approximately the same relative conditions.
A historical successful run took about 843.8 s and predicted roughly 18.8 degrees
of leeway. That leeway is a substantial applicability concern for the hull model.
`voyage.test1.json` remains as an earlier fixture whose historical run stopped
at its first unresolved segment. The example has a fixed path, not a general
command-line argument parser.

## Inputs

`example_voyage.py` builds `BoatInput` from:

- `constant/boat/rp2.json`: nominal sail dimensions, converted from mm to m.
- `mock_inputs/rp2.closehaul.hulls.test.json`: prepared vaka/ama geometry.
- `constants/coefficients.json`: adapted provisional coefficient data.

`load_voyage_inputs(path, boat_input)` reads:

| JSON field | Meaning and units |
| --- | --- |
| `waypoints` | Ordered [latitude, longitude] pairs, degrees |
| `departure_time` | ISO timestamp with UTC offset; normalized to UTC |
| `maximum_segment_length` | Positive maximum length, metres |
| `arrival_radius` | Original-waypoint arrival tolerance, metres |
| `conditions_by_leg` | Exactly one environment record per original leg |

Each environment record supplies `wind_to_east`, `wind_to_north`,
`current_to_east` and `current_to_north` in m/s, air/water densities in kg/m³
and water kinematic viscosity in m²/s. Components describe where air/water moves;
do not negate them as if they were meteorological wind-FROM bearings.

The loader repeats an original leg's conditions across its subdivisions.
Changing departure or earlier travel times does not change those supplied
conditions. Forecast lookup and position/time interpolation are not implemented.

## Calculation and outputs

The numerical solver varies STW and a heading offset relative to CTW. For each
trial it derives CTW from target COG and current, reconstructs heading, and
evaluates one shared velocity state. Leeway is derived. Starboard/forward force
residuals are in newtons; force balance is accepted within numerical tolerances.

`simulate_leg()` returns `LegResult`. `build_voyage_segments()` uses spherical
great-circle interpolation with preserved original endpoints.
`simulate_voyage()` advances UTC time and stops at the first segment without a
calculated duration, retaining complete/partial results.

Results include heading, CTW, leeway, STW, SOG/COG when defined, waypoint VMG,
cross-track ground velocity, conditional duration and UTC arrival. An incomplete
voyage has no total duration/final ETA. Zero ground speed has no defined COG;
zero-STW drift does not fabricate heading, CTW or leeway.

| Leg status | Meaning |
| --- | --- |
| `ARRIVED` | Start already satisfies the destination tolerance |
| `EXPLORATORY_EQUILIBRIUM` | Selected numerical equilibrium makes on-track progress |
| `EXPLORATORY_DRIFT` | Special zero-STW state drifts along the target direction |
| `STATIONARY` | Special drift state has no ground progress |
| `OFF_TRACK_DRIFT` | Special drift state cannot supply the requested track |
| `NO_NUMERICAL_SOLUTION` | No eligible numerical candidate found |

`model_validity` is always `NOT_ASSESSED`. Search failure is not proof that a
real waypoint is unreachable. Heading maintenance by the crew is assumed;
rudder/yaw equilibrium is not checked.

## Assumptions and unfinished work

- Quasi-steady upright motion; no acceleration, heel/pitch or manoeuvre dynamics.
- Conventional-rig coefficient proxies with approximately suitable trim and an
  explicit drag-only adaptation at exactly 180 degrees AWA.
- Linear sideways hull forces and ITTC skin friction for vaka/ama only.
  Full hull resistance, rudders, waves and hull interaction are omitted.
- Small-leeway applicability and low-speed behaviour remain unresolved, including
  the artificial ITTC spike near Reynolds number 100.
- No position/time condition provider, previous-solution warm starts,
  root-continuity warnings, motor, battery/solar-energy accounting or optimiser.
- No automatic routing, tacking/shunting, obstacles or navigation checks.
- M13 formal reporting/provenance closeout is paused; full V1 is incomplete.

## Coordinates

Earth vectors use horizontal East-North coordinates. Boat axes are +x starboard,
+y forward, +z up. Compass angles increase clockwise from true north. Internal
angles are radians; the example converts reported angles to degrees. Positive
boat-relative angles and leeway point toward starboard.

## Verification

Run the saved normal-Python suite from the repository root:

```text
python -B -m unittest src.voyage_simulation.tests.test_vector src.voyage_simulation.tests.test_inputs src.voyage_simulation.tests.test_velocity src.voyage_simulation.tests.test_coefficient_provenance src.voyage_simulation.tests.test_hydrodynamic src.voyage_simulation.tests.test_equilibrium src.voyage_simulation.tests.test_simulation src.voyage_simulation.tests.test_example_equilibrium src.voyage_simulation.tests.test_voyage src.voyage_simulation.tests.test_example_simulation src.voyage_simulation.tests.test_voyage_inputs src.voyage_simulation.tests.test_example_voyage
```

Do not substitute blanket discovery: `test_hull_worker.py` and
`inspect_hull_worker.py` are manual FreeCAD checks with local artifact/path
assumptions. They need a different environment and were not made portable here.

Passing numerical/synthetic tests checks implementation, not real RP2 accuracy.
See the final [progress-log checkpoint](progress_log.md) for checks actually run.

## Engineering record

- [TODO.md](TODO.md): current status and deferred work.
- [docs.md](docs.md): records, flow and force-source audit.
- [plan.md](plan.md): full engineering plan, formulas and historical choices.
- [progress_log.md](progress_log.md): chronological evidence and final checkpoint.
