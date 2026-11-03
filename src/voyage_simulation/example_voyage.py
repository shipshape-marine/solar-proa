"""Run a synthetic, JSON-driven RP2 voyage assessment.

Run from the repository root:
    python -B -m src.voyage_simulation.example_voyage

This demonstrates the provisional model, not validated RP2 performance.
"""

import json
from pathlib import Path

from src.voyage_simulation.coefficients import load_coefficient_dataset
from src.voyage_simulation.example_simulation import print_leg_navigation
from src.voyage_simulation.hull_inputs import load_hull_inputs
from src.voyage_simulation.inputs import BoatInput, SailInput
from src.voyage_simulation.voyage import VoyageResult, simulate_voyage
from src.voyage_simulation.voyage_inputs import load_voyage_inputs


def main() -> VoyageResult:
    """Run the supplied synthetic fixture and return all attempted results."""
    module_directory = Path(__file__).resolve().parent
    repository_directory = module_directory.parents[1]

    design_path = repository_directory / "constant/boat/rp2.json"
    hull_path = (
        module_directory / "mock_inputs/rp2.closehaul.hulls.test.json"
    )
    coefficient_path = module_directory / "constants/coefficients.json"
    voyage_path = module_directory / "mock_inputs/voyage.test2.json"

    design = json.loads(design_path.read_text(encoding="utf-8"))
    hulls = load_hull_inputs(hull_path)
    coefficients = load_coefficient_dataset(coefficient_path)

    # Design dimensions: millimetres → metres.
    # Two unreefed sails; provisional coefficients assume suitable trim.
    sails = tuple(
        SailInput(
            sail_height=design["sail_height"] / 1000.0,
            sail_width=design["sail_width"] / 1000.0,
            reefing_percentage=0.0,
            lift_table=coefficients.lift_table,
            drag_table=coefficients.drag_table,
            coefficient_provenance=coefficients.provenance,
        )
        for _ in range(2)
    )
    boat = BoatInput(
        sails=sails,
        vaka=hulls["vaka"],
        ama=hulls["ama"],
    )

    voyage, environments = load_voyage_inputs(voyage_path, boat)

    print("Synthetic conditions; exploratory model—not validated performance.")
    print(f"Voyage input: {voyage_path}")
    print(f"Hull snapshot: {hull_path}")
    print(f"Coefficient dataset: {coefficients.provenance.dataset}")
    print(f"Departure (UTC): {voyage.departure_time.isoformat()}")

    result = simulate_voyage(
        voyage_input=voyage,
        segment_environments=environments,
        maximum_speed=8.0,  # Numerical cap, not vessel capability.
        speed_margin=0.01,
        heading_margin=0.01,
        force_scale=100.0,
        force_tolerance=1.0,
        max_nfev=200,
    )

    print(f"Complete: {result.is_complete}")
    print(
        f"Attempted segments: {len(result.segment_results)}"
        f"/{len(voyage.segments)}"
    )

    for index, segment_result in enumerate(result.segment_results):
        segment = voyage.segments[index]
        print(
            f"Leg {segment.leg_index}, segment {segment.segment_index}: "
            f"{segment_result.status}"
        )

        print(f"  Model validity: {segment_result.model_validity}")
        print_leg_navigation(segment_result)

        if segment_result.start_time is not None:
            print(
                "  Start (UTC): "
                f"{segment_result.start_time.isoformat()}"
            )

        arrival = segment_result.estimated_arrival_time
        if arrival is not None:
            print(f"  Conditional arrival (UTC): {arrival.isoformat()}")

        duration = segment_result.duration_seconds
        if duration is not None:
            print(f"  Conditional duration: {duration:.1f} s")
        else:
            print("  Unresolved; later segments were not assessed.")
        print()

    if result.is_complete:
        print(f"Conditional voyage duration: {result.duration_seconds:.1f} s")
        print(
            "Conditional arrival (UTC): "
            f"{result.estimated_arrival_time.isoformat()}"
        )
    else:
        print("Complete-voyage ETA: unavailable")

    return result


if __name__ == "__main__":
    main()
