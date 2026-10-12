"""Calculate provisional aerodynamic forces on the sails."""

from math import isfinite, cos, sin, pi

from src.voyage_simulation.inputs import SailInput
from src.voyage_simulation.vector import BoatVector
from src.voyage_simulation.velocity import BoatVelocityState


def calculate_sail_lift_and_drag(
    sail: SailInput,
    velocity_state: BoatVelocityState,
    air_density: float,
) -> tuple[float, float]:
    """Return signed lift and drag magnitude in newtons.

    Lift magnitude is abs(lift); its sign follows the lift coefficient.
    Air density is in kg/m³, apparent-wind speed in m/s, and area in m².
    Force-vector directions are calculated separately.
    """
    if not isfinite(air_density) or air_density <= 0.0:
        raise ValueError("air_density must be finite and positive")

    wind_speed = velocity_state.apparent_wind_speed
    if not isfinite(wind_speed) or wind_speed < 0.0:
        raise ValueError("wind speed must be nonnegative")

    sail_area = sail.sail_area()

    # Assume zero wind or fully reefed sail produces zero force
    if wind_speed == 0.0 or sail_area == 0.0:
        return 0.0, 0.0

    wind_angle = velocity_state.apparent_wind_angle
    if wind_angle is None:
        raise ValueError("apparent_wind_angle is required at nonzero wind speed")

    lift_coefficient = sail.lift_coefficient(wind_angle)
    drag_coefficient = sail.drag_coefficient(wind_angle)

    lift = 0.5 * air_density * wind_speed**2 * sail_area * lift_coefficient
    drag = 0.5 * air_density * wind_speed**2 * sail_area * drag_coefficient

    return lift, drag


def calculate_sail_forces(
    sail: SailInput,
    velocity_state: BoatVelocityState,
    air_density: float,
) -> BoatVector:
    """Return one sail's effective aerodynamic force components in newtons.
    The effective force combines lift and drag on a single sail and 
    is expressed in the boat reference frame.

    Apparent-wind angle is relative to the boat and not the sail, 
    expressed in radians.

    Note:
        - The apparent-wind velocity vector points in the direction the
        air moves TOWARD. The apparent-wind angle is calculated from
        the reversed vector to describe where the wind comes FROM.

    Assumptions:
        - The boat is upright and forces are calculated horizontally.
        - Coefficients represent approximately optimal sail trim.
        - Positive lift uses the forward-driving perpendicular direction.
          Negative lift coefficients reverse that direction.
        - Lift coefficients must be zero at 0 and 180 degrees AWA.
        - Rig rotation, sail tilt and sail interaction are omitted.
    """
    lift, drag = calculate_sail_lift_and_drag(
        sail, velocity_state, air_density
    )

    if lift == 0.0 and drag == 0.0:
        return BoatVector(0.0, 0.0)

    # The scalar calculation requires an angle whenever force is nonzero.
    wind_angle = velocity_state.apparent_wind_angle

    if lift != 0.0 and (wind_angle == 0.0 or abs(wind_angle) == pi):
        raise ValueError("Lift must be zero at 0 and 180 degrees for this model")

    lift_forward = lift * sin(abs(wind_angle))

    if wind_angle > 0.0:
        # Apparent wind comes from positive starboard axis
        lift_starboard = -lift * cos(wind_angle)
    else:
        # Apparent wind comes from negative starboard axis (port side)
        lift_starboard = lift * cos(wind_angle)

    # Drag follows the apparent wind
    drag_starboard = -drag * sin(wind_angle)
    drag_forward = -drag * cos(wind_angle)

    return BoatVector(
        lift_starboard + drag_starboard,
        lift_forward + drag_forward,
    )


def calculate_total_sail_forces(
    sails: tuple[SailInput, ...],
    velocity_state: BoatVelocityState,
    air_density: float,
) -> tuple[BoatVector, tuple[BoatVector, ...]]:
    """Return the combined force and individual sail force vectors.

    Each vector contains starboard and forward components.
    Individual forces follow the order of the supplied sails.

    Assume all sails experience the same apparent wind.
    Calculate each sail independently, ignoring sail interaction.
    An empty sail tuple produces zero combined force.

    Forces are expressed in Newtons.
    """
    per_sail_forces = tuple(
        calculate_sail_forces(sail, velocity_state, air_density)
        for sail in sails
    )

    total_starboard = sum(force.starboard for force in per_sail_forces)
    total_forward = sum(force.forward for force in per_sail_forces)

    total_force = BoatVector(total_starboard, total_forward)

    return total_force, per_sail_forces