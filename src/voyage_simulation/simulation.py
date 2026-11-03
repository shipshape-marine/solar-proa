from dataclasses import dataclass
from math import atan2, isfinite, pi, sin, cos

from src.voyage_simulation.aerodynamic import calculate_total_sail_forces
from src.voyage_simulation.hydrodynamic import calculate_total_hull_forces
from src.voyage_simulation.inputs import BoatInput, EnvironmentInput, NavInput
from src.voyage_simulation.vector import BoatVector, ENUVector
from src.voyage_simulation.velocity import (
    BoatVelocityState,
    calculate_minimum_navigation_speed,
    calculate_target_velocities,
    calculate_velocity_state,
)
from src.voyage_simulation.equilibrium import EquilibriumResult, solve_equilibrium


@dataclass(frozen=True)
class ForceEvaluation:
    """Forces on the boat in newtons, expressed in starboard/forward boat axes."""

    residual: BoatVector
    velocity_state: BoatVelocityState
    sail_force: BoatVector
    hull_force: BoatVector
    per_sail_forces: tuple[BoatVector, ...]
    per_hull_forces: tuple[BoatVector, BoatVector]  # vaka, ama


@dataclass(frozen=True)
class WaypointEquilibriumResult:
    """One equilibrium candidate, not a validated performance prediction.

    Heading is unwrapped radians clockwise from true north.
    Along-track ground speed is in m/s.
    """
    equilibrium_result: EquilibriumResult
    heading: float
    force_evaluation: ForceEvaluation
    velocity_made_good: float

    @property
    def has_positive_ground_progress(self) -> bool:
        """Whether the candidate makes finite positive progress toward the waypoint."""
        return (
            isfinite(self.velocity_made_good) and self.velocity_made_good > 0.0
        )


@dataclass(frozen=True)
class EquilibriumAttempt:
    """One starting guess and either its candidate result or its error message."""

    initial_guess: tuple[float, float]  # STW in m/s, offset in radians
    result: WaypointEquilibriumResult | None
    error_message: str | None


def evaluate_force_residual(
    speed_through_water: float,
    heading: float,
    target_COG: float,
    boat_input: BoatInput,
    environment_input: EnvironmentInput,
) -> ForceEvaluation:
    """Calculate the horizontal resultant force for one trial speed and heading.

    Args:
        speed_through_water: Boat speed relative to surrounding water, m/s.
        heading: Bow compass direction, radians clockwise from true north.
        target_COG: Required ground-travel direction, radians clockwise from
            true north.
        boat_input: Active sails and fixed upright hull geometry.
        environment_input: Earth-relative wind/current and fluid properties.

    Returns:
        A ForceEvaluation containing sail, hull, and resultant force vectors in
        the boat frame. All force components are in newtons; positive components
        point starboard and forward.

    The velocity calculation enforces the target direction. This function does
    not solve equilibrium or require positive progress toward the target.
    """
    velocity_state = calculate_velocity_state(
        current=environment_input.current_vector(),
        wind_velocity=environment_input.wind_vector(),
        target_COG=target_COG,
        speed_through_water=speed_through_water,
        heading=heading,
    )

    sail_force, per_sail_forces = calculate_total_sail_forces(
        sails=boat_input.sails,
        velocity_state=velocity_state,
        air_density=environment_input.air_density,
    )

    hull_force, per_hull_forces = calculate_total_hull_forces(
        boat_water_velocity=velocity_state.velocity_through_water_boat_frame,
        vaka=boat_input.vaka,
        ama=boat_input.ama,
        water_density=environment_input.water_density,
        water_kinematic_viscosity=environment_input.water_kinematic_viscosity,
    )

    residual = BoatVector(
        starboard=sail_force.starboard + hull_force.starboard,
        forward=sail_force.forward + hull_force.forward,
    )

    if not all(isfinite(component) for component in residual):
        raise ValueError("Calculated force residual must be finite")

    return ForceEvaluation(
        residual=residual,
        velocity_state=velocity_state,
        sail_force=sail_force,
        hull_force=hull_force,
        per_sail_forces=per_sail_forces,
        per_hull_forces=per_hull_forces,
    )




def initialise_simulation(
    nav_input: NavInput,
    environment_input: EnvironmentInput,
    *,
    maximum_speed: float,
    speed_margin: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Calculate solver speed bounds and an initial speed/heading guess.

    Prepares the first segment from the starting position toward the
    target waypoint. Calculates the minimum navigation speed from the
    current and target direction, then initializes STW and heading.

    Args:
        nav_input: Starting position, target waypoint, and arrival radius.
        environment_input: Environmental conditions, including the current.
        maximum_speed: Upper solver search limit, in m/s; not the boat's
            predicted maximum speed. Check its influence using larger limits.
        speed_margin: Positive numerical margin added to the minimum
            navigation speed, in m/s.

    Returns:
        ((minimum_speed, maximum_speed), (initial_speed, initial_heading_offset))

        Speeds are in m/s. The initial heading offset is zero radians.

    This function does not evaluate forces, solve equilibrium, or
    establish physical-model applicability.
    """
    if nav_input.has_arrived():
        raise ValueError("Already within arrival radius; no search needed.")
    if not isfinite(maximum_speed) or maximum_speed <= 0.0:
        raise ValueError("maximum_speed must be finite and positive.")

    target_COG = nav_input.target_COG()
    current = environment_input.current_vector()

    minimum_speed = calculate_minimum_navigation_speed(
        current=current,
        target_COG=target_COG,
        speed_margin=speed_margin,
    )

    if minimum_speed >= maximum_speed:
        raise ValueError(
            f"maximum_speed ({maximum_speed:g} m/s) must exceed the "
            f"calculated minimum navigation speed ({minimum_speed:g} m/s)."
        )

    # Start at 1 m/s where possible, otherwise use the nearest bound.
    initial_speed = min(maximum_speed, max(1.0, minimum_speed))

    # Let the initial heading be equals to the CTW
    # Since heading offset = heading - CTW, initial heading offset = 0
    initial_heading_offset = 0.0

    speed_bounds = (minimum_speed, maximum_speed)
    initial_guess = (initial_speed, initial_heading_offset)

    return speed_bounds, initial_guess




def solve_waypoint_equilibrium(
    boat_input: BoatInput,
    environment_input: EnvironmentInput,
    nav_input: NavInput,
    *,
    maximum_speed: float,
    speed_margin: float,
    heading_margin: float,
    initial_guess: tuple[float, float] | None = None,
    force_scale: float = 100.0,
    force_tolerance: float = 1.0,
    max_nfev: int = 200,
    diff_step: float | None = None,
) -> WaypointEquilibriumResult:
    """Attempt one steady equilibrium toward the target waypoint.

    Args:
        boat_input: Active sails and fixed upright hull geometry.
        environment_input: Environmental conditions and fluid properties.
        nav_input: Current position, target waypoint, and arrival radius.
        maximum_speed: Upper numerical STW search limit, m/s.
        speed_margin: Positive numerical navigation-speed margin, m/s.
        heading_margin: Positive numerical margin away from exactly
            sideways motion, radians; not a physical small-leeway limit.
        initial_guess: Optional (STW, heading_offset), in m/s and radians.
            Offset is positive clockwise from CTW under the current
            conditions. The result from the previous waypoint can be used as a guess.
            None selects the default initial guess. 
        force_scale: Fixed residual normalization scale, N.
        force_tolerance: Maximum accepted residual per component, N.
        max_nfev: Optimizer evaluation limit.
        diff_step: Relative Jacobian perturbation, or None for the default.

    Returns:
        Numerical diagnostics, absolute heading, final force evaluation,
        and along-track ground speed.

    A supplied initial guess must satisfy the calculated bounds.
    A non-negative supplied speed below the navigation minimum is raised
    to that minimum. Other out-of-bounds guesses are rejected.
    Returns the candidate even when force balance is not satisfied.
    Force balance and positive ground progress must be checked before
    using the candidate to calculate an ETA.
    """
    if (not isfinite(heading_margin) or not 0.0 < heading_margin < pi / 2):
        raise ValueError(
            "heading_margin must be finite and between 0 and pi/2 radians."
        )

    # Recalculate navigation bounds even when a starting guess is supplied.
    speed_bounds, default_guess = initialise_simulation(
        nav_input=nav_input,
        environment_input=environment_input,
        maximum_speed=maximum_speed,
        speed_margin=speed_margin,
    )

    heading_offset_bounds = (
        -pi / 2 + heading_margin,
        pi / 2 - heading_margin,
    )

    if initial_guess is None:
        initial_guess = default_guess
    else:
        speed_guess, offset_guess = initial_guess

        if not all(isfinite(value) for value in initial_guess):
            raise ValueError("Initial guess values must be finite.")

        if speed_guess < 0.0:
            raise ValueError("Initial STW guess cannot be negative.")

        # Raise the starting guess without changing the navigation bound.
        speed_guess = max(speed_guess, speed_bounds[0])

        if speed_guess > speed_bounds[1]:
            raise ValueError(
                f"Initial STW ({speed_guess:g} m/s) exceeds the upper search limit ({speed_bounds[1]:g} m/s)."
            )

        if not (heading_offset_bounds[0] <= offset_guess <= heading_offset_bounds[1]):
            raise ValueError(
                f"Initial heading offset ({offset_guess:g} rad) must be "
                f"within [{heading_offset_bounds[0]:g}, "
                f"{heading_offset_bounds[1]:g}] rad."
            )

        initial_guess = (speed_guess, offset_guess)

    target_COG = nav_input.target_COG()
    current = environment_input.current_vector()

    def residual(speed_through_water: float,heading_offset: float) -> BoatVector:
        """
        Residual callback function, passed to `solve_equilibrium`.
        Wraps `evaluate_force_residual`.
        """
        _, _, ctw = calculate_target_velocities(
            current=current,
            target_COG=target_COG,
            boat_water_speed=speed_through_water,
        )

        if ctw is None:
            raise ValueError("The heading-offset formulation requires positive STW.")

        heading = ctw + heading_offset

        return evaluate_force_residual(
            speed_through_water=speed_through_water,
            heading=heading,
            target_COG=target_COG,
            boat_input=boat_input,
            environment_input=environment_input,
        ).residual

    equilibrium_result = solve_equilibrium(
        residual_function=residual,
        initial_guess=initial_guess,
        speed_bounds=speed_bounds,
        heading_offset_bounds=heading_offset_bounds,
        force_scale=force_scale,
        force_tolerance=force_tolerance,
        max_nfev=max_nfev,
        diff_step=diff_step,
    )

    # Reconstruct absolute heading for the final numerical candidate.
    _, _, ctw = calculate_target_velocities(
        current=current,
        target_COG=target_COG,
        boat_water_speed=equilibrium_result.speed_through_water,
    )

    if ctw is None:
        raise ValueError("Final candidate has no defined CTW.")

    heading = ctw + equilibrium_result.heading_offset

    final_evaluation = evaluate_force_residual(
        speed_through_water=equilibrium_result.speed_through_water,
        heading=heading,
        target_COG=target_COG,
        boat_input=boat_input,
        environment_input=environment_input,
    )

    ground_velocity = final_evaluation.velocity_state.velocity_over_ground_enu

    # Component of velocity in the direction of the target waypoint.
    # Used to estimate time taken
    velocity_made_good = (
        ground_velocity.east * sin(target_COG)
        + ground_velocity.north * cos(target_COG)
    )

    return WaypointEquilibriumResult(
        equilibrium_result=equilibrium_result,
        heading=heading,
        force_evaluation=final_evaluation,
        velocity_made_good=velocity_made_good,
    )



def generate_equilibrium_guesses(
    speed_bounds: tuple[float, float],
    heading_offset_bounds: tuple[float, float],
) -> tuple[tuple[float, float], ...]:
    """Prepare nine starting samples within the supplied bounds.

    Speeds are in m/s; heading offsets are radians clockwise from CTW.
    """
    minimum_speed, maximum_speed = speed_bounds
    minimum_offset, maximum_offset = heading_offset_bounds

    if not all(isfinite(value) for value in (*speed_bounds, *heading_offset_bounds)):
        raise ValueError("Guess-generation bounds must be finite.")
    if not 0.0 < minimum_speed < maximum_speed:
        raise ValueError("Speed bounds must satisfy 0 < minimum < maximum.")
    if not minimum_offset < 0.0 < maximum_offset:
        raise ValueError("Heading-offset bounds must include zero strictly inside.")

    speed_span = maximum_speed - minimum_speed
    speeds = tuple(
        minimum_speed + fraction * speed_span
        for fraction in (0.25, 0.5, 0.75)
    )

    # Approximately ±5.7 degrees, reduced for narrower search intervals.
    offset_step = min(
        0.1,
        -minimum_offset / 2.0,
        maximum_offset / 2.0,
    )
    offsets = (-offset_step, 0.0, offset_step)

    return tuple(
        (speed, offset)
        for speed in speeds
        for offset in offsets
    )


# Solve for multple initial samples per waypoint
def solve_waypoint_equilibria(
    boat_input: BoatInput,
    environment_input: EnvironmentInput,
    nav_input: NavInput,
    *,
    maximum_speed: float,
    speed_margin: float,
    heading_margin: float,
    force_scale: float = 100.0,
    force_tolerance: float = 1.0,
    max_nfev: int = 200,
    diff_step: float | None = None,
) -> tuple[EquilibriumAttempt, ...]:
    """Try multiple initial guesses under the same conditions and settings.

    Retains balanced and unbalanced candidates and per-attempt ValueErrors.
    Shared navigation/setup errors propagate before any attempts begin.
    Other exception types propagate rather than hiding programming errors.

    Does not select a root or establish model validity or uniqueness.
    """
    if not isfinite(heading_margin) or not 0.0 < heading_margin < pi / 2:
        raise ValueError(
            "heading_margin must be finite and between 0 and pi/2 radians."
        )

    speed_bounds, default_guess = initialise_simulation(
        nav_input=nav_input,
        environment_input=environment_input,
        maximum_speed=maximum_speed,
        speed_margin=speed_margin,
    )
    offset_bounds = (-pi / 2 + heading_margin, pi / 2 - heading_margin)

    generated_guesses = generate_equilibrium_guesses(speed_bounds,offset_bounds)

    # Preserve order while removing exact duplicates.
    guesses = tuple(dict.fromkeys((default_guess, *generated_guesses)))

    attempts = []
    for guess in guesses:
        try:
            result = solve_waypoint_equilibrium(
                boat_input=boat_input,
                environment_input=environment_input,
                nav_input=nav_input,
                maximum_speed=maximum_speed,
                speed_margin=speed_margin,
                heading_margin=heading_margin,
                initial_guess=guess,
                force_scale=force_scale,
                force_tolerance=force_tolerance,
                max_nfev=max_nfev,
                diff_step=diff_step,
            )
        except ValueError as error:
            attempts.append(
                EquilibriumAttempt(
                    initial_guess=guess,
                    result=None,
                    error_message=str(error),
                )
            )
        else:
            attempts.append(
                EquilibriumAttempt(
                    initial_guess=guess,
                    result=result,
                    error_message=None,
                )
            )

    return tuple(attempts)


def group_equilibrium_candidates(
    attempts: tuple[EquilibriumAttempt, ...],
    *,
    speed_tolerance: float,
    heading_tolerance: float,
) -> tuple[tuple[int, ...], ...]:
    """Group numerically similar, balanced, positive-progress candidates.

    Tolerances are in m/s and radians. Returned integers index attempts.
    Groups preserve input order; ambiguous grouping can depend on that order.
    Does not establish physical validity or select a preferred equilibrium.
    """
    if not isfinite(speed_tolerance) or speed_tolerance <= 0.0:
        raise ValueError("speed_tolerance must be finite and positive.")

    if (not isfinite(heading_tolerance) or not 0.0 < heading_tolerance < pi):
        raise ValueError("heading_tolerance must be finite and between 0 and pi.")

    groups: list[list[int]] = []

    def similar(first_index: int, second_index: int) -> bool:
        first = attempts[first_index].result
        second = attempts[second_index].result

        speed_difference = abs(
            first.equilibrium_result.speed_through_water
            - second.equilibrium_result.speed_through_water
        )
        heading_difference = first.heading - second.heading
        # Convert to 0 <= difference <= pi
        heading_difference = abs(
            atan2(sin(heading_difference), cos(heading_difference))
        )

        return (speed_difference <= speed_tolerance 
                and heading_difference <= heading_tolerance)

    for index, attempt in enumerate(attempts):
        candidate = attempt.result

        # Ignore invalid candidate results
        if (candidate is None
            or not candidate.equilibrium_result.force_balance_satisfied
            or not candidate.has_positive_ground_progress
        ):
            continue

        speed = candidate.equilibrium_result.speed_through_water
        if not isfinite(speed) or not isfinite(candidate.heading):
            raise ValueError("Candidate speed and heading must be finite.")

        for group in groups:
            if all(similar(index, member) for member in group):
                group.append(index)
                break
        else:
            groups.append([index])

    return tuple(tuple(group) for group in groups)



def select_equilibrium_candidate(
    attempts: tuple[EquilibriumAttempt, ...],
) -> int | None:
    """Return the attempt index with greatest eligible VMG, or None.

    Eligibility here means force balance and finite positive ground
    progress.

    Exact VMG ties retain the earliest attempt.
    """
    selected_index = None
    greatest_vmg = 0.0

    for index, attempt in enumerate(attempts):
        candidate = attempt.result
        if (candidate is None
            or not candidate.equilibrium_result.force_balance_satisfied
            or not candidate.has_positive_ground_progress
        ):
            continue

        if candidate.velocity_made_good > greatest_vmg:
            selected_index = index
            greatest_vmg = candidate.velocity_made_good

    return selected_index


def diagnose_equilibrium_bounds(
    candidate: WaypointEquilibriumResult,
    speed_bounds: tuple[float, float],
    heading_offset_bounds: tuple[float, float],
    *,
    speed_tolerance: float,
    heading_tolerance: float,
) -> tuple[str, ...]:
    """Report proximity to numerical search bounds.

    Speed values/tolerance are m/s; heading offsets/tolerance are radians.
    Tolerances describe numerical proximity, not physical validity limits.
    Does not modify or reject an otherwise valid candidate.
    """
    if not isfinite(speed_tolerance) or speed_tolerance <= 0.0:
        raise ValueError("speed_tolerance must be finite and positive.")
    if not isfinite(heading_tolerance) or heading_tolerance <= 0.0:
        raise ValueError("heading_tolerance must be finite and positive.")
    if not all(isfinite(value) for value in (*speed_bounds, *heading_offset_bounds)):
        raise ValueError("Search bounds must be finite.")

    minimum_speed, maximum_speed = speed_bounds
    minimum_offset, maximum_offset = heading_offset_bounds

    if minimum_speed >= maximum_speed:
        raise ValueError(
            f"minimum_speed ({minimum_speed:g} m/s) must be lower than "
            f"maximum_speed ({maximum_speed:g} m/s)."
        )
    if minimum_offset >= maximum_offset:
        raise ValueError(
            f"minimum_offset ({minimum_offset:g} rad) must be lower than "
            f"maximum_offset ({maximum_offset:g} rad)."
        )

    speed = candidate.equilibrium_result.speed_through_water
    offset = candidate.equilibrium_result.heading_offset

    if (
        not isfinite(speed) or not isfinite(offset)
        or not minimum_speed <= speed <= maximum_speed
        or not minimum_offset <= offset <= maximum_offset
    ):
        raise ValueError("Candidate speed and offset must be finite and within bounds.")

    checks = (
        (speed - minimum_speed <= speed_tolerance, "NEAR_MINIMUM_SPEED_BOUND"),
        (maximum_speed - speed <= speed_tolerance, "NEAR_MAXIMUM_SPEED_BOUND"),
        (offset - minimum_offset <= heading_tolerance, "NEAR_MINIMUM_OFFSET_BOUND"),
        (maximum_offset - offset <= heading_tolerance, "NEAR_MAXIMUM_OFFSET_BOUND"),
    )

    return tuple(message for applies, message in checks if applies)


