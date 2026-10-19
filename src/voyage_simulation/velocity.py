from dataclasses import dataclass
from math import asin, atan2, cos, hypot, isfinite, sin

from src.voyage_simulation.vector import (
    BoatVector, ENUVector, compass_to_enu, earth_to_boat, wrap_angle
)

TOLERANCE = 1e-12


@dataclass(frozen=True, kw_only=True)
class BoatVelocityState:
    """Derived velocities and angles for one solver candidate.

    Velocity components and speeds are in m/s; angles are in radians.
    ENU fields use east/north axes; boat-frame fields use
    starboard/forward axes.

    Apparent current is water velocity relative to the hull.
    Apparent wind is air velocity relative to the boat.

    CTW is clockwise from north. Apparent-wind angle is measured
    toward where the wind comes FROM, relative to the bow.
    Apparent-wind angle and leeway are positive toward starboard.

    CTW and leeway are None at zero speed through water.
    Apparent-wind angle is None at zero apparent-wind speed.
    """

    velocity_through_water_enu: ENUVector
    velocity_over_ground_enu: ENUVector
    velocity_through_water_boat_frame: BoatVector
    velocity_over_ground_boat_frame: BoatVector
    apparent_current_velocity_boat_frame: BoatVector
    apparent_wind_velocity_boat_frame: BoatVector
    apparent_wind_speed: float
    apparent_wind_angle: float | None
    course_through_water: float | None
    leeway_angle: float | None


def calculate_target_velocities(
    current: ENUVector,
    target_COG: float,
    boat_water_speed: float,
) -> tuple[ENUVector, ENUVector, float | None]:
    """
    Given the boat's Speed Through Water (STW) / water-relative speed, 
    this function calculates the Course Through Water (CTW) needed to cancel the 
    component of the current perpendicular to the target Course Over Ground (COG).

    It then calculates the ground-relative velocity by adding 
    the ENU current vector to the boat water-relative velocity .

    It is possible that the boat speed is insufficient to counter the effects 
    of the current, and the function returns a result that has the boat 
    making zero or negative progress towards the target.

    ### Calculation:
    Let chi be target_COG and V be boat_water_speed. The current component
    toward the right of the target track is:

        C_perp = current.east * cos(chi) - current.north * sin(chi)

    To follow the target track:

        V * sin(CTW - chi) = -C_perp

    Therefore, for V > 0:

        CTW = chi + asin(-C_perp / V)

    Args:
        current (ENUVector): Vector representing the water current
        target_COG (float): Angle representing the target COG
        boat_water_speed (float): Scalar representing the boat speed through water

    Returns:
        tuple[ENUVector, ENUVector, float | None]: A tuple containing:
            - Boat water-relative velocity as an ENUVector, in m/s.
            - Boat ground-relative velocity as an ENUVector, in m/s.
            - CTW in radians clockwise from north, left unwrapped, or None when
            boat_water_speed is zero.
    """
    # validate inputs
    for name, value in (
        ("current.east", current.east),
        ("current.north", current.north),
        ("target_COG", target_COG),
        ("boat_water_speed", boat_water_speed),
    ):
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")

    
    if boat_water_speed < 0.0:
        raise ValueError("Boat water-relative speed cannot be negative")

    # Component of current perpendicular to the COG
    current_cross_track = (
        current.east * cos(target_COG)
        - current.north * sin(target_COG)
    )

    if abs(current_cross_track) > boat_water_speed + TOLERANCE:
        raise ValueError("Boat water-relative speed cannot cancel the cross-current")

    # If speed through water is 0, then the velocity through water is 0,
    # and the velocity over ground is effectively same as the water current
    if boat_water_speed == 0.0:
        return ENUVector(0.0, 0.0), current, None

    # calculate the required CTW angle to oppose the current perpendicular to COG
    cross_track_ratio = -current_cross_track / boat_water_speed
    # clamp to between -1 and 1 (in case of floating pt error)
    cross_track_ratio = max(-1.0, min(1.0, cross_track_ratio))
    course_through_water = target_COG + asin(cross_track_ratio)

    velocity_through_water = compass_to_enu(boat_water_speed, course_through_water)

    # convert to velocity through water to velocity over ground
    # velocity over ground accounts for current effects
    velocity_over_ground = ENUVector(
        velocity_through_water.east + current.east,
        velocity_through_water.north + current.north
    )

    return (
        velocity_through_water,
        velocity_over_ground,
        course_through_water
    )


def calculate_minimum_navigation_speed(
    current: ENUVector,
    target_COG: float,
    speed_margin: float,
) -> float:
    """Return the minimum speed through water needed to follow the target direction.

    The calculation finds the solution where the boat moves toward the
    waypoint relative to the water. It accounts for:

    - the speed needed to cancel cross-track current; and
    - any additional speed needed to overcome an opposing current.

    ``speed_margin`` keeps the result slightly above the boundary where
    progress toward the waypoint would be zero.

    This is only a navigation constraint. It does not establish that the
    boat can physically achieve the speed.
    """
    for name, value in (
        ("current.east", current.east),
        ("current.north", current.north),
        ("target_COG", target_COG),
        ("speed_margin", speed_margin),
    ):
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")
    if speed_margin <= 0.0:
        raise ValueError("speed_margin must be positive")

    cross_current = (
        current.east * cos(target_COG)
        - current.north * sin(target_COG)
    )
    along_current = (
        current.east * sin(target_COG)
        + current.north * cos(target_COG)
    )

    return hypot(cross_current, max(0.0, -along_current)) + speed_margin


def calculate_velocity_state(
    current: ENUVector,
    wind_velocity: ENUVector,
    target_COG: float,
    speed_through_water: float,
    heading: float,
) -> BoatVelocityState:
    """Calculate shared velocities for one speed/heading candidate.

    Wind and current are Earth-relative ENU velocity vectors.
    Velocity components and speeds are in m/s; angles are in radians.
    Positive ground progress is checked later by the voyage solver.
    """

    for name, value in (
        ("heading", heading),
        ("wind_velocity.east", wind_velocity.east),
        ("wind_velocity.north", wind_velocity.north),
    ):
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")

    # The existing helper validates current, target COG and STW.
    (
        velocity_through_water_enu,
        velocity_over_ground_enu,
        course_through_water,
    ) = calculate_target_velocities(current, target_COG, speed_through_water)

    # Express both boat velocities along starboard/forward axes.
    velocity_through_water_boat_frame = earth_to_boat(velocity_through_water_enu, heading)
    velocity_over_ground_boat_frame = earth_to_boat(velocity_over_ground_enu, heading)

    # Apparent current = current - velocity over ground
    #                  = -velocity through water.
    apparent_current_boat_frame = BoatVector(
        -velocity_through_water_boat_frame.starboard,
        -velocity_through_water_boat_frame.forward,
    )

    # Apparent wind: environmental wind minus velocity over ground.
    apparent_wind_enu = ENUVector(
        wind_velocity.east - velocity_over_ground_enu.east,
        wind_velocity.north - velocity_over_ground_enu.north,
    )
    apparent_wind_boat_frame = earth_to_boat(apparent_wind_enu, heading)
    apparent_wind_speed = hypot(apparent_wind_boat_frame.starboard, apparent_wind_boat_frame.forward)

    apparent_wind_angle = None
    if apparent_wind_speed > 0.0:
        # wind_velocity represents air motion.
        # Reverse the apparent-wind vector to obtain its FROM direction,
        # then measure the angle relative to the bow.
        wind_from_starboard = -apparent_wind_boat_frame.starboard
        wind_from_forward = -apparent_wind_boat_frame.forward
        apparent_wind_angle = wrap_angle(atan2(wind_from_starboard, wind_from_forward))

    leeway_angle = None
    if course_through_water is not None:
        leeway_angle = wrap_angle(course_through_water - heading)

    return BoatVelocityState(
        velocity_through_water_enu=velocity_through_water_enu,
        velocity_over_ground_enu=velocity_over_ground_enu,
        velocity_through_water_boat_frame=velocity_through_water_boat_frame,
        velocity_over_ground_boat_frame=velocity_over_ground_boat_frame,
        apparent_current_velocity_boat_frame=apparent_current_boat_frame,
        apparent_wind_velocity_boat_frame=apparent_wind_boat_frame,
        apparent_wind_speed=apparent_wind_speed,
        apparent_wind_angle=apparent_wind_angle,
        course_through_water=course_through_water,
        leeway_angle=leeway_angle,
    )


# calculate_target_velocities(ENUVector(0.0, 0.0), 0.0, 0.0)
# # Expected: (ENUVector(0.0, 0.0), ENUVector(0.0, 0.0), None)

# calculate_target_velocities(ENUVector(0.0, 0.5), 0.0, 0.0)
# # Expected: (ENUVector(0.0, 0.0), ENUVector(0.0, 0.5), None)

# calculate_target_velocities(ENUVector(0.5, 0.0), 0.0, 0.0)
# # Expected: ValueError

if __name__ == "__main__":
    print(calculate_target_velocities(
        current=ENUVector(1.0, 0.0),
        target_COG=0.0,
        boat_water_speed=2.0,
    ))

    try:
        calculate_target_velocities(
            current=ENUVector(0.0, 0.0),
            target_COG=0.0,
            boat_water_speed=float("nan"),
        )
    except ValueError as error:
        print(f"Expected rejection: {error}")
    else:
        raise AssertionError("NaN speed should have been rejected")


