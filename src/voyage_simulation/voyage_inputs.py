import json
from datetime import datetime
from pathlib import Path

from src.voyage_simulation.inputs import BoatInput, EnvironmentInput
from src.voyage_simulation.voyage import VoyageInput


def load_voyage_inputs(
    path: str | Path,
    boat_input: BoatInput,
) -> tuple[VoyageInput, tuple[EnvironmentInput, ...]]:
    """Read a route and fixed conditions for each original waypoint leg.

    Args:
        path:
            JSON input file.
        boat_input:
            Previously prepared boat/load configuration.

    Returns:
        VoyageInput and one EnvironmentInput per prepared segment,
        in exactly the same order as voyage.segments.

    Raises:
        ValueError:
            Invalid route, environmental values, timestamp, or
            number of original-leg condition entries.

    JSON parsing, missing-field and filesystem errors propagate.
    No interpolation, extrapolation or default calm conditions are used.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    voyage = VoyageInput(
        waypoints=tuple(tuple(point) for point in data["waypoints"]),
        boat_input=boat_input,
        departure_time=datetime.fromisoformat(data["departure_time"]),
        maximum_segment_length=data["maximum_segment_length"],
        arrival_radius=data["arrival_radius"],
    )

    rows = data["conditions_by_leg"]
    expected_count = len(voyage.waypoints) - 1

    if len(rows) != expected_count:
        raise ValueError(
            "conditions_by_leg must contain exactly one entry "
            "per original waypoint leg."
        )

    conditions_by_leg = tuple(
        EnvironmentInput(**row)
        for row in rows
    )

    segment_environments = tuple(
        conditions_by_leg[segment.leg_index]
        for segment in voyage.segments
    )

    return voyage, segment_environments


