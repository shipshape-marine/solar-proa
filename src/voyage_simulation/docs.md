# Voyage simulation: data records and solver flow

Recorded: 2026-10-12.

This document explains where the velocity fields are used and how the
dataclasses fit into the planned V1 solver and voyage workflow. The modelling
equations, assumptions and sources are documented in [plan.md](plan.md).

## Implementation status

The implementation baseline `073c532` contains inputs, shared velocity calculation,
sail/hull forces, bounded numerical equilibrium, direct-leg orchestration,
great-circle subdivision, JSON loading and a sequential voyage loop. The
numerical solver varies STW and `heading_offset`; `simulation.py` reconstructs
absolute heading as `CTW(STW) + heading_offset` before evaluating forces.

| Responsibility | Current implementation |
| --- | --- |
| Shared candidate velocities | `velocity.calculate_velocity_state()` |
| Physical residual | `simulation.evaluate_force_residual()` |
| Generic bounded numerical solve | `equilibrium.solve_equilibrium()` |
| Candidate attempts/grouping/selection | `simulation.py` |
| One constant-condition calculation | `voyage.simulate_leg()` and `LegResult` |
| Route subdivision | `voyage.build_voyage_segments()` and `VoyageSegment` |
| JSON input | `voyage_inputs.load_voyage_inputs()` |
| Sequential complete/partial journey | `voyage.simulate_voyage()` and `VoyageResult` |

The conceptual walkthrough in sections 1–5 records the intended design. Its
position/time condition queries and previous-solution warm starts remain
unimplemented. The current loader repeats one environment per original leg;
the loop advances UTC time without looking up new conditions. Consult the
code for exact signatures and [README.md](README.md) for runnable entry points.
Section 6 preserves the force-model source audit. Model validity is not assessed,
and M13 formal reporting/provenance closeout remains paused.

## Coordinate and naming conventions

- Earth/navigation vectors use local East-North-Up axes. The present horizontal
  model stores east and north components in `ENUVector`.
- Boat vectors use starboard/forward axes in `BoatVector`: +x is starboard,
  +y is forward, and +z is up.
- Velocity components and speeds are in m/s; internal angles are in radians.
- Heading and course through water (CTW) are clockwise from north.
- Apparent-wind angle is a signed FROM angle relative to the bow. Positive
  means wind comes from the starboard side; negative means the port side.
- Leeway is wrapped `CTW - heading`, positive toward starboard.
- Use **hull-relative water velocity** for water velocity relative to the boat.
  Existing `apparent_current` field names below are legacy API identifiers;
  they do not mean environmental current, which is water velocity relative
  to Earth.

The following vector relationships apply when all terms are expressed in the
same coordinate frame:

```text
velocity over ground = velocity through water + environmental current
apparent wind = air ground-relative velocity - velocity over ground
hull-relative water velocity = environmental current - velocity over ground
                             = -velocity through water
```

## 1. Purpose of BoatVelocityState

`BoatVelocityState` is a result container for one candidate speed through water
and heading. It does not perform calculations or represent a time-integrated
physical state. `calculate_velocity_state()` calculates its fields together,
so the aerodynamic and hydrodynamic functions receive a consistent candidate.

All ten fields are retained, including derived and redundant representations.
Some directly drive calculations; others are useful intermediate quantities or
diagnostics. Keeping them does not require separate force calculations for each
field.

The dataclass uses `frozen=True` to prevent field reassignment and
`kw_only=True` to require named arguments during construction. This makes the
similarly typed vectors easier to review. Construction itself does not validate
physical consistency; the shared calculation and its tests must establish that.

### Where the ten fields are used

| Field | Intended use in the process |
|---|---|
| `velocity_through_water_enu` | During shared-state construction, add current to obtain velocity over ground and rotate into boat axes. Retain the vector for navigation diagnostics and reporting. |
| `velocity_over_ground_enu` | During construction, subtract it from air ground-relative velocity to obtain apparent wind. Use it for SOG, along-track progress, cross-track velocity and, after accepting a solution, travel time. |
| `velocity_through_water_boat_frame` | Main velocity input to the current hull-force model. Its `forward` component supplies u and its `starboard` component supplies v for the provisional lateral hull force and forward resistance. |
| `velocity_over_ground_boat_frame` | Retain for reporting and debugging. No separate V1 force calculation needs it because apparent wind has already been calculated in the shared stage. |
| `apparent_current_velocity_boat_frame` | Describe water moving relative to the hull. Retain for diagnostics and future flow-based hydrodynamic models. The present hull equations use the opposite vector, `velocity_through_water_boat_frame`, so the two are not independent force inputs. |
| `apparent_wind_velocity_boat_frame` | Determine drag direction and the perpendicular lift direction when constructing sail-force vectors. |
| `apparent_wind_speed` | Determine aerodynamic force magnitudes through dynamic pressure: q = 0.5 * air_density * apparent_wind_speed^2. |
| `apparent_wind_angle` | Use its absolute value to look up provisional CL and CD. Preserve its sign to identify wind side when selecting lift direction. Check coefficient-table validity. |
| `course_through_water` | During construction, determine the direction of velocity through water and derive leeway. Retain for reporting. It is not another solver unknown. |
| `leeway_angle` | Check the small-leeway model domain and report predicted leeway. The current hull equations already receive the equivalent directional information through u and v. |

CTW and leeway are `None` at zero speed through water. Apparent-wind angle is
`None` at zero apparent-wind speed. These cases require explicit handling; a
missing direction must not silently become a zero-degree direction.

ETA is calculated from the **accepted along-track velocity over ground**, not
from a guessed speed through water. The target-velocity helper may return zero
or negative ground progress; the solver owns positive-progress acceptance for
a finite-ETA segment.

## 2. Dataclass creation and lifetime

| Dataclass | Created when | Main consumers |
|---|---|---|
| `SailInput` | Once per sail when preparing the voyage configuration. | Sail-area and coefficient calculations. |
| `BoatInput` | Once for the selected configuration and load case. It contains the sail inputs and fixed hull geometry. | Aerodynamic and hull-force functions throughout the voyage. |
| `NavInput` | At the start of each sub-leg, using its start and target coordinates. | Distance, target COG and arrival checks. |
| `EnvironmentInput` | From conditions sampled at the sub-leg's starting position and predicted time. | Shared velocity calculation and force functions. |
| `BoatVelocityState` | For every candidate speed and heading evaluated by the solver. | Force functions, validity checks and final result reporting. |

Reuse `BoatInput` and its `SailInput` objects when the configuration is unchanged.
Do not regenerate CAD or reload geometry for every numerical guess.

The voyage clock is managed by the voyage orchestration code. Position and time
are arguments to the environmental provider; they are not constructor fields of
the current `EnvironmentInput` class. That class contains the sampled conditions.

Separate segment/result records remain to be designed. They should retain the
accepted speed and heading, velocity state, forces, environmental provenance,
numerical/model status, travel duration and predicted arrival time. These are
not additional responsibilities of `BoatVelocityState`.

## 3. Inside one equilibrium solve

The solver varies only speed through water and heading. CTW is derived from the
target COG, current and candidate speed; leeway is derived from CTW and heading.

```text
NavInput -> distance and target COG
EnvironmentInput + BoatInput -> fixed inputs for this sub-leg

Initial guess: speed through water + heading
    -> Calculate CTW and all shared velocities
    -> Create a new BoatVelocityState
    -> Calculate sail forces and hull forces
    -> Sum forces: starboard and forward residuals
    -> Solver chooses another speed and heading
    -> Create another BoatVelocityState and recalculate everything
    -> Repeat until an acceptable equilibrium is found
```

- Force calculations read the velocity state; they do not modify it.
- Each changed speed or heading produces a new velocity state.
- One solver iteration may evaluate several candidates, including numerical
  derivative and trial-step evaluations.
- Navigation inputs, boat configuration and sampled environment remain fixed
  throughout this segment's equilibrium search.
- The voyage clock does **not** advance during numerical iterations. Force
  residuals guide numerical updates; they are not integrated as acceleration.
- Independently verify final force residuals, model limits, negligible
  cross-track ground velocity and positive along-track ground progress before
  accepting a solution. A solver termination flag alone is insufficient.

Only after accepting the equilibrium is travel time calculated and the voyage
clock advanced. An unresolved solve must preserve the completed voyage prefix
and its failure cause, without inventing a complete ETA or treating every
numerical failure as physical infeasibility.

## 4. Initial waypoint and the next two sub-waypoints

Let P0 be the initial waypoint, P1 and P2 the next two generated sub-waypoints,
and t0 the supplied departure time. The following is a process illustration,
not literal Python constructor syntax.

### At P0: solve the segment to P1

```text
P0 at departure time t0
    -> Create NavInput for P0 -> P1
    -> Sample conditions at (P0, t0)
    -> Create EnvironmentInput E0
    -> Choose an admissible initial speed/heading guess
    -> Solve, creating multiple BoatVelocityState candidates
    -> Accept solution 0
    -> Calculate travel duration dt0
    -> Arrive at P1 at t1 = t0 + dt0
```

```text
dt0 = distance(P0, P1) / accepted_along_track_ground_speed_0
```

Distance is in metres and speed in m/s, so duration is in seconds. Record the
accepted result and conditions used for the segment. Check already-reached or
coincident points before asking for an undefined target bearing.

### At P1: solve the segment to P2

```text
P1 at predicted arrival time t1
    -> Create a new NavInput for P1 -> P2
    -> Sample conditions at (P1, t1)
    -> Create EnvironmentInput E1
    -> Use solution 0's speed/heading as a numerical starting guess,
       adjusted if necessary to satisfy the new bounds
    -> Recalculate CTW, velocities and all forces
    -> Solve, creating new BoatVelocityState candidates
    -> Accept solution 1
    -> Calculate travel duration dt1
    -> Arrive at P2 at t2 = t1 + dt1
```

```text
dt1 = distance(P1, P2) / accepted_along_track_ground_speed_1
```

Reuse the fixed boat configuration, but do not reuse old velocity vectors or
forces as the new solution. The previous speed and heading are a warm start and
continuity reference, not a requirement that the new equilibrium preserve the
previous velocity. Re-solving accounts for the effects of changed speed and
heading on both apparent wind and hull forces.

### At P2

If the route continues, repeat the process for the next target, sampling
conditions at (P2, t2). If P2 is the final destination, finish and report arrival
at t2; no further equilibrium solve is needed.

### Overall dependency

```text
Conditions at P0,t0
    -> solution 0 -> travel duration -> arrival t1
    -> conditions at P1,t1
    -> solution 1 -> travel duration -> arrival t2
    -> next conditions at P2,t2, if continuing
```

Earlier travel times therefore affect the environmental conditions sampled
later and can change later solutions. Each coefficient scenario must advance
its own timeline from the same departure time.

Position and voyage time advance between accepted segments. Each segment uses
a steady-state solution and constant sampled conditions, with sailors assumed
to maintain the commanded track. Acceleration, momentum transfer, manoeuvre
time and speed-settling dynamics are omitted. Smaller segments improve
environmental sampling; they do not restore those omitted dynamics.

## 5. Provisional linear sideways hull force

Recorded: 2026-10-13.

This section records the proposed V1 lateral-force calculation, its derivation,
and the assumptions made when adapting it to RP2. It is not a claim that the
hull-force function has been implemented or that RP2 performance is validated.
The aerodynamic regression-test batch remains deferred and kept in view.

### Purpose, inputs, and output

Calculate one hull's provisional sideways force, then apply the same calculation
independently to the vaka and ama. This is only a lateral-force contribution:
it is not total hull force, forward resistance, or a rudder-force model.

| Quantity | Meaning | Units |
|---|---|---|
| `boat_water_velocity` | Boat water-relative velocity in boat coordinates, supplied as `BoatVector` | m/s |
| `u` | Its `forward` component, not the total speed-through-water magnitude | m/s |
| `v` | Its `starboard` component; positive toward starboard | m/s |
| `T_i` / `hull_draft` | Maximum immersed draft of the external hull body at the selected upright load-case waterline; excludes rudders and other appendages | m |
| `rho_w` / `water_density` | Water density | kg/m^3 |
| `Y_v,i` | Signed derivative of sideways force with respect to sideways velocity | N/(m/s) = kg/s |
| `b_i` | Nonnegative lateral damping coefficient, defined as `-Y_v,i` | kg/s |
| `Y_i` | Signed sideways force on this hull; positive toward starboard | N |

The literature symbol `Y` means sway/sideways force. In RP2's starboard/forward
coordinates, this force contributes to **F_x**, not forward **F_y**.

Use `BoatVelocityState.velocity_through_water_boat_frame`. Do not pass
`apparent_current_velocity_boat_frame`, which is the opposite, hull-relative
water-velocity vector. The force equation already supplies the opposing sign.
The environmental current is not another input to this force function: its
effect has already entered the shared velocity calculation.

### Source equation and reference-speed interpretation

The [MATEC paper by van Tonder, Engelbrecht and Versfeld (2024), Section 3.3,
Equation 56, page 18](https://www.matec-conferences.org/articles/matecconf/pdf/2024/18/matecconf_rapdasa2024_04006.pdf#page=18)
prints a negative signed derivative:

\[
Y_v=\frac{dY}{dv}=-\frac12\rho_w\pi UT^2
\]

The paper calls `U` the nominal speed. The operating-point interpretation is a
reference forward speed through water at which the linear derivative is
evaluated. Section 3.3 does not specify a procedure for selecting or updating
that reference speed. It must not be interpreted as maximum speed, ground
speed, or a measured RP2 performance value.

For the proposed RP2 calculation, replace nominal `U` with each candidate's
forward water-relative component `u`. This is an additional modelling
assumption, not a procedure explicitly established by the paper. Boat speed
remains an equilibrium-solver output.

### From a derivative to a force

Equation 56 gives a derivative, not the complete expression `Y = Y_v * v`.
Our interpretation uses a first-order expansion about zero sideways velocity,
with forward speed and immersed geometry held fixed:

\[
Y(U,v)=Y(U,0)+
\left.\frac{\partial Y}{\partial v}\right|_{u=U,v=0}v
+\text{higher-order terms}
\]

For an ideal upright, port-starboard-symmetric isolated hull with no yaw, assume
that purely forward motion gives no baseline sideways force:

\[
Y(U,0)=0
\]

Neglect the higher-order terms to obtain:

\[
Y(U,v)\approx Y_v(U)v
\]

Expanding at `v = 0` does **not** require the predicted sideways velocity to be
zero. It describes small sideways drift while the hull is moving forward;
the predicted nonzero drift can generate force that balances sail side force.

The [MIT lecture notes, Sections 3.2.2 and 4.1, Equations 52 and 58, printed
pages 16 and 18](https://ocw.mit.edu/courses/2-154-maneuvering-and-control-of-surface-and-underwater-vehicles-13-49-fall-2004/2609f8b1bdebe4566891080afe007f51_1349_notes.pdf#page=23)
support this linear hydrodynamic-derivative framework. They do not independently
establish MATEC's particular draft-based coefficient or its accuracy for RP2.
`Y_v` is a velocity derivative; it is not the added-mass-related acceleration
derivative `Y_dot_v`, whose units are kg.

MIT uses positive sideways force and velocity toward port, while MATEC uses
starboard. Reversing both axes preserves the signed derivative:

\[
Y_s=-Y_p,\quad v_s=-v_p
\quad\Longrightarrow\quad
\frac{\partial Y_s}{\partial v_s}
=\frac{\partial Y_p}{\partial v_p}
\]

The symbols therefore denote the same derivative category after reference and
axis mapping, not necessarily identical numerical values or included physical
contributions.

### Selected sign convention and the MATEC matrix concern

Define nonnegative damping for supported forward motion:

\[
b_i(u)=-Y_{v,i}(u)=\frac12\rho_w\pi uT_i^2
\]

The proposed actual force is:

\[
\boxed{Y_i=-b_i(u)v=-\frac12\rho_w\pi uT_i^2v}
\]

For `u > 0`, an immersed hull moving toward starboard (`v > 0`) receives a
portward force (`Y_i < 0`). Its isolated lateral damping power is:

\[
Y_i v=-b_i(u)v^2\le0
\]

This is a sign/dissipation check, not evidence that the coefficient magnitude
or the complete vessel model is correct.

MATEC Equation 15 uses `-D * nu_r`, Equation 18 prints `D_22 = Y_v`, and
Equation 56 prints negative `Y_v`. Taken literally, the corresponding isolated
sway term is `-Y_v * v`, rather than the force-derivative term `Y_v * v`.
This appears inconsistent. It does not establish how the authors implemented
the model in Simulink or prove that their implementation is wrong.

Do not copy that printed damping matrix into V1. Use the signed derivative once,
as `Y_i = Y_v,i * v`, or equivalently use positive damping as `Y_i = -b_i * v`.
[Fossen's marine-craft formulation](https://www.fossen.biz/html/marineCraftModel.html)
explicitly defines the linear damping contribution as the negative of the
signed force-derivative matrix, consistent with `D_22 = -Y_v`.
This supports the sign convention, not the draft-based coefficient magnitude.

At fixed `u`, this approximation is linear in `v`. Because its coefficient
changes with `u`, the product `u * v` is not a globally linear model in both
velocity components.

### Assumptions, exclusions, and unresolved validity

- Steady, approximately straight sailing with negligible yaw rate.
- Small sideways velocity relative to positive forward velocity. For forward
  motion, leeway is `atan2(v, u)`; a small absolute `v` alone is insufficient.
- Fixed upright immersed geometry: zero heel and pitch and one documented
  sailing load case and waterline.
- Zero baseline side force is assumed for each isolated hull. The complete
  asymmetric proa is not assumed port-starboard symmetric.
- Vaka and ama experience the same incident water-relative velocity; their
  forces are added without hydrodynamic interaction.
- Adapting a single-vessel derivative to each RP2 hull, and updating nominal
  speed using trial `u`, are unvalidated engineering assumptions.
- Reverse motion is unsupported. Low forward speed, large leeway, significant
  yaw, hull emergence, and strong separated flow are outside the intended
  approximation.
- At `u = 0`, the formula returns zero even when `v` is nonzero. This is an
  algebraic limitation, not a realistic sideways-drift prediction.
- Nonlinear cross-flow, rudders, appendages, and hull-interaction forces are
  omitted. This function does not calculate friction or other forward resistance.
- MATEC cites Troost (1955), reference 16, for the empirical equations. The
  original derivation and applicable geometry have not been independently
  verified here. MATEC Section 6.1 also leaves individual component-force
  validation to future work.
- No validated numerical RP2 leeway limit is available. Any adopted limit must
  be documented as an engineering assumption, not attributed to these sources.
- Basic finite-value and sign checks do not establish physical applicability.
  A solver must check model-domain validity before accepting a force-balanced
  state. Numerical convergence does not validate leeway or voyage ETA.

Keep this coefficient estimate replaceable. Tracing its original derivation or
obtaining a naval-architecture review remains an unresolved engineering task.

### Proposed Python function

The following is review-ready code, not a statement that
`hydrodynamic.py` has been created. The extended rationale belongs in this
section; the function docstring retains the essential contract and limitations.

```python
from math import isfinite, pi

from src.voyage_simulation.vector import BoatVector


def calculate_hull_lateral_force(
    boat_water_velocity: BoatVector,
    hull_draft: float,
    water_density: float,
) -> float:
    """Return one hull's provisional starboard force in newtons.

    Velocity is boat relative to water in starboard/forward axes, m/s.
    Draft is metres; water density is kg/m^3. Zero draft means dry hull.

    Uses small-leeway, upright, negligible-yaw assumptions documented
    in docs.md. Basic input checks do not enforce that physical domain.
    The zero-forward-speed result is an algebraic limitation.
    """
    forward_speed = boat_water_velocity.forward
    starboard_speed = boat_water_velocity.starboard

    for name, value in (
        ("forward_speed", forward_speed),
        ("starboard_speed", starboard_speed),
        ("hull_draft", hull_draft),
        ("water_density", water_density),
    ):
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")

    if forward_speed < 0.0:
        raise ValueError("Reverse motion is outside this hull model")

    if hull_draft < 0.0:
        raise ValueError("hull_draft must be nonnegative")

    if water_density <= 0.0:
        raise ValueError("water_density must be positive")

    if hull_draft == 0.0 or forward_speed == 0.0 or starboard_speed == 0.0:
        return 0.0

    lateral_damping = (
        0.5 * water_density * pi * forward_speed * hull_draft**2
    )

    return -lateral_damping * starboard_speed
```

### Manual numerical checkpoint

Use artificial geometry, not assumed RP2 measurements:

```python
velocity = BoatVector(starboard=0.1, forward=1.0)

vaka_force = calculate_hull_lateral_force(velocity, 0.3, 1025.0)
ama_force = calculate_hull_lateral_force(velocity, 0.2, 1025.0)

print(vaka_force)              # Approximately -14.490596 N
print(ama_force)               # Approximately -6.440265 N
print(vaka_force + ama_force)  # Approximately -20.930861 N
```

The proposed function passed in-memory manual checks for these values, sway
sign reversal, zero sway, zero draft, zero forward speed, and nonpositive
lateral damping power. These are equation/implementation checks, not saved
regression tests or physical RP2 validation. No permanent test file was added
as part of this documentation section.

## 6. Hull lateral-force model: source audit and applicability

Recorded: 2026-10-20.

This audit supplements Section 5 and records the decision to retain the current
expression as an exploratory small-leeway baseline, not an established RP2
performance model. The lateral-force function is now implemented in
[hydrodynamic.py](hydrodynamic.py); the implementation-status statements in the
earlier dated sections describe their historical checkpoints.

### Source statements, interpretation, and RP2 assumptions

| Category | Finding | Consequence for RP2 |
|---|---|---|
| Source statement | MATEC Section 3.3, Equation 56, page 18 gives `Y_v = dY/dv = -0.5 * rho_w * pi * U * T^2` and calls `U` nominal speed. | The equation supplies a damping derivative, not a complete lateral-force law over arbitrary leeway. |
| Mathematical interpretation | A first-order expansion about zero sideways velocity gives `Y approximately equals Y_v * v` when baseline side force is zero and higher-order terms are neglected. | This is a local approximation; the derivation does not justify large-sideways-velocity extrapolation. See Section 5 for the expansion. |
| RP2 assumption | Evaluate the derivative using each candidate's forward water-relative component `u`. | This speed scheduling is not a procedure demonstrated by the paper across arbitrary operating conditions. |
| RP2 assumption | Apply the derivative separately to the vaka and ama, using their selected upright drafts, and sum the forces. | This neglects hull interaction and does not establish the lateral resistance of the complete asymmetric proa. |
| Source context | MATEC models hull drag, keel forces and rudder forces separately in Sections 2.5.3-2.5.5, pages 11-14. | Using the damping term with RP2 skin friction alone is not a reproduction of the paper's complete hydrodynamic model. |

The source for the paper-specific statements is
[van Tonder, Engelbrecht and Versfeld (2024), *Towards the development of an
autonomous sailboat: modelling and simulation of a small autonomous sailboat*,
MATEC Web of Conferences 406, 04006](https://doi.org/10.1051/matecconf/202440604006).
The [publisher PDF](https://www.matec-conferences.org/articles/matecconf/pdf/2024/18/matecconf_rapdasa2024_04006.pdf)
provides the printed page and equation numbers used here.

### Forward speed versus total speed through water

Let `V` be total speed through water and `beta` the RP2 leeway angle, positive
toward starboard. For forward motion:

\[
u=V\cos\beta,\qquad v=V\sin\beta
\]

The implemented single-hull expression is therefore:

\[
Y_i=-\frac12\rho_w\pi T_i^2V^2\cos\beta\sin\beta
\]

Substituting total `V` for the coefficient's reference speed would instead give:

\[
Y_{i,\mathrm{alternative}}=-\frac12\rho_w\pi T_i^2V^2\sin\beta
\]

These expressions agree to first order near zero leeway but diverge at large
angles. Their difference is not evidence that replacing `u` with `V` corrects
the model. This audit did not establish such a correction. Retain the existing
choice as an explicit assumption; do not change it to obtain more plausible
results.

### Sign audit

The implemented force opposes sideways motion for nonnegative forward speed:

\[
Y_i v=-\frac12\rho_w\pi uT_i^2v^2\le0
\]

This algebraic check supports the force direction, not its magnitude or RP2
accuracy. As detailed in Section 5, the combination of MATEC's printed
Equations 15, 18 and 56 appears sign-inconsistent when interpreted literally.
It does not establish what was implemented in the authors' Simulink model.

[Fossen's marine-craft formulation, Kinetics and Properties](https://www.fossen.biz/html/marineCraftModel.html)
distinguishes the signed force derivatives from the damping matrix: the linear
derivative matrix enters `D` with an overall minus sign. This is consistent
with `D_22 = -Y_v` and an opposing force `Y = Y_v * v`.

**Decision:** retain the current opposing-force sign. Do not reverse it to
match the MATEC damping matrix literally.

### Geometry applicability and evidence limits

Long, shallow hull geometry motivates investigating a slender-body estimate;
it does not independently establish that this particular coefficient is
accurate. The current coefficient cannot distinguish isolated hulls with equal
draft and forward speed but different widths, sections or stern shapes.

[OE3036 hydrodynamic-derivative estimation notes, Sections 8.1-8.2](https://oe3036.mavlab.in/ch_08/ch_08_hyd_der_prediction)
present the corresponding low-aspect-ratio estimate
`Y_v' = -pi * (T/L)^2`, discuss limitations associated with viscous stern-flow
and geometry effects, and caution against transferring empirical expressions
to designs unlike those used to obtain them. This supports caution about the
approximation; it does not supply an RP2-specific correction or validity range.

Two further source-evidence limitations remain:

- MATEC cites Troost (1955), reference 16, in the discussion of these estimates.
  The listed title concerns preliminary powering of single-screw merchant
  ships. The underlying derivation was not independently verified in this
  audit. This is a traceability gap, not proof that Equation 56 is false.
- MATEC's tests concern a keel-equipped monohull's surge, yaw and roll
  responses; Section 6.1, page 25 leaves individual component-force validation
  to future work. These results do not establish RP2 bare-hull lateral forces.

No numerical RP2 leeway limit, prediction-error bound, or independently
validated RP2 operating range was established. In particular, finite forces,
small solver residuals and repeated convergence are not physical validation.

### Modelling decision and implications

- **Keep:** the implemented formula as a replaceable exploratory baseline.
- **Correct the interpretation:** describe it as a locally linear damping
  estimate adapted to RP2, not a complete or validated hull side-force model.
- **Do not automatically change:** the force sign, the coefficient's speed
  argument, or its magnitude. The audit did not establish those as coding
  errors requiring correction.
- **Do not accept large-leeway roots as performance predictions:** sideways
  velocity comparable to or greater than forward velocity contradicts the
  small-sideways-velocity approximation. A smaller angle alone does not
  establish applicability either.
- **Do not invent a validity cutoff:** a project-selected numerical search
  restriction must be labelled an engineering assumption. Failure to find a
  root within it does not prove that a waypoint is physically unreachable.
- **No replacement selected:** nonlinear cross-flow terms, different hull
  coefficients, rudders and other added physics require a separately justified,
  reviewed change. They were not introduced by this audit.

The present software can exercise the equations and support exploratory
comparisons. Its numerical roots do not yet establish reliable RP2 headings
or voyage ETAs. Insufficient modelled lateral force in a particular trial is
not evidence that the real vessel necessarily has insufficient lateral
resistance.

Run-specific inputs, roots and force-balance plots belong in
[progress_log.md](progress_log.md); they are not permanent validity limits.
