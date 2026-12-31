# Functions to calculate the solar position
# Credit: General Solar Position Calculations -- NOAA Global Monitoring Division


from datetime import datetime
import math

def _calculate_fractional_year(timestamp:datetime) -> float:
    """Return NOAA's fractional-year angle in radians for the supplied timestamp."""

    day_of_year = timestamp.timetuple().tm_yday

    decimal_hour = (
        timestamp.hour
        + timestamp.minute / 60
        + timestamp.second / 3600
        + timestamp.microsecond / 3_600_000_000
    )

    is_leap_year = (
        timestamp.year % 4 == 0
        and (
            timestamp.year % 100 != 0
            or timestamp.year % 400 == 0
        )
    )

    days_in_year = 366 if is_leap_year else 365

    return (
        2
        * math.pi
        / days_in_year
        * (day_of_year - 1 + (decimal_hour - 12) / 24)
    )


def _calculate_equation_of_time(fractional_year: float) -> float:
    """Return the approximate equation-of-time correction in minutes.

    fractional_year is the annual phase angle in radians."""
    return 229.18 * (
        0.000075
        + 0.001868 * math.cos(fractional_year)
        - 0.032077 * math.sin(fractional_year)
        - 0.014615 * math.cos(2 * fractional_year)
        - 0.040849 * math.sin(2 * fractional_year)
    )

def _calculate_solar_declination(fractional_year: float) -> float:
    """Return the approximate solar declination in radians.

    fractional_year is in radians. The Fourier coefficients follow the
    NOAA approximation used by this module."""
    return (
        0.006918
        - 0.399912 * math.cos(fractional_year)
        + 0.070257 * math.sin(fractional_year)
        - 0.006758 * math.cos(2 * fractional_year)
        + 0.000907 * math.sin(2 * fractional_year)
        - 0.002697 * math.cos(3 * fractional_year)
        + 0.001480 * math.sin(3 * fractional_year)
    )



def _calculate_solar_time_minutes(timestamp:datetime, longitude:float, eqtime:float) -> float:
    """Return local true solar time in minutes from civil time.

    timestamp must be timezone-aware; longitude is degrees east and eqtime
    is the equation-of-time correction in minutes."""
    utc_offset = timestamp.utcoffset()
    if utc_offset is None:
        raise ValueError("timestamp must be timezone-aware")
    timezone = utc_offset.total_seconds() / 3600
    time_offset = eqtime + 4 * longitude - 60 * timezone
    return (
        timestamp.hour * 60
        + timestamp.minute 
        + timestamp.second / 60 
        + time_offset
    )


def _calculate_solar_hour_angle(solar_time: float) -> float:
    """Return the solar hour angle in degrees from solar time in minutes."""

    return solar_time / 4 - 180


def _calculate_solar_zenith(hour_angle: float, latitude: float, solar_declination: float) -> float:
    """Return solar zenith in degrees.

    hour_angle, latitude and solar_declination are all supplied in radians.
    Zenith is measured from the upward vertical: 90 degrees is the horizon."""
    zenith_radians = math.acos(
        math.sin(latitude) * math.sin(solar_declination)
        + math.cos(latitude) * math.cos(solar_declination) * math.cos(hour_angle)
    )

    return math.degrees(zenith_radians)


def _calculate_solar_azimuth(hour_angle: float, latitude: float, solar_declination: float) -> float:
    """Return solar azimuth in degrees clockwise from true north.

    hour_angle, latitude and solar_declination are in radians. The horizontal
    direction follows the US Naval Observatory relationship. At numerical
    zenith, return north as a stable convention for undefined azimuth."""
    east_component = -math.cos(solar_declination) * math.sin(hour_angle)
    north_component = (
        math.cos(latitude) * math.sin(solar_declination)
        - math.sin(latitude)
        * math.cos(solar_declination)
        * math.cos(hour_angle)
    )

    horizontal_magnitude = math.hypot(east_component, north_component)

    # At the exact zenith, both horizontal components are zero, so azimuth is
    # undefined. Return north (0 degrees) as a stable convention.
    if horizontal_magnitude < 1e-12:
        return 0.0

    return math.degrees(math.atan2(east_component, north_component)) % 360


def _calculate_sun_vector_enu(
    latitude_deg: float,
    longitude_deg: float,
    timestamp: datetime,
) -> tuple[float, float, float]:
    """Return the observer-to-Sun unit vector as (east, north, up).

    latitude_deg and longitude_deg are degrees (longitude positive east);
    timestamp is timezone-aware. Public input checks belong to get_sun_vector."""
    fractional_year = _calculate_fractional_year(timestamp)
    equation_of_time = _calculate_equation_of_time(fractional_year)
    solar_declination = _calculate_solar_declination(fractional_year)

    solar_time = _calculate_solar_time_minutes(
        timestamp,
        longitude_deg,
        equation_of_time,
    )

    hour_angle_deg = _calculate_solar_hour_angle(solar_time)

    latitude = math.radians(latitude_deg)
    hour_angle = math.radians(hour_angle_deg)

    zenith_deg = _calculate_solar_zenith(
        hour_angle,
        latitude,
        solar_declination,
    )

    azimuth_deg = _calculate_solar_azimuth(
        hour_angle,
        latitude,
        solar_declination,
    )

    zenith = math.radians(zenith_deg)
    azimuth = math.radians(azimuth_deg)

    east_component = math.sin(zenith) * math.sin(azimuth)
    north_component = math.sin(zenith) * math.cos(azimuth)
    up_component = math.cos(zenith)

    return east_component, north_component, up_component


def get_sun_vector(
    latitude_deg: float,
    longitude_deg: float,
    timestamp: datetime,
) -> tuple[float, float, float]:
    """Return the observer-to-Sun unit vector in East-North-Up coordinates.

    latitude_deg must be between -90 and 90 degrees; longitude_deg between
    -180 and 180 degrees. timestamp must be timezone-aware. Invalid ranges
    or missing timezone information raise ValueError. Incoming sunlight
    travels opposite this vector. Boat-frame rotation is the caller's job."""
    if not -90 <= latitude_deg <= 90:
        raise ValueError("latitude must be between -90 and 90 degrees")

    if not -180 <= longitude_deg <= 180:
        raise ValueError("longitude must be between -180 and 180 degrees")

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")

    return _calculate_sun_vector_enu(
        latitude_deg,
        longitude_deg,
        timestamp,
    )

