# RP2 voyage simulation — task tracker

Engineering reference: [plan.md](plan.md). This checklist tracks implementation; the plan contains the equations, sources, assumptions, and reasons for the modelling choices.

Status baseline: **2026-10-10**. Historical checklist checkpoint: **2026-10-20**. The handover snapshot below supersedes older current-status statements. Track implementation and verification separately: a checked implementation task means the code is present, not that its pending tests have passed. Mark a milestone complete only after its required checkpoints pass. Record the evidence in the process log. Existing scaffolding and untested changes are not equivalent to verified functionality. Dated evidence paragraphs are historical; the current snapshot and later updates supersede their older pending-status statements.

## V1 scope

Build a provisional, quasi-steady estimator for a supplied voyage with ordered waypoints and a departure timestamp. Subdivide each direct leg, obtain position/time-dependent wind and current at each sub-segment's predicted start, solve its steady equilibrium, and accumulate an arrival timeline. The constant-condition segment solver remains the reusable engine: solve for speed through water and heading; derive CTW and leeway. Use provisional sail coefficients, linear sideways hull forces, and ITTC skin friction for the vaka and ama only.

**V1 definition of done:** milestones M0–M17 are required. M13 is the single-leg engine checkpoint, not the finished voyage simulation. V1 must handle changing conditions, previous-solution warm starts and continuity warnings, incomplete-route results, scenario-specific arrival times, and reproducible full-voyage output. Supplied/offline environmental data is sufficient; a live forecast API is not required.

Do not introduce rudders, yaw equilibrium, heel/pitch solving, form factors, wave/residuary resistance, hull interaction, motor assistance, solar/battery modelling, or indirect routing into this version. Results are conditional model estimates, not validated RP2 performance or navigation guarantees.

## Cleanup verification

The handover cleanup reran all **191 saved normal-Python test methods** across
the twelve modules listed in README; all passed. The supplied real-model,
synthetic-environment voyage example completed **6/6 segments in 843.8 s**.
The initial sandboxed run hit temporary-directory permission errors; the
permitted rerun passed without source-code fixes. This verifies software
behaviour within the provisional model, not physical accuracy. FreeCAD and
the local Windows/WSL build experiments were not rerun. See the final appended
progress-log checkpoint for the detailed evidence and cleanup boundaries.

## Completed foundation

- [x] Establish boat starboard/forward/up and Earth East-North coordinate conventions.
- [x] Implement vector records, compass conversions, frame rotations, and angle wrapping in `vector.py`.
- [x] Verify the nine existing vector tests at the recorded baseline.
- [x] Save the consolidated engineering and implementation plan in `plan.md`.
- [x] Record velocity-field usage, dataclass lifetimes, and the initial waypoint/two-sub-waypoint solver flow in `docs.md`.

**Handover snapshot (implementation baseline `073c532`):** inputs, shared velocities, coefficients, sail/hull forces, bounded equilibrium solving, single-leg assessment, route subdivision, JSON loading and sequential voyage execution are implemented. The numerical state is `(STW, heading_offset)`; the force evaluator receives absolute heading. Each segment retains a `LegResult`, and complete/partial journeys return `VoyageResult`. The supplied JSON repeats one fixed environment per original leg across its subdivisions; predicted arrival time does not change those conditions. M12 applicability remains open, M13 formal closeout is paused, M14 route subdivision is implemented, M15 is unimplemented, and M16/M17 are partial. `model_validity` remains `NOT_ASSESSED`. `BoatInput` contains sails and two hull records, without a load-case identifier. This is an unfinished research handover, not completion of the original V1.

Historical checkpoint (20 October 2026): **111 saved tests passed** using the project `.venv`, across `test_velocity` (22), `test_hydrodynamic` (9), `test_equilibrium` (19), `test_simulation` (55), `test_example_equilibrium` (1), and `test_voyage` (5). New result-record tests cover missing timestamps/duration, UTC arrival calculation, zero duration, invalid duration and naive start timestamps. The integration method passes at three numerical caps (5, 8 and 10 m/s) and six starting guesses around the two observed numerical branches. These are subcases, not additional test methods. This is a focused normal-Python run, not full-repository discovery, a FreeCAD rerun, or physical validation. Earlier checkpoints remain historical evidence. Previously deferred tests stay deferred except for explicitly added coverage. Low-speed ITTC applicability and the artificial spike near `Re = 100` remain unresolved; no cutoff or replacement law has been adopted.

**M9's initial-snapshot checkpoint has passed.** `hull_values_worker.py` prepares upright geometry and exports JSON; `hull_inputs.py` loads named `HullInput` records in normal Python without importing the worker. The user supplied passing real-FreeCAD helper checks and fresh RP2 pipeline output, then confirmed the copied-envelope inspection looked correct. Fresh vaka/ama extents are approximately 9.0 m and 9.3 m; the historical 13.5 m vaka result is superseded. Exhaustive audits, automated full-input provenance, permanent additional tests and the optional preparation launcher remain deferred. This accepts the selected snapshot for the provisional model, not physical performance accuracy. The later leg engine and fixed-condition sequential voyage are also implemented; forecast-aware voyage completion remains open.

**Historical delivery planning:** the original target was a working demonstration by the end of **19 October 2026**, with four hours per weekday and up to six hours per weekend day. That date has passed; no replacement deadline is assumed. The initial 15–19 October allowance was approximately 20–24 hours. A single-leg demonstration remains a useful checkpoint, not full V1 completion or authorization to resume deferred work.

## M0: repair the velocity import — import checkpoint passed

- [x] Change the import in `velocity.py` to the package convention used by the tests:

  ```python
  from src.voyage_simulation.vector import ENUVector, compass_to_enu
  ```

- [x] Confirm that importing the function succeeds from the repository root:

  ```powershell
  python -B -c "from src.voyage_simulation.velocity import calculate_target_velocities"
  ```

- [x] Record the import-repair checkpoint and subsequent target-velocity completion in the process log; covered by the consolidated history and checkpoint sections.

Evidence (2026-10-11): the updated import was inspected; the user reported that the import checkpoint exited without an error. Subsequent velocity tests import the package successfully and verify the completed calculation. The process-log follow-up was subsequently completed in the consolidated history.

**Handover boundary:** the original student is stopping at this research checkpoint. Start with [README.md](README.md) and [HANDOVER.md](HANDOVER.md). M13's remaining reproducibility/provenance audit is paused; do not rebuild completed navigation reporting. Keep physical applicability, additional coefficient scenarios, broader root coverage and deferred component tests open. No arbitrary Reynolds/leeway cutoff, new force law, motor model or optimiser was added. The later motor/solar/battery planning discussion is a future-work direction, not implemented functionality.


Decision update (2026-10-11): the helper calculates candidate velocities; the voyage solver owns positive-progress admissibility and final-result checks. The CTW branch, equations, and existing three-value return are unchanged. This supersedes the earlier instruction to reject negative progress in the helper.

Voyage-scope decision (2026-10-11): multi-leg assessment and time-dependent environmental lookup are required within V1, not later extensions. Reuse the preceding segment's solved STW and heading as a valid numerical starting guess and continuity reference, not as an integrated physical velocity state. Recalculate all velocities and forces for the new segment. Sailors are assumed to maintain course; acceleration, settling time, and manoeuvre dynamics remain omitted.

## M1: target-velocity calculation — code and tests complete; documentation follow-up pending

- [x] Finish the positive-speed CTW calculation using cross-track current and the principal `asin()` branch.
- [x] Construct the water-relative Earth vector, add current, and return both velocity vectors and CTW.
- [x] Validate finite inputs and nonnegative speed; reject insufficient cross-current cancellation. Clamp the `asin()` argument only after the domain/tolerance check.
- [x] Handle zero speed without division: CTW is `None`; reject incompatible cross-current, but return the unchanged current even when along-track progress is zero or negative.
- [x] Document that the helper returns zero- and negative-progress candidates without raising a progress-related error.
- [x] Test returned velocities under opposing current, including zero STW, zero ground speed, and negative ground progress. Positive-progress acceptance belongs to later solver tests.
- [x] Add `test_velocity.py` covering no current, following/adverse current, cross-current, equality at the speed bound, zero speed, and invalid inputs.
- [ ] Clarify in the docstring that actual COG matches the target direction only with positive ground progress and that the helper does not correct geographic cross-track position error.
- [x] Record the target-direction/progress distinction and test evidence in the process log.

Calculation checkpoint passed (2026-10-11): the oblique-case test reproduces target COG 30°, current `(0.6, 0.2)` m/s, STW 1 m/s, CTW approximately 5.189701°, and SOG approximately 1.380907 m/s, with independently checked zero cross-track ground velocity. All ten velocity tests passed in the latest automated run before the sail-validation change.

Regression update (2026-10-12): the ten target-velocity tests continue to pass within the current 41-test suite. The docstring and separate process-log follow-up remain open.

## M2: validate existing inputs — in progress

- [x] Test basic navigation distance, target bearing, inclusive arrival tolerance, and identical positions.
- [x] Validate coordinate ranges, finite values, and nonnegative arrival tolerances. Coordinates are supplied in degrees and tolerance in metres; numeric range checks cannot detect all unit mistakes.
- [x] Integrate arrival-first handling before requesting an undefined travel direction in the later leg workflow (M13).
- [x] Validate environmental vectors, positive densities, and required positive water kinematic viscosity; remove the `None` default. The future friction calculation will consume these validated inputs.
- [x] Test wind/current helpers, including meteorological FROM conversion. Do not negate existing east/north velocity components.
- [x] Implement finite positive nominal sail dimensions and a finite reefing percentage in `[0, 100]` in `SailInput.__post_init__()`. **Implemented; permanent validation tests deferred.** Full reefing remains valid and produces zero active area through the existing area calculation.
- [ ] Add and run the four proposed sail-validation and reefed-height/nominal-area tests, including 0%, 25%, and 100% reefing. **Deferred at the user's request on 2026-10-11; not added or run.**
- [x] Implement `validate_coefficient_table()` and call it for both tables from `SailInput.__post_init__()`. **Merged on 2026-10-12; focused in-memory checks passed.** Implemented checks:
  - Require at least two `(absolute apparent-wind angle, coefficient)` rows, each containing two finite numbers.
  - Use radians internally, with angles in `[0, pi]`; convert source angles from degrees before constructing `SailInput`.
  - Require strictly increasing angles; reject duplicate or unsorted knots without silently sorting them.
  - Permit signed lift coefficients; require nonnegative drag coefficients.
  - Permit partial angular coverage; unsupported-angle rejection and interpolation belong to M5, not this validator.
  - Keep structural checks distinct from coefficient provenance, reference-area compatibility, and aerodynamic suitability (M4). Construction-time validation does not prevent subsequent mutation of the existing table lists; `interpolate_table()` revalidates them on lookup.
- [x] Save and run permanent coefficient-table validation tests for valid tables, insufficient/malformed rows, nonfinite values, angle bounds/order, signed lift, and negative drag. **Covered by the eight saved `TestCoefficientLookup` methods in `tests/test_inputs.py`; the 49-test suite passes.** Dedicated sail-dimension/reefing and hull/load-case tests remain deferred.
- [x] Validate finite nonnegative per-hull geometry and all-positive immersed/all-zero dry values in `HullInput`; validate hull record types and reject two dry hulls in `BoatInput`. These are input-contract checks, not flotation or provenance verification.
- [x] Refactor per-hull geometry into a frozen `HullInput(draft, submerged_length, wetted_surface_area)` on 2026-10-14. `BoatInput` holds `vaka` and `ama` records instead of six flat fields. Water properties remain environmental inputs. Current-code correction confirmed on 2026-10-17: `BoatInput` has no `load_case` field or identifier validation; those obsolete test requirements are removed.
- [x] Align the geometry field names in `plan.md` with `vaka.draft`, `ama.draft`, and the other nested `HullInput` fields; no physical model change is needed.
- [ ] **Keep in view — permanent hull/input validation tests:** cover valid immersed records, a dry ama, partial-zero geometry, negative/nonfinite values, record types, and two dry hulls. Earlier temporary input checks are recorded in the process log; permanent regression files remain deferred. Do not add tests for the removed load-case identifier.

Evidence (2026-10-11): the latest automated run before the sail/hull-validation changes passed **32 tests**: nine vector, ten velocity, seven navigation, and six environmental tests. Navigation and environmental validation are covered by that run. Sail and hull validation have passed import checks only; their automated tests have not been added or run.

Evidence (2026-10-12, coefficient validation): constructor checks accepted two valid synthetic sail inputs, including negative lift and partial angular coverage, and rejected **35 invalid table inputs** across lift and drag. A direct validator check also accepted JSON-style list rows. These checks ran in memory and have not been saved as regression tests. Permanent sail-dimension/reefing and hull/load-case tests remain deferred; future sail fixtures must supply valid coefficient tables.

Regression update (2026-10-12, saved coefficient tests): the eight `TestCoefficientLookup` methods are now saved and pass with the other 41 tests. They cover interpolation, signed AWA lookup, malformed/unsupported tables, negative drag, and validation after table mutation. The earlier 35-case in-memory validation batch remains separate evidence.

Checkpoint: focused navigation, environmental, reefing, and invalid-input tests pass. Retain the existing dataclasses rather than introducing a new framework.

## M3: build the shared velocity state — code and regression checkpoint complete

- [x] Add `BoatVelocityState` in `velocity.py` with all ten agreed fields, `frozen=True`, and `kw_only=True`. Retain through-water/over-ground terminology and define apparent current as water velocity relative to the hull.
- [x] Implement `calculate_velocity_state()` to calculate and return the shared record for one candidate speed and heading; leave positive-ground-progress acceptance to the solver.
- [x] Rotate velocity through water and velocity over ground into boat coordinates using trial heading.
- [x] Derive leeway as wrapped `CTW - heading`; do not add it as a user input or solver unknown. Return `None` when CTW is undefined at zero STW.
- [x] Calculate apparent-wind velocity as environmental wind velocity minus velocity over ground, then rotate it into boat coordinates.
- [x] Calculate `apparent_current_velocity_boat_frame` as the negative of velocity through water in boat coordinates. Document the equivalent identity `current - velocity over ground`.
- [x] Implement the documented signed AWA convention and zero-wind behaviour; distinguish wind origin direction from air-velocity direction. Reverse apparent-wind components before calculating the FROM angle; return `None` at zero apparent-wind speed.
- [x] Add permanent shared-state tests to `TestVelocityState` in `tests/test_velocity.py`: cardinal headings, nonzero current, leeway sign/wrapping, signed wind FROM angles, zero apparent wind, zero STW, zero/negative ground progress, nonfinite heading/wind, and insufficient speed for cross-current cancellation. All nine test methods pass.

Evidence (2026-10-12, dataclass checkpoint): `BoatVelocityState` imports successfully. An import/structure check confirmed ten keyword-only fields and frozen construction. `docs.md` records field uses and the proposed solver/voyage lifecycle.

Evidence (2026-10-12, initial shared calculation): the earlier verification record reported **15 hand-derived cases covering all ten fields**, **360 deterministic navigation/frame/relative-flow cases**, and **24 invalid-input/domain rejections**. The broader grid used an independent target-basis velocity decomposition. At that checkpoint the saved suite contained 32 tests and the shared-state checks were temporary.

Evidence (2026-10-12, permanent regression checkpoint): the reviewed class was merged into `tests/test_velocity.py`, combining north/east/south/west cases and retaining nine focused test methods. The saved suite now passes **41 tests**. The cross-current comments distinguish CTW from leeway; `test_rejects_insufficient_speed` explains the required cross-current cancellation directly. These tests verify the velocity mathematics; physical RP2 performance remains unvalidated.

The existing plan's velocity equations agree with this implementation; no critical modelling change required an edit to `plan.md`.

Checkpoint passed: the shared velocity calculation agrees with independent cases, including all ten fields in the cardinal and cross-current examples. Force models must consume this shared state without duplicating navigation calculations. The process-log follow-up is now recorded in the consolidated history.

## M4: define the provisional coefficient dataset

- [x] Review ORC mainsail coefficients as the preliminary source and confirm that lift coefficients may be negative. The reviewed 2026 document identifies the table angle as AWA and includes negative lift at 180°; the low pair is now transcribed into the JSON file. Source: [ORC VPP Documentation 2026, Table 5.2](https://orc.org/uploads/files/Rules-Regulations/2026/ORC-VPP-Documentation-2026.pdf#page=43).
- [x] Select and record ORC VPP Documentation 2026, section 5.2.1, Table 5.2, printed page 43, using the paired `CLlow/CDlow` columns. The source reference area is ORC rated mainsail area; RP2's reefed-height-times-width area remains an approximation.
- [x] Agree the dataset contract: source AWA in degrees over 0–180°, converted to radians internally; signed lift and nonnegative drag; retain provenance and limitations in JSON.
- [x] Keep `CLlow/CDlow` paired for the initial dataset. Low/high describe conventional mainsail shape control; RP2 conservativeness is unverified. Any future high scenario must use `CLhigh/CDhigh` together.
- [x] Populate `constants/coefficients.json` with all ten reviewed low-pair rows, explicit `angle_unit`, source metadata, and limitations. Use separate `lift` and `drag` lists of `[angle, coefficient]` rows. The loader reads the populated file successfully; the former `constants_temp` location is superseded.
- [x] Implement the generic `load_coefficient_tables(path)` function in `coefficients.py`: read row-based JSON, accept degrees/radians, construct tuple rows in radians, validate both tables, preserve signed lift, and reject negative drag. Handle empty input and missing/empty rows with the reviewed messages; retain distinct errors for invalid structures.
- [ ] **Keep in view — loader tests:** save and run the reviewed loader test batch, updated for row-based JSON and the empty-input messages. Cover degree/radian loading, signed lift, malformed file/table/row structures, empty content/root/tables, invalid units/numbers, and table validation. **Deferred at the user's request on 2026-10-12; no permanent loader tests added.**
- [x] Preserve signed lift coefficients in validation and interpolation; permit the final table angle and return exact table entries unchanged.
- [x] Agree that conventional coefficients are provisional tanja-rig proxies and tabulated drag is a provisional effective-drag proxy. The dataset must record that additional ORC drag contributions are omitted.
- [x] Document approximately optimal trim and independent-sail summation in the aerodynamic function docstrings; do not use `rig_rotation` or diagnostic angle of attack to index an AWA table.

Decision update (2026-10-12): lookup uses absolute AWA, and negative lift values remain signed. The exact-180° force-direction convention belongs to M6 and can be decided when force vectors are implemented. It does not block table validation or scalar interpolation. Mast rotation is a proposed direction convention whose mapping remains to be defined; `sail_angle` does not become a coefficient-table lookup input.

Loader update (2026-10-12): the row-based loader is merged and its import check passed. The existing **49 saved tests** pass; those tests do not exercise the loader. Loader-specific tests remain **kept in view**. Source metadata stays in the JSON; the loader returns the lift/drag table pair for `SailInput`.

Dataset update (2026-10-12): the populated file now lives at `constants/coefficients.json`. A focused check loaded the actual file, compared all ten lift and drag entries with the reviewed source values after degree-to-radian conversion, and verified both `SailInput` methods at every source angle. Signed lift at 180° is preserved. This successful-file check is separate from the deferred loader validation-test batch.

Current endpoint decision (2026-10-13): the dataset is `orc_2026_mainsail_low_adapted`, with `CL(180°) = 0` instead of the published `-0.11207`; drag remains `1.34483`. The declared assumption is idealized drag-driven dead-downwind trim with zero net horizontal lift. This affects interpolation throughout 150°–180° and is not guaranteed conservative. Signed interior lift is still supported by the code. The earlier source-knot check above is historical, not a claim that the current endpoint matches ORC. The JSON's older "match the value at 0 degrees" rationale still needs correction; no fore-aft coefficient-table symmetrization has been adopted.

Checkpoint: dataset contract and transcription are independently checked against the source. No invented RP2 boat-speed polar is used as primary data.

## M5: implement coefficient interpolation — scalar lookup and source-dataset checkpoints passed

- [x] Implement `interpolate_table()` in `inputs.py` using linear interpolation between adjacent rows. Revalidate table structure on each call, including optional nonnegative-coefficient checking.
- [x] Return exact entries unchanged at table angles, including the final angle. Preserve negative coefficient values.
- [x] Reject nonfinite queries and angles outside the supplied table's coverage; allow partial tables without extrapolation.
- [x] Enable the reviewed `SailInput.lift_coefficient()` and `drag_coefficient()` methods. Pass absolute AWA to lookup while retaining wind-side information in the shared velocity state; require nonnegative drag.
- [x] Merge the eight-method `TestCoefficientLookup` class and its imports into `tests/test_inputs.py`.
- [x] Run permanent tests for exact entries, intermediate values, negative lift, partial-coverage rejection, nonfinite queries, signed AWA lookup, malformed tables, negative drag, and table edits after construction. All eight methods pass within the 49-test suite.
- [x] Verify the paired initial source dataset after the full ORC tables and provenance are loaded. All ten low-pair rows and both `SailInput` lookups match the reviewed source values.

Evidence (2026-10-12): focused checks against the saved helper passed in memory for exact entries, intermediate values, negative coefficients, partial-table endpoints/interior values, invalid queries/tables, and nonnegative-drag enforcement. Both lookup methods and all eight permanent coefficient tests are merged. The saved suite passes **49 tests**. The populated initial ORC dataset also passes the all-row and source-knot lookup checks recorded under M4.

Checkpoint: hand-calculated interpolation cases pass; every returned coefficient can be traced to its dataset.

## M6: implement sail forces — code implemented; permanent tests deferred and kept in view

- [x] Obtain each sail's active reference area through `SailInput.sail_area()` using the agreed reefing convention; do not sum both sides of a CAD sail solid.
- [x] Implement `calculate_sail_lift_and_drag()` in `aerodynamic.py` using apparent-wind speed and the selected coefficient pair. Inline `0.5 * rho * W**2 * A * C` in both calculations. Return signed lift and nonnegative drag in newtons; the lift magnitude is `abs(lift)`.
- [x] Retain finite/positive air-density and finite/nonnegative wind-speed checks. Use the reviewed wind-speed error message, `wind speed must be nonnegative`. Keep the nonzero-wind/missing-AWA guard.
- [x] Return zero scalar lift and drag when apparent-wind speed or active sail area is zero, before coefficient lookup.
- [x] Build drag parallel to apparent air velocity and lift perpendicular to it in `calculate_sail_forces()`, using signed FROM AWA and preserving signed lift.
- [x] Adopt the endpoint policy: reject nonzero lift at exactly 0° or ±180° because no sail-side convention is defined there. Zero endpoint lift permits drag-only forces; mast rotation does not control the lookup or select an endpoint side.
- [x] Return zero force at zero apparent wind or zero active area before direction/angle lookup is needed.
- [x] Implement `calculate_total_sail_forces()` and return the total boat-frame vector plus per-sail vectors in the supplied sail order, omitting sail interaction.
- [ ] **Keep in view — aerodynamic regression tests:** save and run the proposed 12-method `TestAerodynamicForces` batch covering scalar magnitudes/scaling, signed lift, wind-side directions, lift/drag orientation, calm air, full reefing, invalid inputs, endpoint rejection, and ordered per-sail summation. This incorporates the earlier scalar-force checks. **Deferred at the user's request on 2026-10-13; `test_aerodynamic.py` has not been saved.**
- [x] Correct the coefficient JSON's endpoint/reflection explanation without changing numerical values.
- [ ] Complete any remaining source/projection documentation audit, preserving the distinction between boat-axis projection and ORC track-axis terminology.

Evidence (2026-10-12, scalar forces): the merged function passed nine temporary checks covering known synthetic forces, density/area/wind-speed scaling, signed negative lift, matching scalar values on both wind sides, zero wind, full reefing, invalid air density, invalid wind speed, and missing AWA at nonzero wind speed. All **49 saved tests** also passed. At that scalar-only checkpoint, force-vector direction and twin-sail summation had not yet been implemented; the newer status follows below.

Evidence (2026-10-13): all three aerodynamic functions are present. The proposed twelve-method batch passed against them in memory, and the existing saved suite passed 49 tests. The user then deferred saving the aerodynamic batch. M6 implementation is present, but the permanent regression checkpoint remains open; no 61-test saved-suite result is claimed.

Checkpoint: artificial force cases agree with independent calculations. Report the lack of twin-rig interaction modelling and trim validation.

## M7: implement linear sideways hull forces — individual and combined functions saved; tests deferred

- [x] Save `calculate_hull_lateral_force()` in `hydrodynamic.py` for one hull, using boat water-relative forward `u`, starboard `v`, draft, and water density.
- [x] Use nonnegative `b_i = 0.5 * rho_w * pi * u * T_i**2`, then return `Y_i = -b_i * v`; record the source derivative and nominal-versus-trial-speed distinction in the docstring.
- [x] Validate finite inputs, nonnegative draft/forward speed, and positive density; handle zero sway, zero draft, and zero forward speed without claiming those checks establish physical validity.
- [x] Document the derivative-to-force expansion, sign issue, positive-damping convention, source limitations, and RP2 assumptions in [docs.md, Section 5](docs.md#5-provisional-linear-sideways-hull-force).
- [x] Implement `calculate_total_hull_lateral_force()` to sum vaka and ama contributions using the existing single-hull function. Omit rudders and additional lateral-force multipliers.
- [x] Return `(total_force, (vaka_force, ama_force))`, all starboard-positive in N; document the fixed per-hull order and keep this distinct from the complete hull-force vector.
- [ ] **Keep in view — dedicated hull lateral-force regression batch:** the original known-force, draft-squared, invalid-input and other standalone tests remain deferred. M10 integration tests now cover selected sign, power and per-hull-order cases; the new `test_hydrodynamic.py` covers shared Reynolds arithmetic and diagnostics, not this complete deferred batch.
- [ ] Choose and enforce a provisional small-leeway/low-speed validity policy before accepting physical solver results. No numerical cutoff has been selected; source-derived limits and RP2 engineering assumptions must remain distinct.
- [x] Complete the first source-to-implementation/applicability audit and record its decisions in [docs.md, Section 6](docs.md#6-hull-lateral-force-model-source-audit-and-applicability): keep the expression as an exploratory local damping estimate, retain its opposing-force sign, and do not automatically replace forward speed with STW.
- [ ] Keep the underlying original derivation and RP2 applicability review open. MATEC reference 16 was not independently verified; no validated operating window or justified replacement model was established.

Evidence (2026-10-13, single-hull implementation): the saved function imports successfully. Manual checks passed for `u=1 m/s`, `v=0.1 m/s`, `rho_w=1025 kg/m³`, and drafts 0.3 m/0.2 m: vaka `-14.490596 N`, ama `-6.440265 N`, combined `-20.930861 N`. Sway reversal, zero sway/draft/forward speed, nonpositive lateral power, and the checked invalid-input cases also passed. The existing saved suite passed **49 tests**, but does not cover this new function. No permanent tests or aggregation wrapper were saved. M7 is not yet complete.

Implementation update (2026-10-13, aggregation): the user approved saving `calculate_total_hull_lateral_force()`. It now calls the existing single-hull function twice and returns the sum plus ordered `(vaka_force, ama_force)` contributions. The previous evidence paragraph records the earlier single-hull checkpoint. Permanent tests remain deferred; aggregation correctness has not been established by a saved regression test. Physical-validity limits and the original-source audit remain unresolved, so M7 is not marked fully complete. The next coding task is M8.

Checkpoint: the artificial geometry case in the plan gives combined force approximately -20.930861 N. Do not label the fixture as RP2 data.

## M8: implement hull skin friction — force functions saved; verification pending

- [x] Save `calculate_hull_skin_friction()` using forward water-relative speed, immersed reference length, wetted surface, density, and kinematic viscosity. Return positive skin-friction magnitude in N, using the reviewed `forward_speed**2` expression.
- [x] Handle zero forward speed before logarithms and skip dry hull contributions; require length and wetted area to be both positive or both zero.
- [x] Record the provisional low-speed decision (2026-10-13): retain ITTC for positive forward speeds, return zero at exactly zero forward speed, and defer evaluating low-speed influence/refinement until testing. This is a development approximation, not a validated low-Reynolds model.
- [x] Implement finite-input checks, rejection of invalid calculated Reynolds number/nonfinite resistance, and a zero-denominator guard for the `Re = 100` singularity. Do not silently clamp Reynolds number, create a resistance spike workaround, or substitute zero force for an invalid positive-speed calculation. Runtime regression verification is deferred.
- [x] Save `calculate_total_hull_friction()` with vaka/ama `HullInput` records, using the existing single-hull skin-friction function. Return `(total_resistance, (vaka_resistance, ama_resistance))` as nonnegative magnitudes in N. The shortened name does not add other resistance components. **Implemented; automated verification deferred.**
- [x] Save `calculate_total_hull_forces()` to combine lateral force and negative forward skin friction as `BoatVector` values. Return `(combined_force, (vaka_force, ama_force))`, retaining the fixed hull order. Use the reviewed combined-force wording and omit unnecessary outer parentheses around function calls. **Implemented; automated verification deferred.**
- [x] Save and pass the shared-Reynolds/friction integration checkpoint: `u=1 m/s`, `L=10 m`, `S=20 m²`, `nu=1e-6 m²/s`, `rho=1025 kg/m³` gives `Re=1e7` and `Rf=30.75 N`. The internal helper is tested for zero speed/length and arithmetic overflow/underflow; it permits computing `Re=100` without claiming ITTC validity.
- [ ] **Keep in view — remaining dedicated skin-friction regression batch:** standalone zero-speed/dry/inconsistent geometry, invalid inputs, exact-singularity rejection and additional aggregation cases remain deferred. The saved M10 integration and shared-helper checks do not complete that batch. Existing guards are retained.
- [ ] **Keep in view — low-speed/Reynolds sensitivity:** when testing resumes, sweep forward speeds for independently checkable geometry and later the selected RP2 geometry. Inspect Reynolds number, friction coefficient, resistance, and numerical behaviour approaching zero; verify controlled handling of the singularity separately. Once the solver exists, assess effects on convergence, solved speed, and conditional ETA.
- [ ] **Keep in view — refinement decision:** define and record what constitutes a material change for those outputs. If low-speed handling has little numerical influence over the intended operating cases, explicitly defer refinement while retaining the physical limitation. If it materially changes results or destabilizes the solver, review an appropriately sourced low-speed model/domain policy before using those results. Numerical insensitivity does not demonstrate physical accuracy.
- [x] Document in the function docstring that this is provisional skin friction, not total resistance; form, wave, and appendage resistance are omitted. No form factor or wave model has been added.

Decision (2026-10-13): the user chose to retain the ITTC formula for now and revisit low-speed influence during testing. No new numerical Reynolds cutoff or alternative friction law has been adopted. The review/refinement tasks above are deferred and kept in view; no testing was resumed to make this decision. Mathematical safety is distinct from physical-model refinement and must not be deferred.

Implementation update (2026-10-14): the user approved merging the reviewed single-hull friction function into `hydrodynamic.py`. The existing lateral-force functions were preserved, `log10` was added to the math import, and the new function imports successfully. No numerical force evaluations, regression batches, or new test files were run/added for this merge. Low-speed sensitivity/refinement remains kept in view; M8 is not yet fully complete.

Aggregation update (2026-10-14): the user requested `HullInput` parameters and the name `calculate_total_hull_friction` for the previously proposed combined function. The revised function is now saved; no old-name implementation or call sites existed to migrate. It uses each hull's own submerged length and wetted area with shared velocity and water properties. This supersedes the earlier foundation summary's statement that combined friction is pending. Force-vector assembly and permanent regression verification remain pending; M8 is not fully complete.

Hull-force assembly update (2026-10-14): the user approved saving `calculate_total_hull_forces()` with the revised docstring and simplified call parentheses. The function reuses the existing combined lateral and friction calculations and returns the combined hull-force vector plus ordered individual hull-force vectors. Friction is negated only when forming the forward components. An import check passed; no numerical force evaluations, regression batches, or new test files were run/added. This supersedes the earlier statements that force-vector assembly is pending. M8's implementation is saved, but deferred verification and validity reviews prevent marking the milestone fully complete.

Checkpoint: independent numeric and zero-speed cases pass, with no invalid logarithm evaluations.

Verification update (2026-10-17, historical evidence only): the process log records a later temporary batch including 27 hydrodynamic/low-speed methods, beyond the import-only checkpoint above. It also records the artificial near-singularity spike, so passing those checks does not resolve low-speed validity. No permanent hull-force test file or new numerical cutoff has been added.

## M9: prepare upright RP2 hull geometry — initial-snapshot checkpoint passed

- [x] Select the existing closehaul FCStd for initial preparation and calculate the full represented vessel mass internally. A separate mass JSON is optional. The user confirmed the mass/component breakdown was verified; do not reopen it as an unverified task.
- [x] Implement a standalone FreeCAD worker with design, materials, hull-group and output arguments; use ordinary Shipshape 0.10.0 imports and leave the source FCStd unchanged.
- [x] Read hull names/patterns from configuration and iterate generically; do not hardcode `vaka`/`ama` in worker helpers.
- [x] Calculate constrained upright vertical flotation using `target_weight_N = total_mass_kg * 9.81`, zero roll/pitch, the dependency's fixed 1025 kg/m³ water density, and 1% relative force tolerance. Record the achieved error and distinguish boat translation from draft.
- [x] Prepare positioned shape copies and submerged components; fail explicitly when a crossing component clips to no shape rather than silently treating a failed Boolean as a dry hull.
- [x] Implement per-group draft and submerged `y`-extent calculation in metres using `shape.optimalBoundingBox(False, False)`. The current method passed the real-FreeCAD simple-solid checkpoint and was exercised in the fresh RP2 pipeline run.
- [x] Implement per-group Boolean union and provisional wetted-area summation in m², excluding faces within 0.0001 mm of the waterplane. Filled displacement envelopes without unwetted internal faces remain an assumption.
- [x] Export schema-versioned JSON with per-group geometry, units, source paths, Shipshape version, mass, density and flotation metadata. Reject nonfinite JSON values and create a new output without overwriting an old artifact.
- [x] Obtain and inspect fresh output from the current dimension implementation. The calculated vaka extent is approximately 9.0 m, superseding the historical 13.5 m result; the ama extent is approximately 9.3 m. No nominal dimensions were manually substituted.
- [x] Verify dimensions, overlapping-solid union, union volume, waterline-cap exclusion and dry-group handling using actual FreeCAD solids. Expected draft, length, volume and wetted area were 0.5 m, 4.0 m, 2.0 m³ and 9.0 m²; the user reported passing checks with area 8.999999999999998 m².
- [x] Inspect copied submerged RP2 envelopes. The user confirmed that the inspection looked correct. This is visual inspection evidence, not proof that hidden internal surfaces are absent.
- [x] Manually merge `hull_inputs.py` and demonstrate successful normal-Python loading into named `HullInput` records without importing the FreeCAD worker. The worker/loader remain generic; hull selection at the `BoatInput` boundary is explicit.
- [x] Run the complete current RP2 preparation worker with FreeCAD 1.1.3, Shipshape 0.10.0 and `FreeCADBackend`; create a uniquely named output and load its geometry successfully.
- [x] Check the source FCStd hash against the recorded snapshot and record available run provenance, settings, geometry values and limitations in [progress_log.md, section 26](progress_log.md#26-m9-closeout--18-october-2026).
- [ ] **Keep in view — exhaustive geometry audit:** detailed placement, selection-overlap and hidden/internal-surface checks beyond the completed visual inspection. The filled-displacement-envelope assumption remains provisional.
- [ ] **Keep in view — automated full-input provenance:** capture immutable identities and all extraction settings for every preparation input. The FCStd hash and available run settings are recorded; automated complete provenance is not claimed.
- [ ] **Keep in view — permanent additional tests:** loader and other previously deferred regression batches remain deferred. Interactive/checkpoint runs do not increase the permanent regression-test count.
- [ ] **Optional later integration:** add a normal-Python launcher and connect the generation module's returned FCStd path. Neither is needed to manually prepare geometry once and consume its JSON during the demo.

Accepted preparation output (2026-10-18): `artifact/rp2.closehaul.hulls.20261018T101726Z.2fb84d9b.json`. The run used fixed zero heel/pitch, water density 1025 kg/m³ and 1% relative flotation-force tolerance. Achieved force error was approximately 0.955%, with modelled mass 2467.93 kg and original-coordinate waterline 0.27880859375 m. The previously accepted mass/component breakdown was not reopened.

Source FCStd SHA-256: `327798d7ec3302fd1ac36dfdd293d13c6eeadc908a6ae4a8e37b4863b439c1e2`.

Prepared geometry, in metres and square metres:

- Ama: draft `0.27880859385`; submerged length `9.3000000001`; wetted area `6.86703415811`.
- Vaka: draft `0.27880859385`; submerged length `9.00000000033`; wetted area `10.83923045978`.

Earlier mocked worker checks remain historical evidence; the current closeout additionally records user-reported actual FreeCAD execution, predictable-solid checks, successful JSON consumption and visual RP2 inspection. No new permanent regression tests or tests rerun by the assistant are claimed.

**M9 completion decision:** the essential initial-snapshot implementation and verification checkpoints have passed. Both hulls' prepared geometry is accepted for the provisional numerical model, with the filled-envelope assumption, deferred audits and optional integration retained. This does not complete V1 or validate physical RP2 performance. Next: M10 force residuals.

## M10: combine force residuals — numerical core verified; standalone diagnostics present

- [x] Replace the residual placeholder with `ForceEvaluation` and `evaluate_force_residual()`. Single/multiple equilibrium attempts and the later leg/voyage orchestration are implemented in their separate layers.
- [x] Evaluate the shared velocity state once for each trial speed and heading.
- [x] Sum sail forces and the hull-only vector `[Y_vaka + Y_ama, -(Rf_vaka + Rf_ama)]`.
- [x] Return total starboard and forward force as the two equilibrium residuals; do not add a target-COG residual.
- [x] Retain component forces and derived velocities in `ForceEvaluation`.
- [x] Preserve coefficient provenance through `CoefficientDataset` and optional `SailInput.coefficient_provenance`, keeping the two-table loading interface. Do not duplicate unchanged provenance in every `ForceEvaluation`.
- [x] Propagate invalid-state/component errors and reject nonfinite residuals; never substitute artificial zero residuals.
- [x] Save and pass ten M10 integration tests covering component addition, units, signs, hydrodynamic power, shared-state reuse and failure handling. They pass within the current 104-test focused checkpoint; the historical 63-test run had a different scope.
- [x] Implement and test standalone `diagnose_equilibrium_bounds()` and `diagnose_hull_model()`. They report numerical-bound proximity and hull Reynolds numbers/limitations, not a physical-validity verdict. The earlier diagnostic deferral is superseded for these helpers only.
- [x] Share `_calculate_hull_reynolds_number()` between friction and hull diagnostics. Keep raw-input validation at public boundaries and calculated-result checks in the internal helper. Existing friction guards remain; no broader validation refactor was performed.
- [ ] Complete the M13 reproducibility/provenance audit. `VoyageResult.voyage_input` already retains the selected `BoatInput` and its sail coefficient provenance; standalone `LegResult` does not carry a complete run-input record. The remaining question is the minimal consistent attachment/reporting of assumptions and selected geometry/load provenance, not duplicating values already retained.

Checkpoint passed for the numerical core: every residual component is traceable to a force contribution in newtons. Diagnostic reporting remains explicitly open. Existing finite-value, reverse-motion and singularity guards stay in place. M11 synthetic solver development is not blocked, but numerical convergence must not be presented as physical validity. Before M12 accepts RP2-model candidates, define and enforce navigation/model admissibility, explicitly addressing the known artificial resistance spike near `Re = 100`; do not silently invent a Reynolds cutoff or low-speed force law.

## M11: verify the numerical solver with synthetic fixtures — complete

- [x] Add SciPy as a declared dependency; use bounded trust-region
  least squares with linear loss and a numerical Jacobian.
- [x] Use speed through water and CTW-relative heading offset as numerical
  unknowns. The caller reconstructs unwrapped absolute heading using each
  candidate's CTW; navigation stays outside `equilibrium.py`. This supersedes
  the original fixed absolute-heading-bound formulation.
- [x] Define variable scaling, a fixed residual scale per solve,
  tolerances, evaluation limits, and diagnostic output.
- [x] Verify known roots, multiple roots, a nonzero-residual minimum,
  boundary behaviour, and poorly conditioned cases.
- [x] Independently check final physical residuals instead of relying
  on the solver's `success` flag.
- [x] Test finite-difference sensitivity and bound handling; keep
  synthetic force fixtures separate from production physics.

Evidence (2026-10-19): the user reported all 19 equilibrium tests
passing, followed by all 82 tests in the combined normal-Python
regression. The user also confirmed that SciPy was added to the
declared dependencies. FreeCAD checks were not part of this regression.

Checkpoint passed: numerical termination and force-balance acceptance
are reported independently. These tests verify numerical behaviour,
not RP2 performance, physical-model validity or solution uniqueness.
M12 had not started at that checkpoint; the update below supersedes that status.

## M12: solve the provisional physical model — in progress; exploratory roots only

Decision update (2026-10-20): `example_equilibrium.py` has exercised the real
optimizer, loaders and production force equations with prepared hull geometry,
two unreefed design-size sails and the provisional coefficient proxy. Numerical
roots were obtained and inspected; neither was accepted as validated RP2
performance. The source audit retained the expression as an exploratory local
approximation without changing signs, coefficients, speed arguments or scope.
The focused regression checkpoints and the example execution are distinct evidence.

- [x] Implement/test minimum navigation speed, initialization and fixed numerical bounds. Recompute navigation bounds with new conditions, raise a nonnegative supplied speed guess below the new minimum without relaxing the bound, and retain its heading offset; reject above-cap or invalid guesses.
- [x] Initialize default heading offset to zero, corresponding to heading equal to candidate CTW. Test all eight waypoint directions for initialization and a non-northward target in callback/heading integration; leeway remains derived.
- [x] Connect `solve_waypoint_equilibrium()` to the generic numerical solver through a local two-argument residual callback, reconstructing heading from candidate CTW plus offset on every trial. Preserve absolute heading, final force diagnostics and VMG in the returned candidate.
- [x] Implement/test independent finite-positive VMG reporting through `has_positive_ground_progress`; force balance and optimizer success remain separate checks.
- [x] Implement/test default plus nine generated starting guesses, exact duplicate removal, attempt-order preservation, unbalanced candidates, recorded per-attempt `ValueError`s and propagation of unexpected exceptions.
- [x] Implement/test numerical grouping by STW and circular absolute-heading differences, requiring pairwise agreement within each group. Preserve original attempt indices, distinguish numerical tolerances from physical accuracy, and document possible input-order dependence.
- [x] Implement/test greatest-positive-VMG numerical candidate selection, with earliest-attempt exact ties. This is not dynamic-stability, model-validity or global-optimality acceptance.
- [x] Add and execute the reproducible real-solver example, preserving errors and unbalanced candidates. Run-specific conditions, numerical roots and limitations are recorded in [progress_log.md, Section 28](progress_log.md#28-m12-integration-experiments-and-source-audit--20-october-2026).
- [x] Add/run the zero-current force-residual contour sweep and visually inspect its crossings near the two numerical roots. The grid range is exploratory, not a physical validity domain or proof of exhaustive root coverage.
- [x] Audit Equation 56, speed scheduling, signs, separate hull application and source evidence; save the lasting reasoning and decision in `docs.md`, Section 6.
- [x] Perform a read-only mirrored-wind/root force check: reversing east/west air velocity and heading reverses lateral forces/leeway while preserving forward forces and residual magnitudes. No general port/starboard symmetry of the real proa is implied.
- [x] Save and pass `tests/test_example_equilibrium.py`: the real loaders, production forces, multi-attempt optimizer and numerical selector produce a force-balanced, positive-progress candidate for the fixed historical northbound/westward-air setup at numerical caps of 5, 8 and 10 m/s. Actual evaluated force components are independently checked against the 1 N tolerance at each cap. This does not execute the currently edited example, prove root uniqueness, or establish physical applicability.
- [x] Propose, save and pass the permanent mirrored-wind force-sign regression. Three state subcases check aggregate/per-component force reflection, AWA/leeway reflection, unchanged apparent-wind speed and residual magnitude, and expected opposing sail/hull lateral-force directions. This evaluates production forces and loaders without rerunning the optimizer or FreeCAD; it does not accept either root as physically valid.
- [ ] **Deferred:** `summarise_equilibrium_attempts()`, `EquilibriumSearchResult`, and changing the multi-attempt runner's return type. Do not inline reporting into the runner as an alternative. Reconsider the reporting interface after inspecting the real-model example.
- [ ] **Deferred:** consolidated diagnostic attachment and final-result reporting/provenance. Existing standalone diagnostics remain available; their integration is not complete.
- [ ] **Deferred by user decision (2026-10-20):** the proposed `sideways_to_forward_speed_ratio` field in `HullModelDiagnostics` and its associated validation/tests. It is optional inspection data, not required for force evaluation, equilibrium solving or voyage orchestration. For positive forward motion, leeway already contains equivalent information through `abs(tan(leeway))`. No ratio field, numerical threshold or physical-acceptance flag has been implemented; deferring it does not establish model applicability or resolve the acceptance policy.

- [ ] Define the remaining physical-applicability and result-acceptance policy. Existing numerical bounds prevent unsupported reverse motion but do not establish small-leeway applicability or an RP2 validity window; no numerical cutoff was justified by the audit.
- [x] Adopt the user-approved exploratory-use policy (2026-10-20): the tested numerical pipeline may support explicitly labelled conditional M13 travel times, while physical applicability, broader root-coverage checks and additional coefficient scenarios remain open. Numerical selection is not physical acceptance; no arbitrary limits, invented datasets or validated RP2 recommendations are introduced.
- [x] Implement arrival-first and the special zero-STW branch in `simulate_leg()`: exactly equal air/current Earth velocities produce current-only ground motion, with undefined heading/CTW/leeway. Stationary, positive on-track drift and unsuitable drift have separate results. This does not add general acceleration or a general zero-STW equilibrium solver.
- [ ] Complete model-feasibility wording and domain assessment for grouped roots. Existing grouping/selection operates on numerical force/progress criteria only; neither observed root supports a validated heading or ETA.
- [ ] Define a repeatable wider-speed-cap/starting-point sensitivity comparison and retain alternative roots. The 5 versus 8 m/s experiment showed a second root outside the smaller cap; a general comparison policy is not implemented.
- [x] Pass the limited fixed-fixture regression at 5, 8 and 10 m/s numerical caps. Each subcase requires a balanced, positive-progress candidate within its cap; this does not complete the general sensitivity/root-coverage policy above or require identical results across caps.
- [x] Pass six nearby starting guesses around the two observed numerical branches at an 8 m/s cap. Check actual residuals, positive progress, within-branch agreement to 0.001 m/s and 0.001 rad, and distinct branches on opposite sides of the historical 5 m/s cap. These are numerical comparison settings, not physical validity limits; this is not exhaustive root coverage or dynamic-stability evidence.
- [x] Clarify the coefficient JSON's provisional drag-only 180-degree assumption and signed port/starboard reflection; remove the conversational symmetry question without changing coefficients or source identifiers.
- [ ] Run each complete provisional coefficient scenario separately; preserve failures and domain exclusions.
- [ ] Record raw force residuals, model warnings, bounds, starting guesses, and reproducible inputs for every reported result.

Physical-acceptance checkpoint remains open: a physically accepted root would need both equilibrium and justified model/navigation validity checks. Under the approved exploratory-use policy, M13 may use numerically balanced, positive-progress candidates with explicit unresolved-applicability limitations, not a physical-validity verdict. Local solver failure is not proof that the waypoint is physically unreachable.

## M13: report one direct leg — internal V1 checkpoint

Exploratory implementation approved on 2026-10-20. The earlier deferral is
superseded for incremental leg orchestration and explicitly conditional travel
times only. `simulate_leg()` is now implemented; formal M13 closeout remains paused. M12 remains partially open,
and no ETA or heading becomes validated RP2 performance or a safety guarantee.
Deferred summary/reporting abstractions and runner-return changes stay deferred.

- [x] Merge the reviewed `LegResult` into `voyage.py`, the user-approved shared single-/multi-leg orchestration module. Includes start/target positions, status, distance, optional duration/ground velocity, attempt records and selected index, optional timezone-aware start time and derived UTC arrival time. The original five timing/validation tests and later orchestration tests are saved in `tests/test_voyage.py`; the single-/multi-leg functions are implemented.
- [x] Use navigation inputs to obtain distance and target bearing; handle arrival before solving.
- [x] Implement the deferred zero-STW branch at this orchestration boundary: for exactly matching air/current Earth velocities, use zero water-relative boat velocity and current as ground-relative velocity. CTW, leeway and a solved heading are undefined. Distinguish stationary, positive on-track drift, and sideways/adverse drift before computing any conditional ETA. This is a steady-state assumption, not instantaneous stopping; do not classify stationary/off-track drift as a numerical solver failure or proof of general waypoint unreachability.
- [x] Return heading, CTW, derived leeway, STW, SOG, resulting COG when defined, and along-/cross-track ground velocity.
- [x] Calculate conditional ETA only for positive along-track ground speed; never divide by zero or report an ETA for an invalid solution.
- [ ] Distinguish invalid input, outside-domain states, solver failure, and model-supported feasible/marginal/infeasible conclusions.
- [ ] Report per-scenario outcomes as assumption sensitivity, not statistical confidence intervals or guaranteed bounds.
- [x] Provide `load_voyage_inputs()` and runnable Python module examples using supplied JSON before a frontend. The example uses a fixed fixture path; there is no general CLI argument parser.
- [ ] Add end-to-end cases for arrival, calm/degenerate states, adverse current, unsupported states, and successful direct-track solutions.

Checkpoint: one leg produces a reproducible result with assumptions and force diagnostics. The recommendation is an assumed maintainable true-north heading, not verified rudder/steering feasibility.

## M14: define voyage inputs and subdivide the supplied route — implemented

- [x] Accept ordered waypoints, the selected boat/load configuration, and a timezone-aware departure timestamp; normalize calculation timestamps to UTC.
- [x] Validate waypoint coordinates, route order, positive segmentation settings, and explicit handling of coincident points and already-arrived waypoints.
- [x] Define a documented maximum sub-segment length; if a duration cap or adaptive refinement is used, define bounded retry/refinement limits.
- [x] Subdivide direct legs while retaining exact original endpoints, leg identifiers, waypoint identifiers, and sub-segment order.
- [x] Calculate each sub-segment's distance and target direction using the agreed navigation convention.
- [x] Test endpoint preservation, distance consistency, subdivision order, invalid settings, and equivalent timezone representations.

Checkpoint: a supplied route produces deterministic ordered sub-segments whose original waypoint boundaries are preserved. This does not add indirect routing or geographic hazard checks.

## M15: obtain conditions by position and predicted time

- [ ] Define a small environmental-provider interface taking latitude, longitude, and a timezone-aware timestamp and returning validated conditions plus provenance.
- [ ] Implement a provider for supplied/offline position/time-indexed conditions; a particular live API is not a prerequisite.
- [ ] Specify supported units, direction conventions, spatial/temporal interpolation, and permitted coverage before querying real data.
- [ ] Record dataset/source revision, forecast issue time where available, valid times, lookup position/time, and interpolation details; keep the dataset revision fixed within a run.
- [ ] Handle unavailable, invalid, or outside-coverage data explicitly; do not silently replace it with calm conditions or undocumented extrapolation.
- [ ] Test known queries, interpolation cases, unit/convention conversion, coverage boundaries, and missing data.

Checkpoint: deterministic position/time queries return the expected environmental values and metadata, or a clear reason the segment cannot be assessed.

## M16: run the sequential quasi-steady voyage — partial

- [x] Normalize departure to UTC and reuse the caller's prepared `BoatInput` across segments. The example loads its hull snapshot once; the voyage loop does not rerun FreeCAD.
- [ ] At each sub-segment's predicted start position and time, obtain conditions and freeze them for its equilibrium solve and ETA estimate.
- [ ] Reuse preceding solved STW/heading as a bounded warm start where valid; use a nearby unwrapped heading and a documented fallback when the previous guess is inadmissible. Recompute CTW, apparent wind, and all forces rather than retaining their old directions.
- [ ] Check alternative admissible roots and document deterministic selection and continuity-warning policies. Flag unexplained large changes without imposing arbitrary speed-change limits or claiming to preserve momentum.
- [ ] Independently verify force residuals, model validity, negligible cross-track ground velocity, and positive along-track ground progress before accepting a travel segment.
- [x] Calculate duration from distance and positive waypoint VMG, then advance the accumulated voyage clock. Fixed maximum-length subdivision is implemented; adaptive refinement/duration limits are not.
- [ ] Retain segment diagnostics and arrivals at original waypoints, including lookup times, environmental provenance, solved states, warnings, and conditional durations.
- [x] Stop at the first unresolved segment with the assessed prefix, location/time, status, and reason; withhold a complete voyage ETA. Do not invent waiting, motor assistance, or another route.
- [ ] Run each complete model scenario from the same departure, using that scenario's own accumulated times for subsequent environmental queries.

Original checkpoint, not yet met: earlier segment ETAs must determine later condition lookup times and outcomes. The present loop advances timestamps but consumes conditions already supplied by the caller. A successful run returns a complete conditional timeline; an interrupted assessment preserves useful partial results without claiming physical infeasibility solely from solver failure.

## M17: verify and expose the complete V1 workflow — partial

- [ ] Test that subdividing a constant-condition route preserves its total ETA within documented numerical tolerance using deterministic fixtures.
- [ ] Verify exact forecast-query positions/timestamps and demonstrate that changing an earlier segment's ETA changes later conditions and results.
- [ ] Test missing forecast coverage, model-domain exclusions, failed equilibrium solves, and nonpositive-progress outcomes; none may produce a fabricated complete ETA.
- [ ] Test warm-start adaptation, the heading seam, alternative roots, and continuity warnings with controlled fixtures.
- [ ] Re-run journeys with finer subdivision from the same departure and fixed dataset; compare total ETA, lookup history, and status using a documented resolution-sensitivity criterion.
- [ ] Verify that each uncertainty scenario follows its own timeline; do not combine segment-wise fastest/slowest results into unsupported voyage bounds.
- [ ] Extend the JSON/CLI interface to accept a complete route, departure time, environmental data, and model/settings choices and return either complete or partial voyage output.
- [ ] Include assumptions, exclusions, source revisions, settings, per-segment/waypoint results, and unresolved reasons in reproducible output; align the README and process log with the completed V1 scope.

Original completion checkpoint, not yet met: the full forecast-aware supplied-route assessment and its failure paths must pass deterministic end-to-end tests. Synthetic fixtures verify implementation, not real RP2 performance; V1 remains a provisional advisory estimate.

## Ongoing documentation and evidence

- [ ] After each completed milestone, update this tracker and the process log with the change, checkpoint, result, and remaining limitations.
- [ ] Keep README scope, units, frame conventions, and model-status wording consistent with the implementation.
- [ ] Record engineering decisions, source adaptations, validity limits, and reasons for any plan changes.
- [ ] Keep test evidence and reproducible example inputs for the final report, including unsuccessful runs.

Historical focused regression command (104 tests at that checkpoint; not the latest verification):

```powershell
.\.venv\Scripts\python.exe -B -m unittest src.voyage_simulation.tests.test_velocity src.voyage_simulation.tests.test_hydrodynamic src.voyage_simulation.tests.test_equilibrium src.voyage_simulation.tests.test_simulation
```

Do not use blanket normal-Python discovery as a substitute: `test_hull_worker.py`
is a separate FreeCAD/manual checkpoint script with environment-specific imports
and execution. Other normal-Python modules are not included in this focused count.

Passing tests verify the implementation against its stated model; they do not validate real RP2 performance.

## Later backlog — not part of the current V1

- [ ] Generate provisional speed polars from the solver rather than supplying fabricated polars as model inputs.
- [ ] Follow up the initial lateral-force audit with original-source or naval-architecture evidence as needed; propose any replacement and fuller resistance model separately. The first audit is recorded in `docs.md`, Section 6, but no RP2 validity window or replacement model was established.
- [ ] Add rudder forces and yaw equilibrium; assess heading-maintenance feasibility.
- [ ] Add heeling-moment diagnostics and separately justified stability screening.
- [ ] Add quasi-static heel and geometry updates if suitable righting data is available.
- [ ] Improve tanja/twin-rig coefficients and explicit trim modelling with appropriate aerodynamic analysis or experiments.
- [ ] Add hull interaction, waves, manoeuvre losses, and transient dynamics as separately justified extensions.
- [ ] Add motor thrust, electrical demand, solar generation, and battery-energy accounting.
- [ ] Add indirect routing, shunting/tacking, and geographic constraints with an explicit safety scope.
- [ ] Plan physical measurements when RP2 becomes available: loaded drafts, wind, heading, water-relative motion, independent current, GPS, sail configuration, and attitude.
- [ ] Calibrate using one dataset and validate against separate measurements; keep measurement uncertainty and model uncertainty distinct.

