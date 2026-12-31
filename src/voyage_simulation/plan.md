# RP2 voyage simulation: engineering and implementation plan

## Handover reading guide

This is the full engineering plan retained from development, including historical
baselines and intended capabilities. The original student is handing over an
unfinished research prototype. Use [README.md](README.md), [HANDOVER.md](HANDOVER.md)
and the current snapshot in [TODO.md](TODO.md) for the delivered state.

At code baseline `073c532`, the shared velocity/force calculations, numerical
equilibrium, direct-leg results, great-circle subdivision, JSON input and
sequential complete/partial voyage loop exist. The supplied JSON assigns fixed
conditions per original leg. Position/time environmental lookup, warm starts,
root-continuity warnings and full reproducibility/model-validity assessment do
not. M12 applicability remains open and M13 formal closeout is paused.

The implemented numerical unknowns are STW and heading offset relative to CTW;
absolute heading and leeway are derived for each trial. Older absolute-heading
box formulations below are retained as considered alternatives, not the current
wrapper implementation. All formulas and source discussions remain provisional.
No motor, battery, solar-energy or power-schedule optimiser is integrated.

The larger voyage/motor-energy planning direction is future work for a successor.
The current branch is not presented as ready for integration into main.

The agreed V1 is a quasi-steady, forecast-aware estimator for a supplied voyage with ordered waypoints, using provisional sail coefficients and a partial hull-force model. A steady-state calculation for one constant-condition segment is its reusable engine, not the final V1 deliverable. Its first success criterion is a correct, traceable voyage calculation—not an accurate RP2 ETA.

Repository baseline verified on 2026-10-10: the nine vector tests passed. At that baseline, the navigation-velocity function was incomplete and its package import failed. The implementation table below is a historical snapshot; use [TODO.md](TODO.md) and the process log for subsequent progress. V1 delivery scope was revised on 2026-10-11 to require the full segmented journey layer.

This plan retains the latest scope and explicitly reconciles the earlier revisions.

## 1. Purpose and requirements

V1 must help sailors examine a supplied journey between waypoints. Given ordered waypoints beginning at the departure position, a departure date/time, boat configuration, and environmental data varying with position and time, it assesses the submitted direct-leg route through successive steady-state segment solutions.

Each straight waypoint leg is divided into smaller sub-legs. Wind and current are sampled at each segment's starting position and predicted arrival time, then held constant for that segment's solve and travel-time estimate. Earlier travel times determine the conditions sampled later. Constant conditions across the whole journey are a test case, not a V1 limitation.

For each segment, V1 should calculate whether an admissible equilibrium exists with ground-relative velocity directed toward the next sub-point. If one is found, it should return:

- Heading, course through water, and leeway.
- Boat speed through water and speed over ground.
- Apparent-wind velocity, speed, and angle.
- Sail forces and separate vaka and ama force contributions.
- Along-track and cross-track ground velocity.
- Conditional ETA.
- Numerical convergence information, model validity, and assumptions.

The complete voyage result must additionally include:

- The supplied route and departure time, plus the generated sub-points and segment settings.
- Segment start/end times and predicted arrival times at the original waypoints.
- Wind/current values and environmental-data provenance for each segment.
- Conditional total elapsed time and final arrival time when every segment is resolved.
- A partial timeline, last resolved point, and first unresolved segment with its cause when the journey cannot be completed within the model or supplied data.
- Continuity warnings, alternative-root information where relevant, and segmentation-sensitivity results.

**V1 definition of done:** the complete position/time-dependent waypoint workflow is implemented and verified, including failure handling and reproducible voyage output. A successful single-leg calculation alone does not complete V1. Milestones 0–17 are required; M13 is the constant-condition engine checkpoint, followed by the journey layer in M14–M17.

All directional outputs should be referenced to **true north**. An actual magnetic-compass reading would need conversion before comparison.

There are two distinct success criteria.

**Software correctness:** coordinate transformations, velocity relationships, force calculations, and solver behaviour agree with independently checkable cases. Results are reproducible, and failures are classified correctly.

**Physical predictive accuracy:** the model reproduces RP2’s measured sailing performance. This cannot currently be established because RP2 measurements are unavailable and substantial resistance terms are intentionally omitted.

A successful V1 therefore produces **verified calculations within an explicitly provisional model**. It does not establish validated voyage performance.

## 2. Decision reconciliation

### Accepted model

| Topic | Current decision |
|---|---|
| Operating condition | Quasi-steady sailing through the segments of a supplied multi-leg voyage |
| Required V1 route scope | Ordered waypoints, departure time, subdivision, environmental updates, and an arrival timeline |
| Environmental sampling | Position/time lookup at each segment start; conditions frozen within that segment |
| Previous segment solution | Numerical warm start and continuity reference, not an integrated arrival-velocity state |
| Earth frame | Two horizontal components: east, north |
| Boat frame | Starboard, forward; vertical axis upward |
| Angles | Clockwise from north; radians internally |
| Solver unknowns | Physical state: STW and heading; implemented numerical state: STW and CTW-relative heading offset |
| Target direction | Cross-track cancellation enforced algebraically; positive ground progress enforced by the voyage solver |
| Velocity-helper contract | Return cross-current-cancelling candidates, including zero or negative ground progress; do not raise a progress-related error |
| CTW | Derived from \(V\), current, and target COG |
| Leeway | Derived from CTW minus heading |
| Sail coefficients | Provisional tables indexed by apparent-wind angle |
| Sail trim | Approximately optimal for the selected coefficient dataset |
| Hull lateral force | Provisional linear contribution for each hull |
| Forward hull resistance | ITTC-1957 skin friction for each hull |
| Geometry | One sailing load case, fixed at zero heel and pitch |
| Heading maintenance | Assumed; steering capability is not solved |

Rudders, yaw equilibrium, heel, pitch, hull interaction, form factors, wave-making resistance, residuary resistance, external waves, motor assistance, and solar generation remain excluded.

### Superseded approaches

The following should no longer guide V1 implementation:

- Solving independently for speed and leeway.
- Searching headings with a separate speed–leeway equilibrium solver.
- Adding a third residual for target COG.
- Looking up ORC coefficients using sail angle of attack or `rig_rotation`.
- Requiring a fabricated boat-speed polar.
- Making residuary resistance, form factors, or rudders part of current V1.
- Initializing speed using only the perpendicular current component.
- Treating the heading-to-COG difference as water-relative leeway.
- Requiring a separate public current-projection helper.
- Rejecting negative ground progress inside `calculate_target_velocities()`; progress admissibility belongs to the voyage solver.
- Declaring V1 complete after one constant-condition leg and deferring waypoint chains or time-dependent environmental sampling outside V1.

Boat-speed polars can eventually be generated from the completed model.

### Verified implementation progress — 2026-10-10 baseline

| Repository component | Verified condition |
|---|---|
| [vector.py](vector.py) | `ENUVector`, `BoatVector`, compass conversions, frame transformations, and angle wrapping exist |
| [test_vector.py](tests/test_vector.py) | Nine tests; all pass |
| [inputs.py](inputs.py) | Navigation, environment, sail, and boat dataclasses exist; several helper calculations are implemented |
| [velocity.py](velocity.py) | Negative-speed and cross-current checks exist; zero-speed return exists; positive-speed calculation is unfinished |
| Velocity import | `from vector import ...` fails when imported as `src.voyage_simulation.velocity` |
| Velocity tests | No `test_velocity.py` currently exists |
| Force calculations | Not implemented in this package |
| Equilibrium solver | Not implemented |
| Leg orchestration | Not implemented |
| [requirements.txt](../../requirements.txt) | SciPy is not yet declared |

The input dataclasses should be retained and developed incrementally. Their presence does not mean their validation or physics is complete. In particular, water viscosity currently allows `None`, coefficient interpolation is unfinished, and input-validation tests are absent.

### Clarifications needed before using the equations

These do not expand V1:

1. **MATEC sign convention:** its printed damping matrix and negative derivative appear inconsistent when combined literally. V1 should use the derivative directly, giving a force opposing sway. Section 6 explains this.
2. **Nominal versus trial forward speed:** the paper calls its \(U\) a nominal speed. Replacing it with each trial’s forward water-relative component \(u\) is an RP2 modelling assumption.
3. **Upright waterline:** with heel and pitch constrained to zero, a waterline satisfying vertical force balance need not satisfy roll and pitch moment equilibrium. Call it the *upright flotation waterline*, rather than claiming complete hydrostatic equilibrium.
4. **ORC coefficient signs:** some tabulated lift coefficients become negative. They must be treated as signed coefficients rather than universally positive lift magnitudes.
5. **Navigation status:** an unsuccessful numerical search cannot establish physical infeasibility.

## 3. System boundaries and assumptions

Steady state means boat velocity and heading are constant during the modelled segment. The horizontal force balance is therefore approximately zero. The calculation predicts an equilibrium; it does not simulate acceleration into that equilibrium.

The voyage clock nevertheless advances by each segment's estimated travel time. Solver iterations are numerical candidate evaluations, not physical time steps. Conditions can change between segments as their predicted positions and times change.

Assume the sailors make suitable adjustments to maintain the required ground track within a segment. Turning and steering dynamics remain outside V1. Separately, approximate the boat as operating at the newly solved steady speed throughout each segment; startup and speed-adjustment delays are omitted. Course-maintenance capability alone does not establish that those delays are negligible.

Retain the previous solved STW and heading for numerical initialization and continuity diagnostics. Do not claim this preserves physical momentum, and do not impose invented acceleration limits to force successive steady solutions to match. Abrupt changes in conditions or predicted performance should be reported as limitations of the quasi-steady estimate.

Wind and current are supplied as Earth-relative velocity vectors:

\[
\mathbf a^e=\text{air velocity relative to Earth}
\]

\[
\mathbf c^e=\text{water velocity relative to Earth}
\]

Current affects navigation and apparent wind through the velocity relationships. Hull forces depend on boat motion relative to the surrounding water.

Geometry is prepared once for a selected load case and held fixed during the solve. This avoids running FreeCAD or buoyancy calculations inside every residual evaluation.

Both sails receive the same apparent-wind vector. The initial calculation neglects wind variation with height and interaction between the two sails. The coefficient tables represent assumed trim performance, so explicit rig rotation is not currently a force-model control.

The main consequences of omitted physics are:

| Omission | Consequence |
|---|---|
| Rudders and yaw equilibrium | A calculated heading is an assumed maintained orientation; steering feasibility is unverified |
| Heel and pitch | Immersion and sail orientation do not change under sailing loads |
| Additional hull resistance | Calculated speeds and ETAs can be substantially misleading |
| Hull interaction | Separate hull forces may not reproduce the assembled proa |
| Acceleration and manoeuvres | No departure, turning, shunting, or settling time |
| Within-segment environmental variation | Conditions vary along the voyage but are sampled and frozen within each segment; coarse segmentation may miss changes |
| Obstacles and route constraints | Directional feasibility does not establish a navigable route |

Missing positive resistance contributions tend to make the model optimistic, but the complete ETA error is not a known one-sided bound because the sail and lateral-force approximations also have uncertain errors.

V1 can assess successive direct-direction equilibria along the supplied route and construct a conditional arrival timeline under its quasi-steady assumptions. It cannot establish physical reachability of the transitions, steering capability, or operational suitability.

## 4. Quantities and data requirements

Use these classifications:

- **Supplied:** entered or loaded from environmental/configuration data.
- **Geometry-derived:** calculated during geometry preparation.
- **State-derived:** calculated during a residual evaluation.
- **Solver unknown:** adjusted by the nonlinear solver.
- **Initial guess:** a starting value used numerically.

The Python names below preserve existing names where practical. They are proposed names for quantities that do not yet exist.

### Navigation and environmental quantities

| Meaning and symbol | Python name | Unit | Frame/sign convention | Classification | Basis and limitations |
|---|---|---|---|---|---|
| Start latitude/longitude | `current_latitude`, `current_longitude` | degrees at input boundary | Geographic; north/east positive | Supplied | Existing `NavInput`; validate ranges |
| Target latitude/longitude | `target_latitude`, `target_longitude` | degrees | Geographic | Supplied | Existing `NavInput` |
| Arrival tolerance \(d_{\rm arrival}\) | `arrival_tolerance` | m | Non-negative distance | Supplied | Numerical/navigation choice |
| Target direction \(\chi\) | `target_COG` | rad | Clockwise from true north | State-derived or supplied | Initial bearing; undefined for coincident positions |
| Distance \(d\) | `distance_to_target` | m | Non-negative | State-derived | Current code uses a spherical approximation |
| Earth radius \(R_E\) | `EARTH_RADIUS` | m | Spherical Earth model | Supplied model constant | Current code: \(6\,371\,008.8\) m |
| Air velocity \(\mathbf a^e\) | `wind_to_east`, `wind_to_north` | m/s | East/north positive | Supplied | Assumed uniform over the segment and sails |
| Current \(\mathbf c^e\) | `current_to_east`, `current_to_north` | m/s | East/north positive | Supplied | Assumed uniform within each segment; resampled along the journey |
| Air density \(\rho_a\) | `air_density` | kg/m³ | Positive scalar | Supplied | Document its origin; humid-air calculation is optional preparation |
| Water density \(\rho_w\) | `water_density` | kg/m³ | Positive scalar | Supplied | Used consistently in geometry and forces |
| Water kinematic viscosity \(\nu_w\) | `water_kinematic_viscosity` | m²/s | Positive scalar | Supplied | Required for friction; cannot remain `None` |

### Required voyage inputs and derived timing

| Quantity | Proposed interface/name | Units or representation | Role and limitations |
|---|---|---|---|
| Ordered route | `waypoints` | Latitude/longitude in degrees | First point is the departure position; preserve original waypoint and leg identifiers |
| Departure instant | `departure_time` | Timezone-aware datetime | Normalize internally to UTC; reject ambiguous naive timestamps |
| Segmentation settings | `segmentation_settings` | Positive maximum segment length in m; optional duration cap in s | Recalculate local bearings; document subdivision and bounded-refinement policies |
| Environmental lookup | `environment_at(latitude, longitude, timestamp)` | Validated environmental values in established units, plus metadata | Data must be indexed by position and time; a supplied/offline dataset is sufficient for V1 |
| Environmental provenance/coverage | Dataset identifiers, forecast issue time, supported region and valid times | Metadata and aware timestamps | Keep data revisions fixed within a run; do not silently extrapolate unavailable conditions |
| Segment arrival instant | `arrival_time` | Timezone-aware datetime | Derived from departure time plus preceding accepted travel times |
| Previous equilibrium | Previous solved STW and heading | m/s and rad | Optional numerical seed/reference, not a required actual initial velocity |

A particular live-weather API is not a V1 dependency. A working provider consuming supplied position/time-indexed conditions is required. Missing or unsupported data prevents a complete assessment rather than being replaced with undocumented calm conditions.

### Velocity and angle quantities

| Meaning and symbol | Python name | Unit | Frame/sign convention | Classification | Basis and limitations |
|---|---|---|---|---|---|
| Total speed through water \(V\) | `boat_water_speed` | m/s | Non-negative magnitude | Solver unknown | \(V=\sqrt{u^2+v^2}\) |
| Heading \(\psi\) | `heading` | rad | Clockwise from true north | Solver unknown | Leave unwrapped locally during solving |
| CTW \(\theta\) | `course_through_water` | rad | Clockwise from true north | State-derived | Undefined at \(V=0\) |
| Forward component \(u\) | `forward_speed` | m/s | Boat \(+y\) | State-derived | V1 forward-sailing domain |
| Starboard component \(v\) | `starboard_speed` | m/s | Boat \(+x\) | State-derived | Signed |
| Water-relative boat velocity \(\mathbf w^e\) | `boat_water_velocity` | m/s | Earth east/north | State-derived | Constructed from \(V,\theta\) |
| Ground-relative boat velocity \(\mathbf g^e\) | `boat_ground_velocity` | m/s | Earth east/north | State-derived | \(\mathbf w^e+\mathbf c^e\) |
| Hull-relative water velocity \(\mathbf h^b\) | `hull_relative_water_velocity` | m/s | Boat starboard/forward | State-derived | Negative boat water-relative velocity |
| Apparent wind \(\mathbf a_{\rm AW}^b\) | `apparent_wind_velocity` | m/s | Boat starboard/forward | State-derived | Air relative to boat |
| Apparent-wind speed \(W\) | `apparent_wind_speed` | m/s | Non-negative magnitude | State-derived | Direction undefined when zero |
| Signed AWA \(\alpha_{\rm AW}\) | `apparent_wind_angle` | rad | Wind **from** direction; starboard positive | State-derived | Different from sail angle of attack |
| Leeway \(\beta\) | `leeway` | rad | CTW relative to heading; starboard positive | State-derived | Small-angle model validity must be checked |
| Along-track ground speed \(G_\parallel\) | `along_track_ground_speed` | m/s | Positive toward target | State-derived | Must be positive for finite ETA |
| Cross-track ground speed \(G_\perp\) | `cross_track_ground_speed` | m/s | Positive right of target direction | State-derived | Should be near zero |
| Speed over ground \(SOG\) | `speed_over_ground` | m/s | Non-negative magnitude | State-derived | Norm of ground velocity |
| Actual COG | `course_over_ground` | rad | Clockwise from true north | State-derived | Undefined at zero ground velocity |
| Travel time \(\Delta t\) | `travel_time` | s | Positive | State-derived | Conditional constant-speed estimate |

The temporary quantities \(C_\parallel\), \(C_\perp\), and the CTW correction \(\delta\) belong inside the velocity calculation or solver initialization. They do not require new persistent input structures.

### Geometry and sail quantities

| Meaning and symbol | Python name | Unit | Frame/sign convention | Classification | Basis and limitations |
|---|---|---|---|---|---|
| Loading/configuration provenance | Prepared-geometry metadata; no `BoatInput.load_case` field | — | Identifies the selected source geometry and loading | Supplied/preparation metadata | Do not require or validate a removed dataclass identifier; preserve the association with mass and source snapshot |
| Loaded mass \(m\) | `loaded_mass` | kg | Positive | Geometry/design preparation | Affects flotation; not directly in steady horizontal residuals |
| Upright waterline \(z_{\rm WL}\) | `waterline_z` | m | Original boat \(z\), upward positive | Geometry-derived | Vertical equilibrium with heel/pitch constrained |
| Hull bottom \(z_{\min,i}\) | `hull_bottom_z` | m | Original boat \(z\) | Geometry-derived | External hull body only |
| Static draft \(T_i\) | `vaka.draft`, `ama.draft` | m | Vertical distance below waterline | Geometry-derived | Each hull is a `HullInput`; a single representative draft is a modelling approximation |
| Submerged length \(L_i\) | `vaka.submerged_length`, `ama.submerged_length` | m | Extent along boat \(+y\) | Geometry-derived | Each `HullInput` stores overall submerged length |
| Wetted surface \(S_i\) | `vaka.wetted_surface_area`, `ama.wetted_surface_area` | m² | External hull surface below waterline | Geometry-derived | Excludes artificial clipping caps and inner surfaces |
| Full nominal sail height \(H_j\) | `sail_height` | m | Positive scalar | Supplied from design | Convert FreeCAD millimetres |
| Nominal sail width \(B_j\) | `sail_width` | m | Positive scalar | Supplied from design | Check consistency with CAD’s use of yard length |
| Reefing \(r_j\) | `reefing_percentage` | % | \(0\) full sail, \(100\) removed | Supplied | Validate interval |
| Reference sail area \(A_j\) | `sail_area()` | m² | One nominal planform area | Geometry/design-derived | Must match the coefficient interpretation |
| Lift coefficient \(C_{L,j}\) | `lift_table` | dimensionless | Signed under documented lift basis | Supplied table, interpolated | Provisional RP2 proxy |
| Drag coefficient \(C_{D,j}\) | `drag_table` | dimensionless | Non-negative drag multiplier | Supplied table, interpolated | Provisional proxy; document missing drag contributions |

**Preparation boundary — implementation checkpoint 2026-10-17:** `hull_values_worker.py` can analyse an existing FCStd and export a `hulls` mapping using configured group names, with `draft`, `submerged_length` and `wetted_surface_area` in SI units. It records mass and constrained upright flotation metadata; the inspected Shipshape 0.10.0 calculation uses 1025 kg/m³ and the worker selects a 1% relative force tolerance. A normal-Python loader should construct named `HullInput` records without importing the FreeCAD worker. The current numerical `BoatInput` remains RP2-specific; this does not authorize a generic-hull refactor of the force model.

The saved closehaul JSON still predates the dimension helper's change to `optimalBoundingBox(False, False)` and contains a 13.5 m vaka extent against a 9 m parameter. M9 verification remains open: obtain fresh evidence and independently inspect geometry before accepting those values. The mathematical definitions below are unchanged; implementation presence is not independent confirmation of the external envelope or its measures.

For hull \(i\), define the submerged body region \(B_i^-\) using the external hull envelope below the chosen waterline:

\[
T_i=
\begin{cases}
\max(0,z_{\rm WL}-z_{\min,i}),&\text{if immersed}\\
0,&\text{otherwise}
\end{cases}
\]

\[
L_i=\max_{\mathbf p\in B_i^-}p_y-\min_{\mathbf p\in B_i^-}p_y
\]

\[
S_i=\int_{\partial B_i\cap\{z<z_{\rm WL}\}}dA
\]

Here \(S_i\) includes the original external hull surface, not a horizontal face created by cutting and closing the submerged solid.

For a dry hull, its force contribution is zero. Skip its friction calculation rather than calculating a Reynolds number using zero submerged length.

### Force and numerical quantities

| Meaning and symbol | Python name | Unit | Frame/sign convention | Classification | Basis and limitations |
|---|---|---|---|---|---|
| Air dynamic pressure \(q_a\) | `air_dynamic_pressure` | Pa | Non-negative | State-derived | \(\frac12\rho_aW^2\) |
| Lateral derivative \(Y_{v,i}\) | `lateral_force_derivative` | kg/s | Negative for \(u>0\) | State-derived | Source derivative, adapted to each hull |
| Hull lateral force \(Y_i\) | `lateral_force` | N | Starboard positive | State-derived | Linearized contribution |
| Reynolds number \(Re_i\) | `reynolds_number` | dimensionless | Non-negative | State-derived | Forward-speed approximation |
| Friction coefficient \(C_{F,i}\) | `friction_coefficient` | dimensionless | Positive in valid domain | State-derived | ITTC correlation |
| Skin-friction resistance \(R_{F,i}\) | `skin_friction_resistance` | N | Non-negative magnitude | State-derived | Acts backward |
| Sail/hull forces | `aerodynamic_force`, `hull_force` | N | Boat starboard/forward | State-derived | Two-component vectors |
| Residual \(\mathbf r\) | `force_residual` | N | Boat starboard/forward | State-derived | Sum of included forces |
| Initial state \(V_0,\psi_0\) | `initial_speed`, `initial_heading` | m/s, rad | Same conventions as unknowns | Initial guess | Numerical starting point |
| Speed margin \(\epsilon_V\) | `speed_margin` | m/s | Positive | Supplied numerical setting | Avoids navigation boundary |
| Force scale \(F_s\) | `residual_scale` | N | Positive, fixed per solve | Supplied/initially derived | Numerical conditioning |
| Force tolerance \(F_{\rm tol}\) | `force_tolerance` | N | Positive | Supplied/derived setting | Numerical accuracy only |
| Leeway limit \(\beta_{\max}\) | `maximum_leeway` | rad | Applied to absolute leeway | Supplied assumption | No RP2-validated value yet |
| Reynolds validity limit | `minimum_reynolds_number` | dimensionless | Positive | Supplied validity policy | Must be justified/documented |

## 5. Velocity and navigation equations

All equations in this section are mathematical relationships or geometric approximations derived for the selected conventions.

### Compass conversions and frame transformations

For magnitude \(M\) and compass direction \(\theta\):

\[
\operatorname{compass\_to\_enu}(M,\theta)
=
M
\begin{bmatrix}
\sin\theta\\
\cos\theta
\end{bmatrix}
\]

For Earth vector \((a_E,a_N)\):

\[
M=\sqrt{a_E^2+a_N^2},
\qquad
\theta=\operatorname{atan2}(a_E,a_N)
\]

Direction is undefined when \(M=0\).

The Earth-to-boat transformation is:

\[
Q(\psi)=
\begin{bmatrix}
\cos\psi&-\sin\psi\\
\sin\psi&\cos\psi
\end{bmatrix}
\]

\[
\mathbf a^b=Q(\psi)\mathbf a^e,
\qquad
\mathbf a^e=Q(\psi)^T\mathbf a^b
\]

The rows represent projections onto starboard and forward axes.

Signed angular differences use:

\[
\operatorname{wrap}(a)=((a+\pi)\bmod2\pi)-\pi
\]

For manually entered meteorological wind speed \(W_{\rm true}\) and direction \(\theta_{\rm from}\):

\[
\mathbf a^e=
-W_{\rm true}
\begin{bmatrix}
\sin\theta_{\rm from}\\
\cos\theta_{\rm from}
\end{bmatrix}
\]

An already supplied east/north air-velocity vector is used directly.

### Waypoint distance and bearing

The existing navigation helpers use spherical geometry. With latitude \(\varphi\), longitude \(\lambda\), and differences \(\Delta\varphi,\Delta\lambda\):

\[
a=
\sin^2\left(\frac{\Delta\varphi}{2}\right)
+\cos\varphi_1\cos\varphi_2
\sin^2\left(\frac{\Delta\lambda}{2}\right)
\]

\[
d=2R_E\operatorname{atan2}(\sqrt a,\sqrt{1-a})
\]

Clamp \(a\) to \([0,1]\) against rounding.

The initial bearing is:

\[
\chi=\operatorname{atan2}
\left(
\sin\Delta\lambda\cos\varphi_2,\;
\cos\varphi_1\sin\varphi_2
-\sin\varphi_1\cos\varphi_2\cos\Delta\lambda
\right)
\]

These follow from great-circle geometry. They are not exact ellipsoidal geodesics.

Check arrival before calculating a target direction. Coincident points have zero distance and no unique bearing.

A fixed local EN direction and a spherical great-circle initial bearing are compatible approximations for short legs. For longer journeys, recalculate bearings over shorter segments; a constant initial bearing does not remain tangent to the entire great circle.

### Current components

Define the target-direction and rightward unit vectors:

\[
\hat{\mathbf t}=
\begin{bmatrix}\sin\chi\\\cos\chi\end{bmatrix},
\qquad
\hat{\mathbf n}=
\begin{bmatrix}\cos\chi\\-\sin\chi\end{bmatrix}
\]

Then:

\[
C_\parallel=\mathbf c^e\cdot\hat{\mathbf t}
=C_E\sin\chi+C_N\cos\chi
\]

\[
C_\perp=\mathbf c^e\cdot\hat{\mathbf n}
=C_E\cos\chi-C_N\sin\chi
\]

Positive \(C_\perp\) pushes right of the target direction.

### CTW candidate for cross-current cancellation

Write \(\delta=\theta-\chi\). Cross-current cancellation requires:

\[
V\sin\delta=-C_\perp
\]

For \(V>0\):

\[
\boxed{\theta=\chi+\sin^{-1}\left(-\frac{C_\perp}{V}\right)}
\]

A real solution requires:

\[
V\ge|C_\perp|
\]

Use a tolerance-aware physical check first, then clamp the inverse-sine argument against rounding.

The principal inverse-sine solution selects a non-negative water-relative component along the target direction:

\[
\mathbf w^e\cdot\hat{\mathbf t}
=\sqrt{V^2-C_\perp^2}
\]

The alternative branch has the opposite along-target water-relative component. A sufficiently strong following current could still produce positive ground progress on that branch. V1 deliberately excludes it; therefore its search does not cover every possible current-assisted solution.

### Water-relative and ground-relative velocities

\[
\mathbf w^e=
V\begin{bmatrix}\sin\theta\\\cos\theta\end{bmatrix}
\]

\[
\boxed{\mathbf g^e=\mathbf w^e+\mathbf c^e}
\]

\[
G_\perp=\mathbf g^e\cdot\hat{\mathbf n}\approx0
\]

\[
\boxed{
G_\parallel
=\sqrt{V^2-C_\perp^2}+C_\parallel
}
\]

`calculate_target_velocities()` is a candidate-velocity calculator. It rejects non-finite inputs, negative speed through water, and insufficient speed to cancel cross-current under the documented tolerance policy. It returns the calculated velocity vectors even when \(G_\parallel\) is zero or negative; those states are valid calculations, not progress-related input errors. Keep its existing three-value return: water-relative velocity, ground-relative velocity, and CTW.

Positive-progress admissibility belongs to the voyage solver, which requires \(G_\parallel>0\) for an accepted direct-leg solution and a finite ETA. Constrain the regular solver's trial-speed domain appropriately and independently verify final progress; do not use progress-related exceptions from the helper to steer numerical iterations.

Cross-current cancellation makes ground-relative velocity parallel to the target line, not necessarily directed toward the target. With positive progress, actual COG equals the target direction; with negative progress it is opposite; at zero ground velocity actual COG is undefined. Correcting a boat’s geographical position relative to a track requires an additional guidance calculation, which is outside this helper.

### Boat components and leeway

\[
\begin{bmatrix}v\\u\end{bmatrix}
=Q(\psi)\mathbf w^e
\]

Equivalently:

\[
v=V\sin(\theta-\psi),
\qquad
u=V\cos(\theta-\psi)
\]

\[
\boxed{\beta=\operatorname{wrap}(\theta-\psi)}
\]

Positive leeway means travel through water lies starboard of heading.

The current-induced angular difference is:

\[
\gamma_c=\operatorname{wrap}(COG-\theta)
\]

Thus heading-to-COG difference combines leeway and current deflection, modulo angle wrapping.

### Hull-relative water and apparent wind

\[
\boxed{\mathbf h^b=-Q(\psi)\mathbf w^e}
\]

\[
\boxed{\mathbf a_{\rm AW}^e=\mathbf a^e-\mathbf g^e}
\]

\[
\mathbf a_{\rm AW}^b=Q(\psi)\mathbf a_{\rm AW}^e
\]

\[
W=\|\mathbf a_{\rm AW}^b\|
\]

For nonzero apparent wind:

\[
\boxed{
\alpha_{\rm AW}
=\operatorname{atan2}
(-a_{{\rm AW},x},-a_{{\rm AW},y})
}
\]

This angle describes the direction **from which** apparent wind arrives.

### SOG, COG, and ETA

\[
SOG=\|\mathbf g^e\|
\]

\[
COG=\operatorname{atan2}(g_E,g_N)
\]

For positive progress and negligible cross-track velocity, \(COG=\chi\) and \(SOG=G_\parallel\).

\[
\boxed{\Delta t=\frac{d}{G_\parallel}}
\]

This is the travel time to the exact waypoint under the constant-state assumption. If arrival tolerance changes the stopping distance, document that separately.

At zero ground velocity, actual COG is undefined and no finite travel time exists.

At \(V=0\), CTW and leeway are undefined. The helper can return zero water-relative velocity and the unchanged current when cross-current is negligible. A following current may give progress; an opposing current gives negative progress. Such a state still needs force equilibrium before it becomes a model solution.

## 6. Physics equations

### Source identification and adaptation

| Reference | Verified location | What it supports |
|---|---|---|
| Wille, Hassani and Sprenger, 2016 | Equations 21–22, PDF p. 4, printed p. 535 | Lift and drag force definitions |
| Same paper | Equations 25–26, PDF p. 4; Equation 30, PDF p. 5 | Relative-fluid velocities, including rotational terms omitted here |
| Same paper | Equations 15–16, PDF p. 4 | ITTC-based friction with a form factor in their fuller model |
| van Tonder, Engelbrecht and Versfeld, 2024 | Equation 56, PDF/printed p. 18 | Linear sway-force derivative |
| Same paper | Equations 15 and 18, p. 10 | Printed damping formulation and sign issue |
| ITTC, *Resistance Test*, 2021, revision 05 | §2.1–2.2, PDF p. 3; equations unnumbered | Friction correlation, Reynolds number, submerged reference length |
| ORC VPP Documentation 2024 | Table 5.1, p. 41; §5.2.1, pp. 40–41 | Provisional mainsail coefficient source |
| Same ORC document | Equations 5.34 and 5.46, pp. 52 and 55 | Evidence that tabulated drag is only part of its drag calculation |

The supplied Wille paper is Kristian L. Wille, Vahid Hassani and Florian Sprenger, *Modeling and Course Control of Sailboats*, IFAC-PapersOnLine 49(23), 532–539 (2016), [DOI: 10.1016/j.ifacol.2016.10.490](https://doi.org/10.1016/j.ifacol.2016.10.490). The verified local copy is `Modeling and Course Control of Sailboats.pdf` in the supplied sailing-paper collection.

The supplied MATEC paper is Ruben van Tonder, Jacobus Adriaan Albertus Engelbrecht and Jaco Versfeld, *Towards the development of an autonomous sailboat: Modelling and simulation of a small autonomous sailboat*, MATEC Web of Conferences 406, 04006 (2024), [DOI: 10.1051/matecconf/202440604006](https://doi.org/10.1051/matecconf/202440604006). The verified local copy is `matecconf_rapdasa2024_04006.pdf` in the supplied sailing-paper collection.

Both use conventional forward/starboard/down body coordinates and North–East–Down Earth conventions. For RP2, map their forward component into boat \(y\), starboard into boat \(x\), and reverse the vertical axis. The scalar sway-force sign remains starboard positive.

The original publication underlying MATEC’s cited slender-body expression has not been independently verified here. Its applicability to RP2 remains an assumption.

### 6.1 Aerodynamic forces

The directly sourced force definitions are:

\[
L_j=\frac12\rho_aA_jC_{L,j}W^2
\]

\[
D_j=\frac12\rho_aA_jC_{D,j}W^2
\]

Wille Equations 21–22 index coefficients by foil angle of attack. V1 instead uses an apparent-wind-angle coefficient envelope under assumed trim. That substitution is deliberate.

For current rectangular reference geometry:

\[
A_j=H_jB_j\left(1-\frac{r_j}{100}\right)
\]

This is a nominal reference area. It should not be obtained by summing both faces of FreeCAD’s thin sail solid. The curved CAD membrane and its nominal rectangle need not have identical areas.

Define:

\[
q_a=\frac12\rho_aW^2
\]

For \(W>0\), drag follows apparent air velocity:

\[
\hat{\mathbf e}_D=\frac{\mathbf a_{\rm AW}^b}{W}
\]

Define the clockwise perpendicular operation:

\[
P_{\rm cw}
\begin{bmatrix}x\\y\end{bmatrix}
=
\begin{bmatrix}y\\-x\end{bmatrix}
\]

Away from the exact headwind/astern angle seams:

\[
s=\operatorname{sign}(\alpha_{\rm AW})
\]

\[
\hat{\mathbf e}_L=sP_{\rm cw}\hat{\mathbf e}_D
\]

Then:

\[
\boxed{
\mathbf F_{{\rm sail},j}^b
=q_aA_j
\left(C_{L,j}\hat{\mathbf e}_L+C_{D,j}\hat{\mathbf e}_D\right)
}
\]

For \(\eta=|\alpha_{\rm AW}|\), its components are:

\[
F_{{\rm sail},j,y}
=q_aA_j(C_{L,j}\sin\eta-C_{D,j}\cos\eta)
\]

\[
F_{{\rm sail},j,x}
=-s\,q_aA_j(C_{L,j}\cos\eta+C_{D,j}\sin\eta)
\]

These component equations are derived from the RP2 vector conventions. A positive AWA means wind arrives from starboard; ordinary positive lift then produces a portward side force when sailing upwind.

Sum the sails:

\[
\boxed{\mathbf F_{\rm aero}^b=\sum_j\mathbf F_{{\rm sail},j}^b}
\]

This addition assumes independent sails experiencing the same apparent wind.

ORC Table 5.1 uses apparent-wind angle. Its low/high pairs describe conventional mainsail shape control, rather than wind-speed categories. Retain paired datasets, but describe “conservative” and “optimistic” as RP2 scenario labels, not validated performance bounds. The plotted drag is \(C_{D0}\); the complete ORC calculation adds further contributions. Some lift values are negative near the astern endpoint. [ORC VPP Documentation 2024, pp. 40–41, 52 and 55](https://orc.org/uploads/files/ORCsy/2024/ORC-VPP-Documentation-2024.pdf).

The coefficient adapter must therefore:

- Preserve documented signs and pairing.
- Convert table angles into radians.
- Specify reference area and interpolation.
- Define headwind and exact-astern handling.
- Avoid silently extrapolating unsupported angles.
- Identify direct tabulated drag as a provisional effective proxy.

Exact-astern behaviour needs a decision before implementation: choosing lift direction solely from the wind-side sign can otherwise create a discontinuity across \(+180^\circ/-180^\circ\).

At \(W=0\), return zero aerodynamic force before normalizing the vector.

### 6.2 Linear lateral hull force

MATEC Equation 56 directly states:

\[
Y_{v,i}=\frac{\partial Y_i}{\partial v}
=-\frac12\rho_w\pi U T_i^2
\]

It is a derivative, with units kg/s.

A first-order expansion gives:

\[
Y_i(v)\approx Y_i(0)+Y_{v,i}v
\]

Assuming zero baseline sideways force and replacing nominal \(U\) with trial forward speed \(u\):

\[
\boxed{Y_i=-\frac12\rho_w\pi uT_i^2v}
\]

Both the zero-baseline assumption and the trial-speed substitution must be recorded.

Applied separately:

\[
\boxed{
Y_{\rm hulls}
=-\frac12\rho_w\pi u
(T_{\rm vaka}^2+T_{\rm ama}^2)v
}
\]

This separate application assumes equal velocities at both hulls and ignores interaction.

There is an apparent sign inconsistency in the printed source: Equation 15 uses \(-D\mathbf v\), Equation 18 places \(Y_v\) in \(D\), and Equation 56 gives negative \(Y_v\). Copying all three literally would produce an accelerating sway term at zero yaw.

For V1, interpret Equation 56 as the signed force derivative and use \(Y_i=Y_{v,i}v\), without another minus sign. The implementation invariant is:

\[
Y_iv\le0
\]

This is a provisional small-leeway contribution. Its zero prediction at \(u=0\), even with substantial sideways motion, is a limitation. It does not represent nonlinear cross-flow.

### 6.3 ITTC-1957 skin friction

For each immersed hull:

\[
Re_i=\frac{uL_i}{\nu_w}
\]

\[
C_{F,i}=\frac{0.075}{(\log_{10}Re_i-2)^2}
\]

\[
\boxed{R_{F,i}=\frac12\rho_wu^2S_iC_{F,i}}
\]

\[
R_F=R_{F,\rm vaka}+R_{F,\rm ama}
\]

The ITTC document directly supplies the Reynolds and friction-coefficient expressions and identifies overall submerged length as the normal Reynolds reference. The resistance expression follows from the coefficient definition. Using forward component \(u\) under nonzero leeway is the V1 approximation. [ITTC Resistance Test, §2.1–2.2, PDF p. 3](https://www.ittc.info/media/11780/75-02-02-01.pdf).

At exactly zero forward water-relative speed, return zero without evaluating the logarithm; skip dry hull contributions. This is the provisional forward-friction term, not a complete model for sideways drift at zero forward speed.

**Provisional low-speed decision (2026-10-13):** retain the ITTC correlation for positive forward speeds while keeping low-speed/Reynolds sensitivity and possible refinement in view for later testing. No new Reynolds cutoff or alternative low-speed law has been selected. Low-Reynolds extrapolation is a development assumption, not established physical applicability.

The formula has a singularity at \(Re=100\). Guard against that singularity and nonfinite calculations; do not silently clip Reynolds number or replace an invalid positive-speed calculation with zero resistance. These mathematical safeguards are required even while physical-model refinement is deferred.

When testing resumes, inspect friction over a speed range with artificial and later prepared RP2 geometry. Once the equilibrium solver is available, evaluate the effect of low-speed handling on convergence, solved speed, and conditional travel time. Record a materiality criterion before concluding that an effect is small. If the numerical influence is small over intended operating cases, refinement may remain deferred with its limitations reported. If the influence is material or numerically unstable, revisit the low-speed model/domain policy. Numerical insensitivity does not validate physical accuracy. These tasks are tracked under M8 in [TODO.md](TODO.md).

This term excludes pressure/form resistance, wave-making, roughness corrections, appendages, and hull interaction. It is **skin-friction resistance**, not total hull resistance.

### 6.4 Combined forces

The accepted hull-only vector is:

\[
\boxed{
\mathbf F_{\rm hydro,hulls}^b=
\begin{bmatrix}
Y_{\rm hulls}\\
-R_F
\end{bmatrix}
}
\]

Therefore:

\[
\boxed{
\mathbf r(V,\psi)=
\begin{bmatrix}
F_{\rm aero,x}+Y_{\rm hulls}\\
F_{\rm aero,y}-R_F
\end{bmatrix}
}
\]

The solver seeks:

\[
\mathbf r(V,\psi)\approx\mathbf0
\]

A useful independent diagnostic is hydrodynamic power:

\[
\mathbf F_{\rm hydro,hulls}^b\cdot
\mathbf V_{\rm boat/water}^b
=Y_{\rm hulls}v-R_Fu\le0
\]

for the forward-sailing domain. The included hull forces should remove energy.

Synthetic force functions may replace these equations in isolated solver tests. They must be identified as test fixtures and excluded from production V1 results.

## 7. Complete calculation sequence

For one trial \(V,\psi\):

| Stage | Inputs | Outputs and checks |
|---|---|---|
| 1. Validate trial | \(V,\psi\), inputs | Finite values; non-negative speed |
| 2. Resolve current | Current, target COG | Temporary \(C_\perp,C_\parallel\) |
| 3. Establish CTW | \(V,C_\perp,\chi\) | Cross-current domain check; selected CTW branch |
| 4. Construct Earth velocities | \(V,CTW,\mathbf c^e\) | Water-relative and ground-relative vectors |
| 5. Check navigation | Ground vector, target direction | Near-zero cross-track velocity; positive solver progress |
| 6. Transform shared state | Earth vectors, heading | \(u,v\), leeway, hull-relative water velocity |
| 7. Calculate apparent wind | Air and boat ground velocities | Apparent-wind vector, speed, signed AWA |
| 8. Evaluate sails | Apparent wind, areas, coefficient data | Individual and total sail forces; table validity |
| 9. Evaluate lateral hull forces | \(u,v,\rho_w,T_i\) | Individual \(Y_{v,i},Y_i\); small-leeway check |
| 10. Evaluate friction | \(u,\rho_w,\nu_w,L_i,S_i\) | Individual \(Re_i,C_{F,i},R_{F,i}\); Reynolds checks |
| 11. Sum forces | Sail and hull vectors | Physical residual \(F_x,F_y\) |
| 12. Return diagnostics | All intermediate results | Residual, validity, provenance, numerical flags |

The shared velocity stage supplies both force models. Neither force model should independently reconstruct navigation velocities.

Compact pseudocode:

```text
evaluate_trial(V, heading, inputs):
    validate inputs and trial

    water_EN, ground_EN, CTW = calculate_target_velocities(...)
    check navigation progress

    shared = derive boat-frame velocities, leeway and apparent wind
    check shared-state model domain

    aero = calculate sail forces(shared, sails, air density)
    hydro = calculate hull forces(shared, hull geometry, water properties)

    residual = aero.force + hydro.force
    return residual, shared, component forces, validity
```

```mermaid
flowchart TD
    A[Waypoint and environmental inputs] --> K[Shared velocity calculation]
    S[Trial speed V and heading ψ] --> K
    K --> W[Apparent wind]
    K --> H[Forward and starboard water-relative speeds]
    C[Sail areas and coefficient tables] --> AF[Aerodynamic forces]
    W --> AF
    G[Prepared vaka and ama geometry] --> HF[Hull forces]
    H --> HF
    AF --> R[Fx and Fy residuals]
    HF --> R
    R --> N[Numerical solver]
    N --> S
    R --> D[Diagnostics and validity checks]
```

## 8. Numerical solver

Use bounded nonlinear least squares to solve the two force residuals. The proposed library method is `scipy.optimize.least_squares(method="trf", loss="linear")`. It supports bounds and numerical Jacobians. It minimizes residual size; termination alone does not establish a force-balance root. [SciPy `least_squares` documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html).

### Diagnostic deferral decision — 19 October 2026

Proceed with M11 numerical solver development using synthetic residuals before implementing the proposed on-demand validity diagnostic helper. The helper and its tests remain unmerged and the reporting requirement remains open; this is a sequencing deferral, not completion or removal of the requirement.

Defer the associated Reynolds-number refactor as well. When diagnostics are implemented, use one shared Reynolds helper or return Reynolds number and friction coefficient from hydrodynamics, rather than duplicating the friction implementation's formula in a reporting function.

Keep the existing finite-value, reverse-motion and exact-singularity safeguards. A numerically converged candidate is not automatically physically credible. Before accepting RP2-model solutions in M12, define and enforce the navigation/model domain and explicitly address the known artificial resistance spike near `Re = 100`. No new Reynolds cutoff, leeway limit or low-speed law is selected by this decision. The diagnostic helper can then inspect candidates without pretending that unknown applicability limits have been established.

Coefficient provenance remains on the sail configuration and is to be recorded once in the eventual top-level run result, not propagated unchanged through every residual evaluation. The provenance record identifies the original file; mutable in-memory table edits require updated/derived provenance. Final-result provenance integration is still pending.

### Initial state

A navigation-valid starting speed is:

\[
V_0=
\max\left(
1.0\ {\rm m/s},
\sqrt{C_\perp^2+\max(0,-C_\parallel)^2}+\epsilon_V
\right)
\]

Then:

\[
CTW_0=\chi+\sin^{-1}(-C_\perp/V_0)
\]

\[
\psi_0=CTW_0
\]

The initial leeway is consequently zero. This is a starting guess, not a physical prediction.

Check \(V_0\) against the upper speed bound. If initialization exceeds it, report the navigation/domain conflict.

### Bounds and admissibility

The exact navigation conditions on the selected branch are \(V\ge|C_\perp|\) and \(\sqrt{V^2-C_\perp^2}+C_\parallel>0\).

For numerical robustness in the regular positive-speed solver, use the stricter sufficient bound:

\[
V>
\sqrt{C_\perp^2+\max(0,-C_\parallel)^2}
\]

Using that threshold plus a positive margin gives a practical navigation lower bound. This deliberately excludes the inverse-sine boundary, even though at \(V=|C_\perp|\) a positive following current can still produce ground progress. It is a solver-domain choice, not a stricter physical condition imposed by the velocity helper.

Independently check positive along-track ground speed on every accepted final result. Returning a negative-progress candidate from the helper does not make it an admissible voyage solution.

Also require:

- A documented upper speed bound.
- Forward motion and supported leeway.
- Supported coefficient angles.
- Valid friction Reynolds numbers.

Simple rectangular bounds on \(V,\psi\) do not automatically enforce every state-dependent constraint. Before building the solver, choose an admissible-domain strategy.

One option is to divide speed into intervals and derive local heading bounds from the CTW range. For \(|CTW-\psi|\le\beta_{\max}\), a box valid throughout an interval has:

\[
CTW_{\max}-\beta_{\max}
\le\psi\le
CTW_{\min}+\beta_{\max}
\]

If this interval is empty, subdivide the speed range further.

This historical box strategy retains physical speed and absolute heading as unknowns. The implemented wrapper instead bounds STW and CTW-relative heading offset. Unsupported states must not be represented by artificial zero residuals.

### Residual and variable scaling

Use a fixed positive force scale during each solve:

\[
\tilde{\mathbf r}=\frac{\mathbf r}{F_s}
\]

Keep the physical residual in newtons for reporting. State-dependent normalization can change the optimization objective.

Supply characteristic variable scales, provisionally around \(1\ {\rm m/s}\) for speed and \(0.1\ {\rm rad}\) for heading. These are numerical choices to test, not physical model parameters.

### Jacobian

The Jacobian is:

\[
J=
\begin{bmatrix}
\partial F_x/\partial V&\partial F_x/\partial\psi\\
\partial F_y/\partial V&\partial F_y/\partial\psi
\end{bmatrix}
\]

Finite differences evaluate the complete residual function:

\[
\frac{\partial\mathbf r}{\partial V}
\approx
\frac{\mathbf r(V+h_V,\psi)-\mathbf r(V-h_V,\psi)}
{2h_V}
\]

and similarly for heading.

Start with library numerical differentiation. SciPy’s `diff_step` is relative, so it is not a direct specification of an absolute perturbation in m/s or radians.

For derivative diagnostics, earlier provisional steps remain useful:

\[
h_V=\max(0.001\ {\rm m/s},10^{-3}V),
\qquad h_\psi=0.001\ {\rm rad}
\]

Use one-sided differences at bounds and compare with half-sized steps.

Keep heading unwrapped locally. Coefficient interpolation knots and the wind-angle seam require special attention because they can make derivatives nonsmooth.

### Convergence and multiple roots

The earlier numerical force criterion can be retained provisionally:

\[
F_{\rm ref}=
\max(\|\mathbf F_{\rm aero}\|+\|\mathbf F_{\rm hydro}\|,\;100\ {\rm N})
\]

\[
F_{\rm tol}=\max(1\ {\rm N},10^{-3}F_{\rm ref})
\]

Require:

\[
|F_x|\le F_{\rm tol},
\qquad |F_y|\le F_{\rm tol}
\]

These tolerances describe numerical convergence only.

Small state changes can be recorded as secondary diagnostics:

\[
|\Delta V|<0.001\ {\rm m/s},
\qquad
|\Delta\psi|<10^{-4}\ {\rm rad}
\]

Stagnation with a substantial force residual is failure. A root satisfying the residual criterion should not be rejected solely because a particular step-history diagnostic is unavailable.

Run several admissible starting speeds and headings on both sides of CTW. Cluster repeated roots. Report distinct solutions; choosing the fastest admissible root does not establish dynamic stability or a globally optimal sailing state.

### Zero speed and failure handling

The velocity helper supports \(V=0\), but the positive-progress solver normally operates above its navigation lower bound. A zero-water-speed current-carried equilibrium needs separate handling because CTW/leeway are undefined and low-speed force applicability is problematic. Do not silently replace zero with a tiny positive speed.

Keep three separate assessments:

| Assessment | Question |
|---|---|
| Navigation feasibility | Can the velocity construction cancel cross-current and make progress? |
| Model validity | Is the resulting state supported by the selected approximations? |
| Numerical convergence | Were the force residuals reduced sufficiently? |

Use `SOLVER_FAILED` for unsuccessful numerical searches. Reserve `DIRECT_INFEASIBLE` for a demonstrated obstruction within stated bounds; attach the evidence. Otherwise say that no valid solution was found.

Any `DIRECT_FEASIBLE` status must explicitly mean **feasible within this partial model and selected CTW branch**.

## 9. Leg and voyage orchestration

### Constant-condition segment engine — M13 checkpoint

**Exploratory-use policy approved on 20 October 2026:** begin incremental M13
implementation while M12's physical applicability, broader root coverage and
additional coefficient scenarios remain open. Numerically balanced,
positive-progress results may support explicitly labelled conditional travel
times, but are not physically accepted RP2 predictions, navigational-feasibility
verdicts or safety guarantees. No arbitrary validity cutoff or invented
coefficient dataset is introduced. This does not declare M12 or V1 complete;
the earlier physical-acceptance requirements still apply to stronger claims.

First implement the reusable constant-condition direct-leg calculation:

1. Validate positions and configuration.
2. Check whether the waypoint has already been reached.
3. Calculate distance and target direction.
4. Load prepared geometry and coefficient data.
5. Solve admissible equilibria.
6. Verify force residuals and velocity alignment.
7. Calculate conditional travel time.
8. Return the result with component forces and assumptions.

A result should include:

- Model and coefficient dataset identifiers.
- Load case and geometry provenance.
- Numerical status and validity status.
- Heading, CTW, leeway, STW, SOG, and COG.
- Cross-track velocity and along-track progress.
- Individual sail and hull contributions.
- Residuals and evaluation counts.
- Conditional travel time.
- Omitted-physics description.

This engine is an intermediate V1 deliverable. The required journey layer reuses it without changing the force equations.

### Required segmented journey — M14–M17

1. Validate the ordered waypoints, departure time, fixed boat configuration, segmentation settings, and environmental-data coverage.
2. Prepare/load the hull geometry and coefficient datasets once for the run; do not regenerate CAD inside segment solves.
3. Subdivide each direct waypoint leg, preserving exact endpoints and original leg identifiers. Handle coincident/already-reached points without an undefined bearing or spurious travel time.
4. Start the voyage clock at the supplied departure time. At each segment start, sample environmental conditions at that position and predicted time, and validate the provider's values and coverage.
5. Freeze those conditions throughout the segment's equilibrium search. Seed from the previous solved STW and heading when compatible with the new bounds; otherwise use the documented current-aware initialization. Recalculate CTW and all forces rather than reusing the old direction or force values.
6. Solve and verify an admissible equilibrium: force residuals, model domain, negligible cross-track ground velocity, and positive along-track ground progress. Use the established multiple-start/alternative-root checks when appropriate.
7. Calculate travel time from segment distance and along-track ground speed. If a chosen duration/refinement policy requires smaller segments, subdivide and re-solve before accepting the time increment; bound refinement rather than retrying indefinitely.
8. Advance the clock and accept the segment endpoint under the maintained-track assumption. Record the result, conditions, provenance, warnings, and predicted arrival time.
9. Repeat through all sub-points and original waypoints. Later conditions use the newly predicted times, not the original departure time or a preassigned timetable.
10. Stop at the first unresolved segment in the baseline workflow. Return completed results and the precise numerical, model-domain, navigation, or missing-data cause. Do not manufacture waiting, motor assistance, alternate routes, or a complete ETA.

For an accepted segment \(k\), with distance in metres and ground speed in m/s:

\[
\Delta t_k=\frac{d_k}{G_{\parallel,k}},\qquad
t_{k+1}=t_k+\Delta t_k
\]

For a completely resolved voyage:

\[
\Delta t_{\rm voyage}
=\sum_k\frac{d_k}{G_{\parallel,k}}
\]

Travel times are in seconds. A following segment's environmental lookup uses \(t_{k+1}\), so a changed earlier ETA can change all subsequent results. This time advancement does not integrate acceleration or preserve an actual arriving ground-relative velocity.

Return per-segment and per-original-waypoint timelines, route completion/model status, conditional total elapsed time and final arrival time only when complete, and the first unresolved segment when incomplete. Store the sampled weather/current, source identifiers, solver diagnostics, and coefficient scenario with every result.

An unresolved segment prevents a complete voyage ETA; numerical failure is not automatically physical infeasibility. Missing forecast coverage, a coefficient-domain violation, and demonstrated navigation obstruction must remain distinguishable.

### Continuity and segment resolution

Previous STW and heading are useful warm starts, not physical constraints. Map heading to a nearby unwrapped equivalent and check the new bounds before using it. With similar target directions and conditions, unexplained large solution changes should trigger investigation of convergence, table endpoints, alternative roots, and model limits. Document a deterministic root-selection policy and any warning thresholds; do not hard-limit speed changes without an acceleration model.

The quasi-steady approximation omits departure, manoeuvre, and speed-settling delays. Sailor course adjustment is assumed, not dynamically verified. A chain of valid equilibria is not proof that the real boat can transition between them without delay.

Repeat the journey with reduced segment lengths, restarting from the same departure time and dataset revisions. Compare waypoint arrival times, final ETA, model statuses, and condition samples. Smaller segments improve environmental sampling but do not restore omitted transient physics. Document the acceptance tolerance and flag unresolved segmentation sensitivity.

These journey tasks must follow the constant-condition engine during implementation, but must be completed before V1 is declared finished.

## 10. Python architecture and incremental development

Use the existing `src/voyage_simulation/` package. Avoid replacing it with the earlier proposed `src/voyage/` hierarchy.

A small initial structure is sufficient:

```text
src/voyage_simulation/
    vector.py          existing coordinate utilities
    inputs.py          existing input dataclasses
    velocity.py        shared velocity calculations
    coefficients.py    planned coefficient loading/interpolation
    aerodynamic.py     planned sail forces
    hydrodynamic.py     planned lateral force and skin friction
    equilibrium.py     planned residual evaluation and solver
    environment.py     planned position/time-indexed environmental lookup
    voyage.py          shared single-/multi-leg orchestration and result records
    README.md
    tests/
```

Keep FreeCAD-dependent geometry preparation in the CAD/design environment. Numerical force evaluations should consume prepared metre-based geometry in normal Python.

Module-layout decision approved on 20 October 2026: keep single-leg and multi-leg
orchestration together in `voyage.py` initially, rather than creating a separate
`leg.py`. The result record is implemented there; orchestration functions remain
to be added incrementally. Existing numerical helpers stay in `simulation.py`
and `equilibrium.py`; the runner's attempt-tuple return contract is unchanged.

Small proposed interfaces are:

```python
calculate_target_velocities(current, target_COG, boat_water_speed)

calculate_velocity_state(
    current, air_ground_velocity, target_COG, boat_water_speed, heading
)

lookup_sail_coefficients(sail, apparent_wind_angle)

calculate_aerodynamic_force(velocity_state, sails, air_density)

calculate_linear_lateral_force(u, v, draft, water_density)

calculate_skin_friction(
    u, submerged_length, wetted_surface_area, water_density, viscosity
)

calculate_hull_force(velocity_state, boat, environment)

evaluate_force_residual(speed, heading, inputs)

solve_equilibrium(inputs, solver_settings, initial_guess=None)

simulate_leg(navigation, environment, boat, solver_settings)

subdivide_route(waypoints, segmentation_settings)

environment_at(latitude, longitude, timestamp)

simulate_voyage(
    waypoints, departure_time, environment_provider, boat,
    solver_settings, segmentation_settings
)
```

These are interface sketches, not implementation.

Retain `ENUVector` and `BoatVector` as `NamedTuple`s. Retain the input dataclasses. Add a compact immutable velocity result when several consumers need the same state, and a result record when forces require diagnostics. A class for every individual formula is unnecessary.

### Incremental milestones

| Milestone | Work | Checkpoint |
|---|---|---|
| 0 | Repair velocity package import | Package import succeeds |
| 1 | Complete `calculate_target_velocities()` | Focused velocity tests pass |
| 2 | Validate existing input helpers | Navigation, environment, reefing, and invalid-input tests pass |
| 3 | Add shared boat-frame/apparent-wind state | Hand-calculated velocity cases pass |
| 4 | Define coefficient dataset contract | Knots, units, pairing, signs, and endpoint policy are documented |
| 5 | Implement coefficient interpolation | Known values and domain rejection pass |
| 6 | Implement sail forces | Direction and independent force examples pass |
| 7 | Implement lateral hull force using artificial geometry | Numeric and dissipative checks pass |
| 8 | Implement friction using artificial geometry | Reynolds/coefficient/resistance checks pass |
| 9 | Prepare RP2 upright geometry | Draft, length, and wetted-area extraction independently checked |
| 10 | Combine force residuals | Component sums and diagnostics are traceable |
| 11 | Add solver using synthetic force fixtures | Known roots, multiple roots, and no-root cases handled |
| 12 | Solve the provisional physical equations | Residuals, domain validity, and starting-point sensitivity recorded |
| 13 | Add constant-condition direct-leg result | ETA/status handling verified; intermediate V1 checkpoint |
| 14 | Add voyage inputs and route subdivision | Endpoints, leg identifiers, aware departure time, and segmentation verified |
| 15 | Add position/time-dependent environmental lookup | Known queries/interpolation, units, provenance, and missing-coverage handling verified |
| 16 | Add sequential journey orchestration | Correct arrival-time dependency, warm starts, waypoint timeline, and incomplete-route handling verified |
| 17 | Verify and expose the complete voyage workflow | End-to-end cases, segmentation sensitivity, scenario timelines, and reproducible JSON/CLI output verified |

**All milestones 0–17 belong to V1.** A live forecast API and dynamic acceleration integration are not prerequisites; a validated supplied-data lookup and the complete quasi-steady journey workflow are.

Force functions can be verified using artificial geometry before RP2 geometry preparation is complete. Those fixtures must not become assumed RP2 data.

The current process log should record the vector foundation as verified and the velocity function as incomplete.

## 11. Verification, validation and uncertainty

### Mathematical and unit verification

Use independent cases that test meaning, not only repeat the implementation.

| Calculation | Independent checkpoint |
|---|---|
| Cardinal directions | North maps to \((0,M)\), east to \((M,0)\) |
| Frame transformation | Earth north becomes portward for an east-facing boat |
| No current | Water-relative and ground-relative velocities coincide |
| Following current | CTW unchanged; progress increases |
| Adverse along-track current | CTW unchanged; helper returns zero- or negative-progress candidates without a progress-related error |
| Cross-current | Water-relative lateral projection exactly cancels current |
| Zero water speed | With negligible cross-current, CTW is `None` and ground velocity equals current, including following, stationary, and opposing-current cases |
| Solver progress acceptance | Zero- and negative-progress candidates are not accepted for a finite-ETA direct leg |
| Apparent wind | Boat and air sharing the same ground velocity give zero apparent wind |
| Sail direction | Wind from starboard produces portward side force in a simple upwind case |
| Hull lateral force | Reversing \(v\) reverses force; \(Yv\le0\) |
| Friction | Zero speed handled before logarithm; dry hull skipped |

The handoff’s navigation checkpoint is independently confirmed:

\[
\chi=30^\circ,\quad
\mathbf c^e=(0.6,0.2)\ {\rm m/s},\quad V=1\ {\rm m/s}
\]

\[
CTW=5.189701^\circ
\]

\[
\mathbf w^e=(0.090454,0.995901)\ {\rm m/s}
\]

\[
\mathbf g^e=(0.690454,1.195901)\ {\rm m/s}
\]

\[
COG=30^\circ,\qquad SOG=1.380907\ {\rm m/s}
\]

For artificial lateral-force geometry:

\[
\rho_w=1025\ {\rm kg/m^3},\quad
u=1\ {\rm m/s},\quad v=0.1\ {\rm m/s},\quad
T_{\rm vaka}=0.3\ {\rm m},\quad T_{\rm ama}=0.2\ {\rm m}
\]

the expected combined force is:

\[
Y_{\rm hulls}=-20.930861\ {\rm N}
\]

For artificial friction geometry:

\[
u=1\ {\rm m/s},\quad L=10\ {\rm m},\quad S=20\ {\rm m^2},\quad
\nu_w=10^{-6}\ {\rm m^2/s},\quad\rho_w=1025\ {\rm kg/m^3}
\]

the expected values are:

\[
Re=10^7,\qquad C_F=0.003,\qquad R_F=30.75\ {\rm N}
\]

These are equation checks, not RP2 predictions.

For geometry extraction, test simple boxes or cylinders first. Check that an artificial waterline cap does not enter wetted area, and compare CAD extraction with analytic areas and lengths.

### Numerical verification

Synthetic residuals should include:

- A unique known root.
- Multiple known roots.
- A minimum with nonzero residual.
- A root near a bound.
- Poorly conditioned or rank-deficient cases.

For example:

\[
F_x=k_\psi(\psi-\psi_*),
\qquad
F_y=k_V(V-V_*)
\]

has a known root \((V_*,\psi_*)\). This fixture checks solver plumbing; it contains no RP2 physics. Here \(k_\psi\) has units N/rad and \(k_V\) has units N/(m/s).

### Required voyage-workflow verification

Use artificial, clearly labelled performance fixtures and deterministic environmental providers for independent tests; do not treat them as RP2 predictions.

- Constant conditions: a unique admissible solution gives consistent total travel time for an unsplit leg and its subdivisions within the documented numerical/geographic tolerance.
- Route geometry: generated endpoints match original waypoints, distances are accounted for once, bearings are recalculated, and coincident points do not create invalid solves.
- Time-varying conditions: verify the exact position/time requested at each segment start against independently calculated expected arrival times.
- Temporal dependency: change an earlier segment's travel time and confirm that later queries use the changed arrival times and can encounter different conditions.
- Environmental failure: missing spatial/time coverage or invalid values produce an incomplete assessment and preserve the valid prefix, without silent extrapolation.
- Solver/model failure: zero progress, unsupported states, or unresolved roots do not produce a complete ETA or get relabelled as demonstrated physical infeasibility.
- Continuity: warm-started and independent-start solves are compared; heading wrapping does not create a false large jump; alternative roots and unexplained changes are reported.
- Resolution: rerun with smaller segments from the same departure time and data revisions; record changes in arrival times and statuses rather than assuming any chosen spacing is sufficient.
- Scenarios: each coefficient scenario advances its own clock and samples conditions at its own predicted times.
- Interface: an end-to-end supplied-data run exposes segment results, waypoint arrivals, complete/incomplete status, metadata, and reproducible inputs in the JSON/CLI output.

This verifies the voyage workflow and its assumptions; it does not validate the real boat or its speed-transition behaviour.

### Physical validation

Before the boat exists, verify code, geometry extraction, dimensional consistency, source adaptation, and numerical behaviour. Comparing with another simulation or reproducing a paper is useful cross-checking, but does not validate RP2.

Later measurements should include:

- Loaded mass and static drafts.
- GPS position and ground-relative velocity.
- True-north heading.
- Boat water-relative velocity or sufficiently informative water-speed/leeway measurements.
- Independent current information.
- Apparent wind with known sensor orientation and height.
- Sail configuration and reefing.
- Heel and pitch, to test upright assumptions.
- Calm-water resistance measurements or suitable towing data.

GPS and heading alone cannot separate water-relative leeway from current.

Use one dataset for calibration and separate runs for validation. Record uncertainty in the measurements themselves.

### Reporting uncertainty

Report variations as **assumption sensitivity**, not statistical confidence intervals.

For example:

> “With these two provisional coefficient datasets and the same partial hull model, the calculation returned these two speeds and travel times.”

A range between scenarios does not prove that RP2’s actual performance lies inside it. If one scenario produces no admissible solution, preserve that outcome rather than manufacturing an ETA endpoint.

For voyages, run the full journey separately for each scenario from the same departure time. Each scenario's own predicted arrival times determine its later condition samples. Do not combine per-segment minima/maxima from incompatible timelines into an invented voyage bound.

Do not introduce form factors, wave resistance, or adjustable lateral-force multipliers merely to create a wider V1 uncertainty band.

## 12. Engineering decision log

Each entry should eventually include its date, code revision, source revision, and associated test or experiment.

| Question | Alternatives | Selected approach and reason | Evidence | Consequences | Revisit when |
|---|---|---|---|---|---|
| What fidelity is achievable now? | CFD, time-domain dynamics, reduced equilibrium | Reduced steady-state model; manageable with available geometry and coding skills | Current data availability; equilibrium formulation | No transient or full resistance prediction | Better data or new project requirements exist |
| What completes V1? | One constant-condition leg; full supplied-route assessment | 2026-10-11: required waypoint chains, subdivision, position/time-dependent conditions, and a conditional arrival timeline; single-leg engine is only a checkpoint | User's voyage-plan assessment goal and dependency of later conditions on earlier ETAs | M14–M17 are required V1 milestones; live API integration remains optional | Voyage requirements change |
| How is the previous segment respected? | Integrate actual arrival velocity; use previous equilibrium as a numerical seed/reference | 2026-10-11: retain previous STW/heading for bounded warm starts and continuity diagnostics; re-solve the new equilibrium and all forces | Quasi-steady operating assumption; sailor course maintenance is assumed | No momentum or settling-time prediction; unexplained jumps need investigation, not arbitrary speed caps | Transition dynamics become a requirement or measurements show the approximation is inadequate |
| Which frames should be used? | Conventional nautical frames, existing RP2 frames | Retain RP2 starboard/forward/up and Earth EN; avoids repeated geometry conversion | Existing vector code and CAD conventions | Paper formulas require explicit adaptation | Repository conventions change |
| What should the solver vary? | \(V,\beta\); nested heading search; \(V,\psi\) | \(V,\psi\), with cross-track cancellation imposed algebraically and positive progress checked by the solver | Cross-current derivation | Restricted CTW branch; derived leeway | Indirect routing or other branches are needed |
| Which CTW branch? | Principal branch, both branches | Principal branch; non-negative water-relative target component | Velocity decomposition | Some current-assisted states excluded | Demonstrated use cases require them |
| Who enforces positive ground progress? | Reject negative progress in the velocity helper; return candidates and assess them in the voyage solver | 2026-10-11: helper returns zero- and negative-progress candidates; solver owns positive-progress bounds and final acceptance | Ground velocity equals water-relative velocity plus current; a valid velocity calculation can fail a voyage requirement | Existing return shape and CTW branch unchanged; helper tests must expect returned adverse-current states, not progress-related errors | The helper's purpose or voyage requirements change |
| How are sail coefficients obtained? | Measured polars, explicit aero solver, literature proxy | AWA-indexed provisional tables; separates data from force calculation | Coefficient source and present lack of RP2 measurements | Trim and twin-sail response unvalidated | Sail experiments or credible aero analysis exist |
| How is drag interpreted? | Complete source aero model, direct table proxy | Direct provisional proxy in V1 | Source distinguishes tabulated and additional drag | Missing aero drag contributions | A better documented coefficient model is available |
| How are lateral hull forces obtained? | CFD, nonlinear cross-flow, provisional derivative | Linear derivative applied per hull | MATEC Equation 56 plus Taylor expansion | Small-leeway and zero-baseline assumptions | Measurements contradict the model |
| What forward resistance is included? | Full resistance model, friction only | ITTC skin friction only; explicit current scope | Friction correlation | Performance prediction remains partial | Resistance data or authorized higher fidelity exists |
| What geometry defines the hull inputs? | Nominal dimensions, upright immersed CAD geometry | External immersed body at one documented waterline | Existing input schema; geometry definitions | Requires correct load case and extraction | Heel/pitch or dynamic immersion are introduced |
| Which numerical solver? | Manual Newton, unconstrained roots, bounded least squares | Bounded trust-region least squares | Available bounded solver behaviour | Local search may miss roots | Verification exposes unresolved numerical failures |
| How should code be organized? | Monolithic script, extensive class framework, small modules | Existing package with pure calculation functions and useful records | Current code structure | Clear dependencies without major restructuring | Module size or duplicated responsibilities justify change |
| How is model credibility communicated? | Single ETA, scenario range, explicit evidence/status | Conditional outputs with convergence, validity, and assumption sensitivity | Missing RP2 validation | More qualified result interpretation | Independent validation supports stronger claims |

The log should explain why each choice was reasonable with the information available—not claim that the chosen approximation is generally superior.

## 13. Final-report mapping

| Report section | Material to include | Supporting evidence |
|---|---|---|
| Objectives and requirements | Supplied-voyage assessment, constant-condition engine, intended users, and V1 completion criteria | Requirements table and explicit scope |
| Existing system | Parametric CAD, load cases, current code | Repository revision and architecture figure |
| Coordinate and navigation model | Frames, heading/CTW/COG/leeway, current correction | Coordinate diagram, velocity triangle, analytic cases |
| Aerodynamic development | Apparent wind, coefficient interpretation, force directions | Source equation table, coefficient plots, sign tests |
| Hydrodynamic development | Draft/length/wetted-area definitions, linear side force, friction | CAD waterline figures, source adaptations, artificial-geometry tests |
| Numerical method | Unknowns, bounds, scaling, Jacobian, convergence | Residual-versus-iteration plots and multiple-start experiments |
| Implementation | Modules, interfaces, data flow | Dependency diagram and verified-progress table |
| Verification | Independent force/solver cases and position/time-dependent journey fixtures | Test results, expected/calculated comparison tables, and segmentation comparisons |
| Model results | Selected provisional equilibria, waypoint arrival timelines, and unresolved-segment reports | Complete reproducible inputs, environmental query records, and component-force breakdowns |
| Uncertainty and limitations | Parameter sensitivity and omitted physics | Scenario comparisons and validity flags |
| Engineering decisions | Alternatives and reasons for choices | Decision log tied to evidence |
| Future validation and work | Required measurements and model extensions | Calibration/validation plan |

During development, record:

- Code revision and dependency versions.
- Exact inputs and units for every reported run.
- Load-case identifier, mass basis, and waterline preparation method.
- Geometry extraction settings and placement conventions.
- Coefficient source, transcription, signs, reference area, and adapter changes.
- Solver bounds, starting guesses, scaling, and tolerances.
- Raw force residuals and individual contributions.
- Successful and unsuccessful solver runs.
- Ordered route, departure time, segmentation settings, and environmental-data coverage/revisions.
- Per-segment condition queries and predicted times, original-waypoint arrivals, continuity warnings, and incomplete-route causes.
- Independent expected results for tests.
- Every change to a modelling assumption and its reason.

The current buoyancy artifact cannot simply provide the V1 sailing geometry. It represents beaching and includes nonzero roll and pitch; it also does not provide the required wetted surfaces or submerged lengths. The existing [buoyancy artifact](../../artifact/rp2.beaching.buoyancy.json) and [stability documentation](../../docs/stability_rp2.md) establish that distinction.

## Unresolved decisions affecting implementation

1. **Sailing snapshot provenance:** closehaul is selected for initial preparation and the user has verified the mass/component breakdown; confirm the intended FCStd/parameter/loading snapshot and its constrained waterline before accepting the resulting geometry.
2. **Geometry preparation:** worker/export code exists, but external hull identification, placements and independent \(T_i,L_i,S_i\) verification remain open. The old 13.5 m vaka extent was superseded by the later initial-snapshot checkpoint (approximately 9.0 m vaka and 9.3 m ama). Broader geometry audits remain open; do not treat the old value as an outstanding reimplementation task.
3. **Coefficient applicability/provenance:** ORC 2026 paired low tables, the adapted dataset and interpolation are implemented. Reference-area compatibility and tanja/twin-rig applicability remain provisional; do not restart the already selected dataset contract.
4. **Endpoint documentation:** zero lift at exactly 180° is already the selected adaptation and signed interior lift is supported. The handover cleanup clarifies the JSON rationale without changing coefficients or the sail-side convention.
5. **Validity policy:** small-leeway limit and Reynolds-number applicability. ITTC is provisionally retained for positive forward speeds; low-speed sensitivity/refinement review remains deferred and kept in view, without claiming validated low-Reynolds accuracy.
6. **Numerical settings:** speed bounds, navigation margin, force scaling, and tolerances.
7. **Admissible solver domains:** the implemented STW/heading-offset parameterisation handles navigation bounds; justified physical operating limits remain unresolved.
8. **Degenerate states:** arrival-first and the equal-air/current zero-STW special case are implemented in `simulate_leg()`; general stationary equilibrium and transient motion are not.
9. **Results:** multiple-root selection and wording of model feasibility.
10. **Voyage segmentation:** spacing, optional duration cap, bounded refinement, and the ETA/status sensitivity acceptance policy.
11. **Environmental provider:** supplied-data format, timestamp normalization, interpolation, coverage, and provenance.
12. **Continuity:** warm-start adaptation, deterministic root selection, and documented warning thresholds for unexplained changes.

These choices need resolution before their respective milestones. The provisional ITTC low-speed decision above permits development to continue while its sensitivity/refinement review remains open; mathematical singularities and nonfinite calculations still require explicit handling. The implementation table above remains the dated 2026-10-10 baseline; use [TODO.md](TODO.md) for current implementation and deferred-verification status.

**Handover boundary:** M11 and the later fixed-condition leg/voyage workflow are implemented. M13 formal reproducibility/reporting closeout remains paused; no further development is assigned to the original student. A successor should choose priorities from the remaining-work inventory in `HANDOVER.md`, retaining the open physical-applicability issues and deferred checks. Do not restart completed solver/navigation work or infer completion of forecast-aware V1 from the successful synthetic voyage.
