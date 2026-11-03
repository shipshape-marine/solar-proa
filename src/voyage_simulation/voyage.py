"""Leg results and the shared home for single- and multi-leg orchestration."""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from math import atan2, ceil, cos, degrees, hypot, isfinite, pi, radians, sin
from typing import Literal

from src.voyage_simulation.inputs import (
    EARTH_RADIUS,
    BoatInput,
    EnvironmentInput,
    NavInput,
)
from src.voyage_simulation.simulation import (
    EquilibriumAttempt,
    WaypointEquilibriumResult,
    select_equilibrium_candidate,
    solve_waypoint_equilibria,
)
from src.voyage_simulation.vector import ENUVector


@dataclass(frozen=True)
class LegResult:
    """One exploratory constant-condition leg result.

    Positions: (latitude, longitude), degrees.
    Distance: metres. Duration: seconds.
    Ground velocity: east/north components, m/s.
    """

    status: Literal[
        "ARRIVED", # starting position is within radius of target
        "EXPLORATORY_EQUILIBRIUM", # solution found that makes progress
        "EXPLORATORY_DRIFT", # drifting with current, on track
        "STATIONARY", # No current, no wind
        "OFF_TRACK_DRIFT", # drifting with current, not on track
        "NO_NUMERICAL_SOLUTION", # no solution found
    ]
    start_position: tuple[float, float]
    target_position: tuple[float, float]
    distance_metres: float
    duration_seconds: float | None
    ground_velocity: ENUVector | None
    attempts: tuple[EquilibriumAttempt, ...]
    selected_attempt_index: int | None
    start_time: datetime | None = None
    # Reporting snapshots populated by simulate_leg().
    # Bearing: radians clockwise from north. Velocities: m/s.
    target_bearing: float | None = None
    velocity_made_good: float | None = None
    cross_track_ground_velocity: float | None = None

    def __post_init__(self) -> None:
        if self.duration_seconds is not None:
            if (not isfinite(self.duration_seconds)or self.duration_seconds < 0.0):
                raise ValueError("duration_seconds must be finite and nonnegative.")

        if self.start_time is not None:
            if (self.start_time.tzinfo is None or self.start_time.utcoffset() is None):
                raise ValueError("start_time must be timezone-aware.")

    @property
    def model_validity(self) -> Literal["NOT_ASSESSED"]:
        """Physical applicability has not been established.

        Numerical convergence, track alignment and a calculated duration
        do not validate the provisional RP2 force model.
        """
        return "NOT_ASSESSED"

    @property
    def selected_equilibrium(self) -> WaypointEquilibriumResult | None:
        """Return the selected numerical candidate, if one exists."""
        if self.selected_attempt_index is None:
            return None

        return self.attempts[self.selected_attempt_index].result

    @property
    def heading(self) -> float | None:
        """Selected heading, unwrapped radians clockwise from true north."""
        candidate = self.selected_equilibrium
        return None if candidate is None else candidate.heading

    @property
    def course_through_water(self) -> float | None:
        """CTW in radians clockwise from north, or None if undefined."""
        candidate = self.selected_equilibrium

        if candidate is None:
            return None

        return candidate.force_evaluation.velocity_state.course_through_water

    @property
    def leeway_angle(self) -> float | None:
        """Leeway in radians, positive toward starboard, if defined."""
        candidate = self.selected_equilibrium

        if candidate is None:
            return None

        return candidate.force_evaluation.velocity_state.leeway_angle

    @property
    def speed_through_water(self) -> float | None:
        """Boat water-relative speed in m/s, if calculated."""
        candidate = self.selected_equilibrium

        if candidate is not None:
            return candidate.equilibrium_result.speed_through_water

        if self.status in (
            "EXPLORATORY_DRIFT",
            "STATIONARY",
            "OFF_TRACK_DRIFT",
        ):
            return 0.0

        return None

    @property
    def speed_over_ground(self) -> float | None:
        """Ground-relative speed in m/s, or None if unavailable."""
        if self.ground_velocity is None:
            return None

        return hypot(
            self.ground_velocity.east,
            self.ground_velocity.north,
        )

    @property
    def course_over_ground(self) -> float | None:
        """COG in radians clockwise from north.

        Undefined when ground velocity is unavailable or zero.
        """
        if self.ground_velocity is None:
            return None

        east = self.ground_velocity.east
        north = self.ground_velocity.north

        if east == 0.0 and north == 0.0:
            return None

        return atan2(east, north) % (2.0 * pi)

    @property
    def estimated_arrival_time(self) -> datetime | None:
        """Return arrival time in UTC when start and duration are known."""
        if self.start_time is None or self.duration_seconds is None:
            return None

        return (
            self.start_time.astimezone(timezone.utc)
            + timedelta(seconds=self.duration_seconds)
        )


def simulate_leg(
    boat_input: BoatInput,
    environment_input: EnvironmentInput,
    nav_input: NavInput,
    *,
    maximum_speed: float,
    speed_margin: float,
    heading_margin: float,
    start_time: datetime | None = None,
    cross_track_tolerance: float = 1e-9,
    force_scale: float = 100.0,
    force_tolerance: float = 1.0,
    max_nfev: int = 200,
    diff_step: float | None = None,
) -> LegResult:
    """Estimate one direct leg under constant environmental conditions.

    Results are exploratory. Numerical convergence does not establish
    physical applicability, navigation safety or vessel performance.

    Args:
        boat_input:
            Active sails and fixed upright hull geometry.
        environment_input:
            Constant Earth-relative air/current velocities in m/s,
            fluid densities and water kinematic viscosity.
        nav_input:
            Starting position, target position and arrival radius.
            Coordinates are degrees; arrival radius is metres.
        maximum_speed:
            Upper numerical STW search bound, m/s—not a predicted
            maximum vessel speed.
        speed_margin:
            Positive numerical margin above the minimum navigation
            speed, m/s.
        heading_margin:
            Numerical margin away from exactly sideways motion,
            radians—not a physical small-leeway validity limit.
        start_time:
            Optional timezone-aware departure timestamp. Required
            only to obtain an estimated arrival timestamp.
        cross_track_tolerance:
            Maximum absolute cross-track ground velocity, m/s.
            A numerical alignment tolerance, not a track-width limit.
        force_scale:
            Fixed solver residual normalization scale, N.
        force_tolerance:
            Maximum accepted absolute residual per force component, N.
        max_nfev:
            Optimizer evaluation limit per starting attempt.
        diff_step:
            Relative finite-difference step for the numerical Jacobian,
            or None to use the solver default.

    Returns:
        A LegResult containing positions, distance, status, ground
        velocity, optimizer attempts and the selected attempt index.

        Duration is in seconds. It is zero when already arrived,
        conditional on positive on-track progress otherwise, or None
        when no travel duration can be assigned.

        Estimated arrival time is derived in UTC when both start time
        and duration are available. Drift and arrival cases do not
        call the optimizer.

    Raises:
        ValueError:
            If the cross-track tolerance or start timestamp is invalid,
            calculated ground-velocity projections are nonfinite,
            or a selected numerical candidate lacks positive on-track
            progress. Validation errors from the equilibrium search
            and result construction also propagate.
    """
    if not isfinite(cross_track_tolerance) or cross_track_tolerance < 0.0:
        raise ValueError("cross_track_tolerance must be finite and nonnegative.")

    distance = nav_input.distance_to_target()
    result = LegResult(
        status="NO_NUMERICAL_SOLUTION",
        start_position=nav_input.current_position(),
        target_position=nav_input.target_position(),
        distance_metres=distance,
        duration_seconds=None,
        ground_velocity=None,
        attempts=(),
        selected_attempt_index=None,
        start_time=start_time,
    )

    # Check before requesting a potentially undefined target bearing.
    if distance <= nav_input.arrival_radius:
        return replace(result, status="ARRIVED", duration_seconds=0.0)

    target_cog = nav_input.target_COG()
    result = replace(result, target_bearing=target_cog)

    current = environment_input.current_vector()

    if environment_input.wind_vector() == current:
        # When current == wind, the boat is in equilibrium
        # with no speed through water in this steady-state model.
        if current == ENUVector(0.0, 0.0):
            return replace(
                result,
                status="STATIONARY",
                ground_velocity=current,
                velocity_made_good=0.0,
                cross_track_ground_velocity=0.0,
            )

        result = replace(
            result,
            status="OFF_TRACK_DRIFT",
            ground_velocity=current,
        )
        on_track_status = "EXPLORATORY_DRIFT"

    else:
        attempts = solve_waypoint_equilibria(
            boat_input=boat_input,
            environment_input=environment_input,
            nav_input=nav_input,
            maximum_speed=maximum_speed,
            speed_margin=speed_margin,
            heading_margin=heading_margin,
            force_scale=force_scale,
            force_tolerance=force_tolerance,
            max_nfev=max_nfev,
            diff_step=diff_step,
        )
        selected_index = select_equilibrium_candidate(attempts)
        result = replace(result, attempts=attempts)

        if selected_index is None:
            return result

        candidate = attempts[selected_index].result
        velocity_state = candidate.force_evaluation.velocity_state

        result = replace(
            result,
            selected_attempt_index=selected_index,
            ground_velocity=velocity_state.velocity_over_ground_enu,
        )
        on_track_status = "EXPLORATORY_EQUILIBRIUM"

    ground = result.ground_velocity

    # Independent verification of the actual ground-relative velocity.
    along_track = (
        ground.east * sin(target_cog)
        + ground.north * cos(target_cog)
    )
    cross_track = (
        ground.east * cos(target_cog)
        - ground.north * sin(target_cog)
    )

    if not all(isfinite(value) for value in (along_track, cross_track)):
        raise ValueError("Calculated ground-velocity projections must be finite.")

    candidate = result.selected_equilibrium

    result = replace(
        result,
        velocity_made_good=(
            candidate.velocity_made_good
            if candidate is not None
            else along_track
        ),
        cross_track_ground_velocity=cross_track,
    )

    if along_track <= 0.0 or abs(cross_track) > cross_track_tolerance:
        if on_track_status == "EXPLORATORY_DRIFT":
            return result

        raise ValueError(
            "Selected candidate does not follow the target direction with positive progress."
        )

    return replace(
        result,
        status=on_track_status,
        duration_seconds=distance / along_track,
    )


@dataclass(frozen=True)
class VoyageSegment:
    """One calculation segment within an original waypoint leg.

    Indices are zero-based. Original leg i connects waypoints[i]
    to waypoints[i + 1].

    navigation contains coordinates in degrees and arrival radius
    in metres. is_final_segment identifies an original waypoint
    destination rather than an artificial calculation boundary.
    """

    leg_index: int
    segment_index: int
    navigation: NavInput
    is_final_segment: bool


def _intermediate_position(
    leg: NavInput,
    fraction: float,
    angular_distance: float,
) -> tuple[float, float]:
    """Return an interior great-circle position.

    Internal helper: fraction must be strictly between zero and one,
    and angular_distance must be nonzero and non-antipodal.
    Returns latitude/longitude in degrees.
    """
    lat1 = radians(leg.current_latitude)
    lon1 = radians(leg.current_longitude)
    lat2 = radians(leg.target_latitude)
    lon2 = radians(leg.target_longitude)

    denominator = sin(angular_distance)
    weight1 = sin((1.0 - fraction) * angular_distance) / denominator
    weight2 = sin(fraction * angular_distance) / denominator

    x = (
        weight1 * cos(lat1) * cos(lon1)
        + weight2 * cos(lat2) * cos(lon2)
    )
    y = (
        weight1 * cos(lat1) * sin(lon1)
        + weight2 * cos(lat2) * sin(lon2)
    )
    z = weight1 * sin(lat1) + weight2 * sin(lat2)

    latitude = degrees(atan2(z, hypot(x, y)))
    longitude = degrees(atan2(y, x))

    return latitude, longitude


def build_voyage_segments(
    waypoints: tuple[tuple[float, float], ...],
    *,
    maximum_segment_length: float,
    arrival_radius: float = 0.0,
) -> tuple[VoyageSegment, ...]:
    """Build ordered calculation segments from supplied waypoints.

    Args:
        waypoints:
            Ordered (latitude, longitude) pairs in degrees.
        maximum_segment_length:
            Positive maximum travel-segment length, metres.
        arrival_radius:
            Arrival radius at original waypoint destinations, metres.
            Artificial segment boundaries use zero.

    Returns:
        Segments ordered by original leg, then segment index.
        Original endpoints are preserved exactly.

        Coincident or already-arrived legs are retained as one record
        without subdivision, even if their geometric length exceeds
        maximum_segment_length.

    Raises:
        ValueError:
            For invalid navigation inputs, invalid segment length,
            fewer than two waypoints, or numerically antipodal endpoints.

    Uses the same spherical Earth model as NavInput. This constructs
    the supplied route; it does not check obstacles or navigability.
    """
    if not isfinite(maximum_segment_length) or maximum_segment_length <= 0.0:
        raise ValueError("maximum_segment_length must be finite and positive.")
    if len(waypoints) < 2:
        raise ValueError("A route requires at least two waypoints.")

    segments: list[VoyageSegment] = []

    for leg_index, (start, target) in enumerate(zip(waypoints, waypoints[1:])):
        start_latitude, start_longitude = start
        target_latitude, target_longitude = target

        leg = NavInput(
            current_latitude=start_latitude,
            current_longitude=start_longitude,
            target_latitude=target_latitude,
            target_longitude=target_longitude,
            arrival_radius=arrival_radius,
        )
        distance = leg.distance_to_target()

        if distance <= arrival_radius:
            segments.append(
                VoyageSegment(
                    leg_index=leg_index,
                    segment_index=0,
                    navigation=leg,
                    is_final_segment=True,
                )
            )
            continue

        angular_distance = distance / EARTH_RADIUS

        # Numerical guard in radians, not an operating-distance limit.
        if pi - angular_distance <= 1e-12:
            raise ValueError(
                "Antipodal endpoints do not define a reliable unique route."
            )

        segment_count = max(1, ceil(distance / maximum_segment_length))
        segment_start = leg.current_position()

        for segment_index in range(segment_count):
            is_final = segment_index == segment_count - 1

            if is_final:
                segment_target = leg.target_position()
            else:
                segment_target = _intermediate_position(
                    leg,
                    fraction=(segment_index + 1) / segment_count,
                    angular_distance=angular_distance,
                )

            navigation = NavInput(
                current_latitude=segment_start[0],
                current_longitude=segment_start[1],
                target_latitude=segment_target[0],
                target_longitude=segment_target[1],
                arrival_radius=arrival_radius if is_final else 0.0,
            )

            segments.append(
                VoyageSegment(
                    leg_index=leg_index,
                    segment_index=segment_index,
                    navigation=navigation,
                    is_final_segment=is_final,
                )
            )
            segment_start = segment_target

    return tuple(segments)


@dataclass(frozen=True)
class VoyageInput:
    """Inputs and prepared segments for an ordered waypoint voyage.

    Coordinates are (latitude, longitude) in degrees.
    Segment length and arrival radius are metres.
    Departure time is stored in UTC.

    Construction prepares geographical segments but does not obtain
    environmental conditions or run the force solver.
    """

    waypoints: tuple[tuple[float, float], ...]
    boat_input: BoatInput
    departure_time: datetime
    maximum_segment_length: float
    arrival_radius: float = 0.0
    segments: tuple[VoyageSegment, ...] = field(init=False)

    def __post_init__(self) -> None:
        if self.departure_time.tzinfo is None or self.departure_time.utcoffset() is None:
            raise ValueError("departure_time must be timezone-aware.")

        object.__setattr__(
            self,
            "segments",
            build_voyage_segments(
                self.waypoints,
                maximum_segment_length=self.maximum_segment_length,
                arrival_radius=self.arrival_radius,
            ),
        )

        object.__setattr__(
            self,
            "departure_time",
            self.departure_time.astimezone(timezone.utc),
        )


@dataclass(frozen=True)
class VoyageResult:
    """Results of sequentially assessing a supplied voyage.

    segment_results contains the attempted prefix of voyage_input.segments,
    in the same order, including the unresolved segment if assessment stops.

    Completion means every segment has a calculated duration. It does not
    establish physical validity, navigation safety or real RP2 performance.
    """

    voyage_input: VoyageInput
    segment_results: tuple[LegResult, ...]

    @property
    def is_complete(self) -> bool:
        return (
            len(self.segment_results) == len(self.voyage_input.segments)
            and all(
                result.duration_seconds is not None
                for result in self.segment_results
            )
        )

    @property
    def duration_seconds(self) -> float | None:
        """Return total conditional duration only for a complete voyage."""
        if not self.is_complete:
            return None
        return sum(result.duration_seconds for result in self.segment_results)

    @property
    def estimated_arrival_time(self) -> datetime | None:
        """Return conditional arrival in UTC, or None if incomplete."""
        duration = self.duration_seconds
        if duration is None:
            return None

        return (
            self.voyage_input.departure_time
            + timedelta(seconds=duration)
        )


def simulate_voyage(
    voyage_input: VoyageInput,
    segment_environments: tuple[EnvironmentInput, ...],
    *,
    maximum_speed: float,
    speed_margin: float,
    heading_margin: float,
    cross_track_tolerance: float = 1e-9,
    force_scale: float = 100.0,
    force_tolerance: float = 1.0,
    max_nfev: int = 200,
    diff_step: float | None = None,
) -> VoyageResult:
    """Assess supplied segments sequentially using fixed conditions.

    Args:
        voyage_input:
            Prepared route, boat configuration and UTC departure time.
        segment_environments:
            One validated EnvironmentInput per prepared segment,
            in exactly the same order.
        maximum_speed:
            Numerical STW search cap, m/s—not predicted vessel capability.
        speed_margin:
            Numerical minimum-speed margin, m/s.
        heading_margin:
            Numerical heading-domain margin, radians.
        cross_track_tolerance:
            Permitted cross-track ground velocity, m/s.
        force_scale:
            Numerical force-residual scale, N.
        force_tolerance:
            Physical force-residual acceptance tolerance, N;
            this is not a measure of physical-model accuracy.
        max_nfev:
            Numerical evaluation budget per equilibrium attempt.
        diff_step:
            Optional relative numerical-differentiation step.

    Returns:
        A complete or partial exploratory VoyageResult.
        An unresolved segment is included before assessment stops.

    Raises:
        ValueError:
            If the number of environments does not match the segments.
            Validation errors from simulate_leg() also propagate.

    Conditions do not change with predicted arrival time. Segment
    endpoints become subsequent starting positions under the existing
    maintained-track assumption. Acceleration and manoeuvres are omitted.
    """
    if len(segment_environments) != len(voyage_input.segments):
        raise ValueError(
            "segment_environments must contain exactly one entry per prepared segment."
        )

    results: list[LegResult] = []
    elapsed_seconds = 0.0

    for segment, environment in zip(voyage_input.segments, segment_environments):
        start_time = (
            voyage_input.departure_time + timedelta(seconds=elapsed_seconds)
        )

        result = simulate_leg(
            boat_input=voyage_input.boat_input,
            environment_input=environment,
            nav_input=segment.navigation,
            maximum_speed=maximum_speed,
            speed_margin=speed_margin,
            heading_margin=heading_margin,
            start_time=start_time,
            cross_track_tolerance=cross_track_tolerance,
            force_scale=force_scale,
            force_tolerance=force_tolerance,
            max_nfev=max_nfev,
            diff_step=diff_step,
        )
        results.append(result)

        if result.duration_seconds is None:
            break

        elapsed_seconds += result.duration_seconds

    return VoyageResult(
        voyage_input=voyage_input,
        segment_results=tuple(results),
    )
