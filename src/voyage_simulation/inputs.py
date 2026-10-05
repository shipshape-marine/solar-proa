from dataclasses import dataclass
from math import atan2, cos, hypot, pi, radians, sin, sqrt
from typing import Optional


CoefficientTable = list[tuple[float, float]]

EARTH_RADIUS = 6371008.8    # In metres

@dataclass(frozen=True)
class NavInput:
    """
    Geographic navigation inputs.

    Latitude and longitude are geographic coordinates in degrees,
    not ENU coordinates.


    """

    current_latitude: float
    current_longitude: float
    target_latitude: float
    target_longitude: float
    arrival_tolerance: float = 0.0

    def distance_to_target(self) -> float:
        """Return the great-circle distance in metres. Uses the Haversine Formula."""

        current_latitude_rad = radians(self.current_latitude)
        current_longitude_rad = radians(self.current_longitude)
        target_latitude_rad = radians(self.target_latitude)
        target_longitude_rad = radians(self.target_longitude)

        latitude_difference = target_latitude_rad - current_latitude_rad
        longitude_difference = target_longitude_rad - current_longitude_rad

        haversine_value = sin(latitude_difference / 2.0) ** 2 + (
            cos(current_latitude_rad)
            * cos(target_latitude_rad)
            * sin(longitude_difference / 2.0) ** 2
        )
        haversine_value = min(1.0, max(0.0, haversine_value))   # in case of floating point errors

        central_angle = 2.0 * atan2(sqrt(haversine_value), sqrt(1.0 - haversine_value))
        return EARTH_RADIUS * central_angle


    def target_COG(self) -> float:
        """
        Return the initial target COG in **radians**.

        This is an Earth-frame compass angle measured clockwise
        from north.

        The value obtained is equivalent to the bearing from the current position to the target position.
        """

        if self.current_latitude == self.target_latitude and self.current_longitude == self.target_longitude:
            raise ValueError("Target COG is undefined when both positions are equal")

        current_latitude_rad = radians(self.current_latitude)
        current_longitude_rad = radians(self.current_longitude)
        target_latitude_rad = radians(self.target_latitude)
        target_longitude_rad = radians(self.target_longitude)

        longitude_difference = target_longitude_rad - current_longitude_rad
        east_component = sin(longitude_difference) * cos(target_latitude_rad)
        north_component = (
            cos(current_latitude_rad) * sin(target_latitude_rad)
            - sin(current_latitude_rad) * cos(target_latitude_rad) * cos(longitude_difference)
        )

        return atan2(east_component, north_component) % (2.0 * pi)  # convert to value between 0 and 2pi


    def has_arrived(self) -> bool:
        return self.distance_to_target() <= self.arrival_tolerance


@dataclass(frozen=True)
class EnvironmentInput:
    """
    Environmental velocities in the Earth ENU frame.

    wind_to_east and wind_to_north describe air velocity relative
    to the Earth.

    current_to_east and current_to_north describe water velocity
    relative to the Earth.

    Attributes:
        wind_to_east:
            East component of air ground-relative velocity, m/s.

        wind_to_north:
            North component of air ground-relative velocity, m/s.

        current_to_east:
            East component of water ground-relative velocity, m/s.

        current_to_north:
            North component of water ground-relative velocity, m/s.

        air_density:
            Air density, kg/m³.

        water_density:
            Water density, kg/m³.

        water_kinematic_viscosity:
            Water kinematic viscosity, m²/s.
    """

    wind_to_east: float
    wind_to_north: float
    current_to_east: float
    current_to_north: float

    air_density: float
    water_density: float
    water_kinematic_viscosity: float = None

    def wind_speed(self) -> float:
        return hypot(self.wind_to_east, self.wind_to_north)

    def wind_direction_to(self) -> Optional[float]:
        """Return the Earth-frame direction toward which the air moves."""

        if self.wind_speed() == 0.0:
            return None

        return atan2(self.wind_to_east, self.wind_to_north) % (2.0 * pi)

    def wind_direction_from(self) -> Optional[float]:
        """Return the Earth-frame direction from which the wind arrives."""

        direction_to = self.wind_direction_to()

        if direction_to is None:
            return None

        return (direction_to + pi) % (2.0 * pi)

    def current_speed(self) -> float:
        return hypot(self.current_to_east, self.current_to_north)

    def current_direction_to(self) -> Optional[float]:
        """Return the Earth-frame direction toward which the current moves."""

        if self.current_speed() == 0.0:
            return None

        return atan2(self.current_to_east, self.current_to_north) % (2.0 * pi)
    

@dataclass(frozen=True)
class SailInput:
    sail_height: float
    sail_width: float
    reefing_percentage: float

    lift_table: CoefficientTable
    drag_table: CoefficientTable

    def reefed_sail_height(self) -> float:
        return self.sail_height * (100.0 - self.reefing_percentage) / 100.0

    def sail_area(self) -> float:
        return self.reefed_sail_height() * self.sail_width

    # def lift_coefficient(self, apparent_wind_angle: float) -> float:
    #     """Look up lift using the absolute boat-relative apparent-wind angle."""

    #     return interpolate_table(self.lift_table, abs(apparent_wind_angle))

    # def drag_coefficient(self, apparent_wind_angle: float) -> float:
    #     """Look up drag using the absolute boat-relative apparent-wind angle."""

    #     return interpolate_table(self.drag_table, abs(apparent_wind_angle))


@dataclass(frozen=True)
class BoatInput:
    """
    Fixed RP2 geometry for one voyage simulation segment.

    All hull dimensions must correspond to the same equilibrium
    waterline and sailing load case at zero heel and zero pitch.

    Attributes:
        sails:
            Sail configurations used by the aerodynamic model.

        vaka_draft:
            Maximum vertical distance from the equilibrium waterline
            to the bottom of the vaka hull body, m.

        vaka_submerged_length:
            Fore-aft distance between the foremost and aftmost points
            of the submerged vaka hull body, projected onto the boat's
            forward axis, m. Used as the ITTC Reynolds-number length.

        vaka_wetted_surface_area:
            External surface area of the vaka hull body below the
            equilibrium waterline, m².

        ama_draft:
            Maximum vertical distance from the equilibrium waterline
            to the bottom of the ama hull body, m.

        ama_submerged_length:
            Fore-aft distance between the foremost and aftmost points
            of the submerged ama hull body, projected onto the boat's
            forward axis, m. Used as the ITTC Reynolds-number length.

        ama_wetted_surface_area:
            External surface area of the ama hull body below the
            equilibrium waterline, m².

        load_case:
            Identifier for the loading condition used to calculate
            the waterline and submerged geometry.

    Raises:
        ValueError: _description_
    """


    sails: tuple[SailInput, ...]

    vaka_draft: float
    vaka_submerged_length: float
    vaka_wetted_surface_area: float

    ama_draft: float
    ama_submerged_length: float
    ama_wetted_surface_area: float

    load_case: str
