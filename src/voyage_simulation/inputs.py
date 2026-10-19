from dataclasses import dataclass
from math import atan2, cos, hypot, isfinite, pi, radians, sin, sqrt
from typing import Optional

from src.voyage_simulation.vector import ENUVector


CoefficientTable = list[tuple[float, float]]

EARTH_RADIUS = 6371008.8    # In metres


def validate_coefficient_table(
    table: CoefficientTable,
    *,
    name: str,
    require_nonnegative: bool = False,
) -> None:
    """Validate the angle and coefficient values in a sail table."""
    # Each table needs at least two points for interpolation.
    if not isinstance(table, (list, tuple)) or len(table) < 2:
        raise ValueError(f"{name} must contain at least two rows")

    previous_angle = None

    for index, row in enumerate(table):
        # Each row contains an absolute AWA in radians and a coefficient.
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise ValueError(f"{name}[{index}] must contain angle and coefficient")

        angle, coefficient = row

        try:
            finite = isfinite(angle) and isfinite(coefficient)
        except (TypeError, ValueError, OverflowError):
            finite = False

        if not finite:
            raise ValueError(f"{name}[{index}] must contain finite numbers")

        if not 0.0 <= angle <= pi:
            raise ValueError(f"{name} angles must be between 0 and pi radians")

        # Duplicate or decreasing angles would make lookup ambiguous.
        if previous_angle is not None and angle <= previous_angle:
            raise ValueError(f"{name} angles must be strictly increasing")

        # Negative lift coefficients are valid, including ORC's 180° value.
        # Drag coefficients must be zero or positive.
        if require_nonnegative and coefficient < 0.0:
            raise ValueError(f"{name} coefficients must be nonnegative")

        previous_angle = angle


def interpolate_table(
    table: CoefficientTable,
    angle: float,
    *,
    name: str = "coefficient_table",
    require_nonnegative: bool = False,
) -> float:
    """Return the coefficient at an absolute AWA in radians."""
    # Recheck because the table lists can be changed after construction.
    validate_coefficient_table(
        table,
        name=name,
        require_nonnegative=require_nonnegative,
    )

    if not isfinite(angle):
        raise ValueError("Apparent-wind angle must be finite")

    if not table[0][0] <= angle <= table[-1][0]:
        raise ValueError(f"Apparent-wind angle is outside {name} coverage")

    for lower, upper in zip(table, table[1:]):
        lower_angle, lower_coefficient = lower
        upper_angle, upper_coefficient = upper

        # no interpolation needed
        if angle == lower_angle:
            return lower_coefficient

        if angle < upper_angle:
            fraction = (angle - lower_angle) / (upper_angle - lower_angle)
            difference = upper_coefficient - lower_coefficient
            return lower_coefficient + fraction * difference

    # final case: angle == final table angle
    return table[-1][1]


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
    arrival_radius: float = 0.0 # determine if target has been reached

    def __post_init__(self) -> None:
        """Validate navigation inputs when the dataclass is constructed."""

        coordinates = (
            ("current_latitude", self.current_latitude, 90.0),
            ("current_longitude", self.current_longitude, 180.0),
            ("target_latitude", self.target_latitude, 90.0),
            ("target_longitude", self.target_longitude, 180.0),
        )

        for name, value, limit in coordinates:
            if not isfinite(value):
                raise ValueError(f"{name} must be finite")

            if not -limit <= value <= limit:
                raise ValueError(
                    f"{name} must be between {-limit} and {limit} degrees"
                )

        if not isfinite(self.arrival_radius):
            raise ValueError("arrival_radius must be finite")

        if self.arrival_radius < 0.0:
            raise ValueError("arrival_radius cannot be negative")


    def current_position(self) -> tuple[float, float]:
        return self.current_latitude, self.current_longitude


    def target_position(self) -> tuple[float, float]:
        return self.target_latitude, self.target_longitude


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
        return self.distance_to_target() <= self.arrival_radius


@dataclass(frozen=True)
class EnvironmentInput:
    """
    Environmental velocities in the Earth ENU frame.

    wind_to_east and wind_to_north describe air velocity relative to the Earth.

    current_to_east and current_to_north describe water velocity relative to the Earth.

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
    water_kinematic_viscosity: float

    def __post_init__(self) -> None:
        """Validate environmental properties."""

        velocity_components = (
            ("wind_to_east", self.wind_to_east),
            ("wind_to_north", self.wind_to_north),
            ("current_to_east", self.current_to_east),
            ("current_to_north", self.current_to_north),
        )

        for name, value in velocity_components:
            if not isfinite(value):
                raise ValueError(f"{name} must be finite")

        material_properties = (
            ("air_density", self.air_density),
            ("water_density", self.water_density),
            ("water_kinematic_viscosity", self.water_kinematic_viscosity),
        )

        for name, value in material_properties:
            if value is None or not isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")


    def wind_speed(self) -> float:
        return hypot(self.wind_to_east, self.wind_to_north)

    def wind_vector(self) -> ENUVector:
        """Return the Earth-relative air velocity in east/north axes, m/s."""
        return ENUVector(
            east=self.wind_to_east,
            north=self.wind_to_north,
        )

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

    def current_vector(self) -> ENUVector:
        """Return the Earth-relative current velocity in east/north axes, m/s."""
        return ENUVector(
            east=self.current_to_east,
            north=self.current_to_north,
        )

    def current_direction_to(self) -> Optional[float]:
        """Return the Earth-frame direction toward which the current moves."""

        if self.current_speed() == 0.0:
            return None

        return atan2(self.current_to_east, self.current_to_north) % (2.0 * pi)
    

@dataclass(frozen=True)
class CoefficientProvenance:
    """Origin and declared qualifications of a coefficient file.

    The hash identifies the original file bytes, not subsequently edited
    in-memory tables. The source dictionary remains mutable.
    """

    dataset: str | None
    source_file: str
    source_sha256: str
    source: dict[str, object]
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class SailInput:
    sail_height: float
    sail_width: float
    reefing_percentage: float

    lift_table: CoefficientTable
    drag_table: CoefficientTable
    coefficient_provenance: CoefficientProvenance | None = None

    def __post_init__(self) -> None:
        """Validate sail dimensions, reefing, and coefficient tables."""

        dimensions = (
            ("sail_height", self.sail_height),
            ("sail_width", self.sail_width),
        )

        for name, value in dimensions:
            if not isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")

        if not isfinite(self.reefing_percentage):
            raise ValueError("reefing_percentage must be finite")

        if not 0.0 <= self.reefing_percentage <= 100.0:
            raise ValueError("reefing_percentage must be between 0 and 100")

        validate_coefficient_table(
            self.lift_table,
            name="lift_table",
        )
        validate_coefficient_table(
            self.drag_table,
            name="drag_table",
            require_nonnegative=True,
        )

    def reefed_sail_height(self) -> float:
        return self.sail_height * (100.0 - self.reefing_percentage) / 100.0

    def sail_area(self) -> float:
        return self.reefed_sail_height() * self.sail_width

    def lift_coefficient(self, apparent_wind_angle: float) -> float:
        """Look up signed lift using the absolute apparent-wind angle."""
        return interpolate_table(
            self.lift_table, 
            abs(apparent_wind_angle), 
            name="lift_table"
        )

    def drag_coefficient(self, apparent_wind_angle: float) -> float:
        """Look up drag using the absolute apparent-wind angle."""
        return interpolate_table(
            self.drag_table,
            abs(apparent_wind_angle),
            name="drag_table",
            require_nonnegative=True
        )


@dataclass(frozen=True)
class HullInput:
    """Fixed immersed geometry of one hull for the selected load case.

    Geometry must use the selected upright waterline, at zero heel and
    pitch, excluding rudders and other appendages.

    Attributes:
        draft: Maximum depth of the external hull below the waterline, m.
        submerged_length: Fore-aft extent of the submerged hull along
            the boat's forward axis, m; used as the ITTC reference length.
        wetted_surface_area: External hull surface below the waterline,
            m^2; excludes artificial waterline clipping caps.

    An immersed hull requires all three values to be positive; a dry
    hull uses all zeros. Validation does not verify flotation or provenance.
    Water properties and trial velocities are supplied separately.
    """

    draft: float
    submerged_length: float
    wetted_surface_area: float

    def __post_init__(self) -> None:
        """Validate finite, nonnegative, consistently immersed geometry."""
        properties = (
            ("draft", self.draft),
            ("submerged_length", self.submerged_length),
            ("wetted_surface_area", self.wetted_surface_area),
        )

        for name, value in properties:
            if not isfinite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and nonnegative")

        zero_values = tuple(value == 0.0 for _, value in properties)

        if any(zero_values) and not all(zero_values):
            raise ValueError(
                "Hull geometry must be all positive for an immersed hull "
                "or all zero for a dry hull"
            )


@dataclass(frozen=True)
class BoatInput:
    """Fixed sails and hull geometry for one voyage simulation segment.

    vaka and ama are HullInput objects for the same upright waterline
    and sailing load case. At least one hull must be immersed.
    load_case identifies the loading condition used to derive the geometry.

    Validation does not verify flotation or the geometry's load-case origin.
    """

    sails: tuple[SailInput, ...]
    vaka: HullInput
    ama: HullInput

    def __post_init__(self) -> None:
        """Validate the hull input values."""
        for name, hull in (("vaka", self.vaka), ("ama", self.ama)):
            if not isinstance(hull, HullInput):
                raise ValueError(f"{name} must be a HullInput")

        if self.vaka.draft == 0.0 and self.ama.draft == 0.0:
            raise ValueError("At least one hull must be immersed")
