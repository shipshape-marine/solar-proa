# Solar Proa research handover

The original student is stopping at an unfinished research checkpoint. Preserve
the two feature branches separately. This is not a claim of readiness for main
or of validated RP2 performance.

## Locate the work

| Feature branch | Audited implementation baseline | Scope |
| --- | --- | --- |
| `voyage-simulation` | `073c532` | Provisional sailing forces, equilibrium, segmented voyage execution and reporting |
| `solar-modelling` | `623fdb0` | Solar direction, CAD extraction/GLB generation, preliminary shading and viewers |

These are code baselines, not future documentation-commit hashes. The branches
have not been integrated. On this branch start with [README.md](README.md).
On the solar branch use `src/solar/README.md`, `src/generate/README.md` and
`src/shadow/README.md`. Cleanup does not contact the remote repository.

## First useful run

From a normal Python environment at the checkout root, follow the module README
and run `python -B -m src.voyage_simulation.example_voyage`.
The supplied `voyage.test2.json` fixture loads prepared geometry and needs no
FreeCAD run. It exercises production forces and the numerical solver under
synthetic conditions.

The flow is waypoints → great-circle subsegments → constant-condition solves →
complete/partial UTC timeline. Check `is_complete` and segment statuses before
interpreting an arrival time.

## Module map

| Files | Responsibility |
| --- | --- |
| `vector.py`, `velocity.py` | Frames, compass vectors and shared candidate velocities |
| `inputs.py`, `hull_inputs.py` | Input validation and prepared hull loading |
| `coefficients.py`, `constants/coefficients.json` | Provisional lookup and coefficient provenance |
| `aerodynamic.py`, `hydrodynamic.py` | Sail and partial hull forces |
| `equilibrium.py` | Generic bounded numerical solve |
| `simulation.py` | Physical residual, navigation bounds, attempts and selection |
| `voyage.py` | Leg/route records, subdivision and orchestration |
| `voyage_inputs.py` | Route JSON and fixed per-original-leg environments |
| `hull_values_worker.py` | FreeCAD-only upright submerged geometry preparation |
| `example_*.py` | Reproducible entry points and reporting |

The numerical unknowns are STW and CTW-relative heading offset. Heading and
leeway are derived per trial. The current loop advances time but does not query
time-dependent conditions or reuse the preceding solution as a warm start.

## Geometry and coefficient provenance

`mock_inputs/rp2.closehaul.hulls.test.json` retains a specific closehaul
preparation, including source paths and metadata. Absolute paths are historical
provenance, not setup instructions. Preserve its source hash when comparing with
the original FCStd; do not imply a new extraction by rewriting old metadata.

The initial preparation checkpoint superseded a historical 13.5 m vaka extent
with approximately 9.0 m vaka and 9.3 m ama. Exhaustive placement/surface/load-case
audits remain open. Rebuilding geometry needs the appropriate CAD artifacts and
FreeCAD environment.

The coefficient dataset is an adapted conventional-mainsail proxy, not validated
for interacting tanja-inspired rigs. Its source and limitations remain attached.
The cleanup preserves all numerical coefficients; metadata edits change file
fingerprints, while recorded historical hashes stay historical.

## Remaining work

1. **Physical applicability:** small-leeway approximation, incomplete resistance,
   low-speed ITTC behaviour near Reynolds number 100, rig coefficients, geometry
   audit and physical interpretation of alternative roots.
2. **Voyage completion:** position/time condition lookup, coverage/provenance,
   warm starts, continuity diagnostics, refinement sensitivity and scenario timelines.
3. **M13 closeout:** consistent model assumptions, coefficient identities and
   selected geometry/load provenance in returned run results. This audit stays
   paused; navigation reporting already exists.
4. **Motor and energy:** power-to-thrust model, battery ledger, equipment limits,
   auxiliary loads, irradiance/PV generation and shading-to-power loss.
5. **Coupled simulation:** update motion, elapsed time and energy on each
   candidate's own environmental history; check constraints inside segments.
6. **Whole-voyage planning:** minimise predicted duration subject to an operating
   energy floor and destination reserve. State representation, power choices,
   discretisation, safe pruning, reconstruction and runtime remain design work.
   DP was investigated, not chosen or implemented.
7. **Solar work:** independent position/geometry checks, per-panel raycasting,
   offsets, horizon handling, mesh/sample sensitivity, materials and consistent
   sail configurations for forces and shading.
8. **Evidence:** deferred component tests, equipment data, later physical
   measurements, calibration and independent validation.

The future operating battery floor and destination reserve are distinct: energy
may fall below the arrival target en route only while respecting the operating
floor and recovering the reserve by arrival. Control intervals may differ from
internal calculation steps. None of these energy/planning capabilities exists
in the delivered voyage path.

Rudders/yaw, heel/stability, waves/transients, routing, a React viewer, telemetry
and operational replanning remain separately scoped extensions. Full CFD and
detailed battery electrochemistry are not prerequisites for preserving this work.

## Verification and evidence

The historical successful two-leg demo completed six segments in about 843.8 s.
Its roughly 18.8-degree leeway highlights the unresolved hull-model applicability;
it does not verify steering or stability.

Read the final [progress-log checkpoint](progress_log.md) for cleanup checks
actually executed and environment limitations. Documentation cleanup does not
imply a fresh FreeCAD run or physical validation.

The full engineering record remains in [TODO.md](TODO.md), [docs.md](docs.md),
[plan.md](plan.md) and [progress_log.md](progress_log.md). Earlier log entries
describe their own dated checkpoint. Use the current TODO snapshot and final
appended checkpoint for the delivered status.

## Handover boundaries

CA-related documents remain private and outside the handover. Generated models,
screenshots, environments and installed packages are not source inputs.
Existing local Windows/WSL build experiments remain uncommitted and excluded.
The later commit stage must use explicit file manifests. Cleanup does not stage,
commit, merge branches or perform remote repository operations.
