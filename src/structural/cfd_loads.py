"""
Sail loads from the two-sail CFD (src/sail_cfd) for the mast and capsize checks.

Reads a report written by

    python -m src.sail_cfd pair --run-dir <sweep> --output <report>.json

and turns one of its rows (by default the best-drive trim) into the two
numbers the checks need in place of ISO 12215-10's N=1.2 at the sail
centroid:

- Mast: each sail's total aerodynamic force coefficient (lift and drag
  together, over that sail's own area: the unstayed mast takes the whole
  force whichever way it points) and its centre of pressure. The sail whose
  force times lever arm above the partner is larger sets the load.
- Capsize: the whole boat's heeling moment coefficient C_M, metres: the
  heeling moment about the sea surface over q times the combined sail
  area. It sums the two sails, the spars and the hull, deck and panels when
  the run modelled them, each at its own centre of pressure. The heeling
  moment is then 0.5 rho V^2 (2 A_sail) C_M.

Heights in the report are above the CFD's sea surface (report
'waterline_mm', the shipshape buoyancy waterline for the hull runs), not the
capsize check's heeling-axis estimate. The moment is taken about that
surface as the CFD gives it.

Wind speed: the coefficients are over the wind at the sails' centre of
area when the run used the log-law wind (report 'wind_profile'), which is
where ISO 12215-10 (7.1.2, Table 5 case b) defines its design apparent wind
too, and over the uniform wind otherwise. Either way the checks' wind speed
is read as the apparent wind at the sails.

Limits: the CFD is full sail, so reefing is refused; and it is one apparent
wind angle and trim, so the result holds for that point of sail only.
"""

import json
import math
from typing import Any, Dict, Optional

from .capsize_analysis import heeling_axis_level_mm

AIR_DENSITY = 1.2  # kg/m3, ISO 12215-10's value (0.72 = 0.5 * 1.2 * N 1.2)


def _row(report: Dict[str, Any], aft_rotation_deg: Optional[float]) -> Dict[str, Any]:
    rows = report['rows']
    if aft_rotation_deg is None:
        aft_rotation_deg = report['best']['aft_rotation_deg']
    for r in rows:
        if abs(r['aft_rotation_deg'] - aft_rotation_deg) < 1e-6:
            return r
    raise ValueError(f"no row with aft rotation {aft_rotation_deg} deg in the report "
                     f"(have {[r['aft_rotation_deg'] for r in rows]})")


def load_cfd_loads(path: str, params: Dict[str, Any],
                   aft_rotation_deg: Optional[float] = None) -> Dict[str, Any]:
    """
    Read a sail_cfd pair report and reduce one trim to mast and capsize loads.

    Args:
        path: Report JSON from `python -m src.sail_cfd pair --output`
        params: Design parameters (for the mast partner height, and the
            waterline when an older report doesn't record it)
        aft_rotation_deg: Which row; default the report's best-drive trim

    Returns:
        Dictionary with the mast load (force coefficient, CE level), the
        capsize heeling moment coefficient, and where they came from
    """
    with open(path) as f:
        report = json.load(f)
    row = _row(report, aft_rotation_deg)

    waterline_mm = report.get('waterline_mm')
    waterline_source = 'report'
    if waterline_mm is None:
        waterline_mm = heeling_axis_level_mm(params)
        waterline_source = 'heeling-axis estimate (report records none)'

    partner_mm = params.get('aka_base_level', 1406)
    sails = {}
    for name in ('fore', 'aft'):
        s = row[name]
        coefficient = math.hypot(s['c_drive'], s['c_heel'])
        level_mm = waterline_mm + 1000 * s['center_of_pressure_height_m']
        sails[name] = {
            'total_force_coefficient': coefficient,
            'center_of_pressure_height_m': s['center_of_pressure_height_m'],
            'ce_level_mm': level_mm,
            'moment_coefficient_about_partner_m': coefficient * (level_mm - partner_mm) / 1000,
        }
    mast_sail = max(sails, key=lambda n: sails[n]['moment_coefficient_about_partner_m'])

    # Heeling moment over q * combined sail area: sails are each over their own
    # (equal) area, so their mean; spars and hull are already over the combined area
    moment = sum(row[n]['c_heel'] * row[n]['center_of_pressure_height_m']
                 for n in ('fore', 'aft')) / 2
    parts = ['sails']
    for part in ('spars', 'hull'):
        p = row.get(part)
        if p:
            moment += p['c_heel'] * p['center_of_pressure_height_m']
            parts.append(part)
    heel = row['c_heel_total'] + sum(row[p]['c_heel'] for p in parts[1:])

    wind = report.get('wind_profile')
    return {
        'source': path,
        'apparent_wind_angle_deg': report['apparent_wind_angle_deg'],
        'sail_angle_deg': report['sail_angle_deg'],
        'fore_rotation_deg': row['fore_rotation_deg'],
        'aft_rotation_deg': row['aft_rotation_deg'],
        'mesh': report['mesh'],
        'wind': ('log law, coefficients over the wind at the sails\' centre of area '
                 f"({wind['reference_height_m']:.2f} m)" if wind else 'uniform'),
        'waterline_mm': waterline_mm,
        'waterline_source': waterline_source,
        'parts': parts,
        'sails': sails,
        'mast_sail': mast_sail,
        'mast_force_coefficient': sails[mast_sail]['total_force_coefficient'],
        'mast_ce_level_mm': sails[mast_sail]['ce_level_mm'],
        'heeling_force_coefficient': heel,
        'heeling_moment_coefficient_m': moment,
        'heeling_arm_m': moment / heel if heel else None,
        'convergence_warnings': report.get('convergence_warnings', []),
    }
