from math import atan2, cos, hypot, pi, sin
from typing import NamedTuple, Optional


class ENUVector(NamedTuple):
    """Two-dimensional vector in the Earth East-North-Up frame."""

    east: float
    north: float


class BoatVector(NamedTuple):
    """Two-dimensional vector in the boat Starboard-Forward-Up frame."""

    starboard: float
    forward: float


def compass_to_enu(magnitude: float, direction: float) -> ENUVector:
    """
    Convert a magnitude and compass direction into ENU components.
    Args:
        magnitude:
            Vector magnitude.
        direction:
            Compass direction in radians, measured clockwise from north.
    Returns:
        An ENUVector containing the east and north components.
    """

    if magnitude < 0.0:
        raise ValueError("Vector magnitude cannot be negative")

    east = magnitude * sin(direction)
    north = magnitude * cos(direction)
    return ENUVector(east, north)


def enu_to_compass(vector: ENUVector) -> tuple[float, Optional[float]]:
    """
    Convert ENU components into magnitude and compass direction.
    Args:
        vector:
            Vector in the Earth ENU coordinate frame.
    Returns:
        A tuple containing (magnitude, direction).

        Direction is in radians clockwise from north. Direction is None
        when the magnitude is zero.
    """

    magnitude = hypot(vector.east, vector.north)
    if magnitude == 0.0:
        return 0.0, None

    direction = atan2(vector.east, vector.north) % (2.0 * pi)
    return magnitude, direction


def earth_to_boat(vector: ENUVector, heading: float) -> BoatVector:
    """
    Transform a vector defined in the Earth ENU coordinate frame into a vector in the boat coordinate frame.
    Args:
        vector:
            Vector in the Earth ENU coordinate frame.
        heading:
            Heading of the boat in radians, clockwise from north.
    Returns:
        A BoatVector containing the starboard and forward components.
    """

    starboard = vector.east * cos(heading) - vector.north * sin(heading)
    forward = vector.east * sin(heading) + vector.north * cos(heading)

    return BoatVector(starboard, forward)


def boat_to_earth(vector: BoatVector, heading: float) -> ENUVector:
    """
    Transform a vector defined in boat-relative coordinates into the Earth ENU coordinate frame.
    Args:
        vector:
            Vector in the boat Starboard-Forward-Up coordinate frame.
        heading:
            Boat heading in radians clockwise from north.
    Returns:
        An ENUVector containing the east and north components.
    """

    east = vector.starboard * cos(heading) + vector.forward * sin(heading)
    north = -vector.starboard * sin(heading) + vector.forward * cos(heading)

    return ENUVector(east, north)


def wrap_angle(angle: float) -> float:
    """
    Wrap a signed angular difference into the interval [-pi, pi).

    This is intended for boat-relative angles such as leeway.
    """

    return (angle + pi) % (2.0 * pi) - pi
