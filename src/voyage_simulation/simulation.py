from dataclasses import dataclass
from math import isfinite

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


@dataclass(frozen=True)
class ForceEvaluation:
    """Forces in newtons, expressed in starboard/forward boat axes."""

    residual: BoatVector
    velocity_state: BoatVelocityState
    sail_force: BoatVector
    hull_force: BoatVector
    per_sail_forces: tuple[BoatVector, ...]
    per_hull_forces: tuple[BoatVector, BoatVector]  # vaka, ama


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
        ((minimum_speed, maximum_speed), (initial_speed, initial_heading))

        Speeds are in m/s. Heading is radians clockwise from true north
        and initially equals CTW.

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

    # Let the CTW be the initial heading
    _, _, initial_heading = calculate_target_velocities(
        current=current,
        target_COG=target_COG,
        boat_water_speed=initial_speed,
    )

    if initial_heading is None:
        raise ValueError("Initial heading could not be determined.")

    speed_bounds = (minimum_speed, maximum_speed)
    initial_guess = (initial_speed, initial_heading)

    return speed_bounds, initial_guess








# def simulate_point(
#     boat_input: BoatInput,
#     environment_input: EnvironmentInput,
#     nav_input: NavInput
# ) -> SimulationOutput:
#     latitude, longitude = nav_input.position()
#     # make a guess

#     # evaluate force residual

#     # solve equilibrium

