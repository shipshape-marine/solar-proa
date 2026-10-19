"""Calculate provisional hydrodynamic forces"""

from math import isfinite, log10, pi

from src.voyage_simulation.inputs import HullInput
from src.voyage_simulation.vector import BoatVector


def calculate_hull_lateral_force(
    boat_water_velocity: BoatVector,
    hull_draft: float,
    water_density: float,
) -> float:
    """Return one hull's provisional sideways force, N; starboard positive.

    Velocity is boat relative to water in starboard/forward axes, m/s.
    Draft is metres; density is kg/m^3. Zero draft represents a dry hull.

    Assumes steady forward motion, small leeway, negligible yaw, fixed
    upright immersion, and zero baseline side force at zero sway.
    Hull interaction, rudders, and other appendages are omitted.

    Equations:
        Y_v(U) = -0.5 * rho_w * pi * U * T**2  (Tonder, Engelbrecht, Versfeld Equation 56)
        b(u) = -Y_v(u) = 0.5 * rho_w * pi * u * T**2
        Y = -b(u) * v

    U is the source's nominal speed; u is the trial forward component.
    v is the starboard component, T is hull draft, and rho_w is density.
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


def calculate_total_hull_lateral_force(
    boat_water_velocity: BoatVector,
    vaka: HullInput,
    ama: HullInput,
    water_density: float,
) -> tuple[float, tuple[float, float]]:
    """Return total sideways force and (vaka, ama) contributions.

    Forces are in newtons, positive toward starboard.
    Velocity is boat relative to water, m/s; hull drafts are metres;
    water density is kg/m^3.

    Assumes both hulls experience the same velocity and neglects
    hull interaction. Excludes forward resistance and rudders.
    """
    vaka_force = calculate_hull_lateral_force(
        boat_water_velocity=boat_water_velocity,
        hull_draft=vaka.draft,
        water_density=water_density,
    )

    ama_force = calculate_hull_lateral_force(
        boat_water_velocity=boat_water_velocity,
        hull_draft=ama.draft,
        water_density=water_density,
    )

    return vaka_force + ama_force, (vaka_force, ama_force)


def calculate_hull_skin_friction(
    boat_water_velocity: BoatVector,
    submerged_length: float,
    wetted_surface_area: float,
    water_density: float,
    water_kinematic_viscosity: float,
) -> float:
    """Return one hull's provisional skin-friction magnitude in newtons.

    Boat water-relative velocity is in m/s; length is m; area is m^2;
    density is kg/m^3; kinematic viscosity is m^2/s.
    A dry hull uses zero length and zero wetted area.

    ITTC 1957 Equations:
        Re = u * L / nu
        C_f = 0.075 / (log10(Re) - 2)**2
        R_f = 0.5 * rho_w * u**2 * S * C_f

    Uses forward component u as the V1 small-leeway approximation.
    Form, wave, and appendage resistance are omitted.
    Low-Reynolds applicability/refinement remains kept in view.

    Zero forward speed returns zero before logarithms.
    Re=100 is rejected; calculated Re and resistance must be finite.

    TODO: Determine how to handle low speeds that cause Re to approach 100. 
        (Large spike in force magnitude)
    """
    forward_speed = boat_water_velocity.forward

    for name, value in (
        ("forward_speed", forward_speed),
        ("submerged_length", submerged_length),
        ("wetted_surface_area", wetted_surface_area),
        ("water_density", water_density),
        ("water_kinematic_viscosity", water_kinematic_viscosity),
    ):
        if not isfinite(value):
            raise ValueError(f"{name} must be finite")

    if forward_speed < 0.0:
        raise ValueError("Reverse motion is outside this friction model")

    if submerged_length < 0.0 or wetted_surface_area < 0.0:
        raise ValueError("Hull length and wetted area must be nonnegative")

    if water_density <= 0.0:
        raise ValueError("water_density must be positive")

    if water_kinematic_viscosity <= 0.0:
        raise ValueError("water_kinematic_viscosity must be positive")

    if (submerged_length == 0.0) != (wetted_surface_area == 0.0):
        raise ValueError("Hull length and wetted area must both be positive or both zero")

    if forward_speed == 0.0 or wetted_surface_area == 0.0:
        return 0.0

    reynolds_number = (
        forward_speed * submerged_length / water_kinematic_viscosity
    )

    if not isfinite(reynolds_number) or reynolds_number <= 0.0:
        raise ValueError("Calculated Reynolds number must be finite and positive")

    denominator = (log10(reynolds_number) - 2.0) ** 2

    if denominator == 0.0:
        raise ValueError("ITTC friction formula is singular at Re = 100")

    friction_coefficient = 0.075 / denominator

    resistance = (0.5
        * water_density
        * forward_speed**2
        * wetted_surface_area
        * friction_coefficient
    )

    if not isfinite(resistance):
        raise ValueError("Calculated skin-friction resistance must be finite")

    return resistance


def calculate_total_hull_friction(
    boat_water_velocity: BoatVector,
    vaka: HullInput,
    ama: HullInput,
    water_density: float,
    water_kinematic_viscosity: float,
) -> tuple[float, tuple[float, float]]:
    """Return total skin friction and (vaka, ama) contributions in newtons.

    Resistances are nonnegative magnitudes; apply the backward sign when
    assembling the hull-force vector. Velocity is boat relative to water,
    m/s; hull lengths are m and wetted areas m^2; density is kg/m^3 and
    kinematic viscosity is m^2/s. Draft is not used for skin friction.

    Assumes independent upright hulls experiencing the same velocity.
    Despite the shorter name, this includes skin friction only: form,
    wave, appendage resistance and hull interaction are omitted.
    """
    vaka_resistance = calculate_hull_skin_friction(
        boat_water_velocity=boat_water_velocity,
        submerged_length=vaka.submerged_length,
        wetted_surface_area=vaka.wetted_surface_area,
        water_density=water_density,
        water_kinematic_viscosity=water_kinematic_viscosity,
    )

    ama_resistance = calculate_hull_skin_friction(
        boat_water_velocity=boat_water_velocity,
        submerged_length=ama.submerged_length,
        wetted_surface_area=ama.wetted_surface_area,
        water_density=water_density,
        water_kinematic_viscosity=water_kinematic_viscosity,
    )

    return (
        vaka_resistance + ama_resistance,
        (vaka_resistance, ama_resistance),
    )


def calculate_total_hull_forces(
    boat_water_velocity: BoatVector,
    vaka: HullInput,
    ama: HullInput,
    water_density: float,
    water_kinematic_viscosity: float,
) -> tuple[BoatVector, tuple[BoatVector, BoatVector]]:
    """Return the combined hull force and ordered (vaka, ama) force vectors.

    Forces are in newtons: starboard positive and forward positive.
    Velocity is boat relative to water, m/s; hull geometry uses m and
    m^2; density is kg/m^3 and kinematic viscosity is m^2/s.

    Combines provisional linear sideways force and skin friction.
    Assumes steady forward motion, small leeway, independent upright
    hulls, and negligible yaw. Rudders, form resistance, wave resistance,
    and hull interaction are omitted.
    """
    total_lateral, (vaka_lateral, ama_lateral) = calculate_total_hull_lateral_force(
        boat_water_velocity=boat_water_velocity,
        vaka=vaka,
        ama=ama,
        water_density=water_density,
    )

    total_friction, (vaka_friction, ama_friction) = calculate_total_hull_friction(
        boat_water_velocity=boat_water_velocity,
        vaka=vaka,
        ama=ama,
        water_density=water_density,
        water_kinematic_viscosity=water_kinematic_viscosity,
    )

    total_force = BoatVector(
        starboard=total_lateral,
        forward=-total_friction,
    )

    vaka_force = BoatVector(
        starboard=vaka_lateral,
        forward=-vaka_friction,
    )

    ama_force = BoatVector(
        starboard=ama_lateral,
        forward=-ama_friction,
    )

    return total_force, (vaka_force, ama_force)
