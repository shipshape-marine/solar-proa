"""Numerically solve a supplied two-component force residual."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

import numpy as np
from scipy.optimize import least_squares

from src.voyage_simulation.vector import BoatVector


@dataclass(frozen=True)
class EquilibriumResult:
    speed_through_water: float
    heading_offset: float
    residual: BoatVector
    force_balance_satisfied: bool
    optimizer_success: bool
    optimizer_status: int
    optimizer_message: str
    optimizer_nfev: int
    residual_evaluations: int


def solve_equilibrium(
    residual_function: Callable[[float, float], BoatVector],
    initial_guess: tuple[float, float],
    speed_bounds: tuple[float, float],
    heading_offset_bounds: tuple[float, float],
    *,
    force_scale: float = 100.0,
    force_tolerance: float = 1.0,
    max_nfev: int = 200,
    diff_step: float | None = None,
) -> EquilibriumResult:
    """Solve the bounded steady horizontal force equilibrium.

    State is ``(speed_through_water, heading_offset)`` in m/s and radians.
    The offset is positive clockwise from candidate CTW.
    During solving, heading is not wrapped to 0 - 2pi so that the 
    optimizer can adjust it smoothly without treating equivalent headings 
    near 0 and 2pi as far apart.

    The supplied `residual_function` callback handles navigation and converts the offset
    into absolute heading before calculating forces.
    The callback returns net boat-frame ``(starboard_force, forward_force)`` in Newtons.

    The solver minimises the two force residuals within the supplied bounds.
    It reports numerical optimizer status separately from whether the final,
    unscaled forces satisfy ``force_tolerance``.

    Force balance is checked independently of optimizer success.
    The caller must supply evaluable bounds and separately check
    navigation requirements and physical-model applicability.

    Args:
        residual_function:
            Callable taking speed (m/s) and heading offset from CTW (rad), returning net
            boat-frame (starboard, forward) forces in newtons.
        initial_guess:
            Initial (speed, heading offset), in m/s and radians.
        speed_bounds:
            Lower and upper speed bounds, m/s.
        heading_offset_bounds:
            Lower and upper unwrapped heading offset bounds, radians.
        force_scale:
            Fixed positive scale (N) used to normalise residuals.
        force_tolerance:
            Maximum absolute force residual allowed per component, N.
        max_nfev:
            Function-evaluation limit, excluding numerical Jacobian probes.
        diff_step:
            Relative Jacobian perturbation; None selects SciPy's default.

    Returns:
        EquilibriumResult:
            Candidate STW, heading offset from CTW, force residuals in newtons,
            separate force-tolerance and optimizer-status results, and
            evaluation counts. Total residual calls include Jacobian probes
            and the final check. The result does not contain absolute heading
    """
    if not isfinite(force_scale) or force_scale <= 0.0:
        raise ValueError("force_scale must be finite and positive")
    if not isfinite(force_tolerance) or force_tolerance <= 0.0:
        raise ValueError("force_tolerance must be finite and positive")
    if diff_step is not None and (not isfinite(diff_step) or diff_step <= 0.0):
        raise ValueError("diff_step must be finite and positive")
    if type(max_nfev) is not int or max_nfev <= 0:
        raise ValueError("max_nfev must be a positive integer")

    residual_evaluations = 0

    def physical_residual(state):
        nonlocal residual_evaluations
        residual_evaluations += 1

        forces = np.asarray(
            residual_function(float(state[0]), float(state[1])),
            dtype=float,
        )
        if forces.shape != (2,) or not np.all(np.isfinite(forces)):
            raise ValueError("Residual must contain two finite force components")
        return forces

    def scaled_residual(state):
        return physical_residual(state) / force_scale

    optimized = least_squares(
        scaled_residual,
        x0=initial_guess,
        bounds=(
            (speed_bounds[0], heading_offset_bounds[0]),
            (speed_bounds[1], heading_offset_bounds[1]),
        ),
        method="trf",
        loss="linear",
        jac="2-point",
        x_scale=(1.0, 0.1),
        diff_step=diff_step,
        max_nfev=max_nfev,
    )

    # Obtain the final forces in N for validation: the optimizer may stop because it cannot
    # improve further, not because the physical forces are sufficiently balanced.
    final_forces = physical_residual(optimized.x)

    return EquilibriumResult(
        speed_through_water=float(optimized.x[0]),
        heading_offset=float(optimized.x[1]),
        residual=BoatVector(
            float(final_forces[0]),
            float(final_forces[1]),
        ),
        force_balance_satisfied=bool(
            np.all(np.abs(final_forces) <= force_tolerance)
        ),
        optimizer_success=bool(optimized.success),
        optimizer_status=int(optimized.status),
        optimizer_message=str(optimized.message),
        optimizer_nfev=int(optimized.nfev),
        residual_evaluations=residual_evaluations,
    )