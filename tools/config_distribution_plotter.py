import json
import matplotlib.pyplot as plt
from pathlib import Path
import sys
from pathlib import Path


# add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parents[1]))
from des4sg.utils import get_pull_distribution_for_objects
from des4sg.simulation_config import SimulationConfig


def plot_arrival_distribution(json_file, poi_name, object_type, save_dir=None):
    """Plot the hourly arrival distribution for a given POI and object type and save as SVG."""

    # Load the JSON
    with open(json_file, "r") as f:
        data = json.load(f)

    pois = data.get("pois_for_semi_static_objects", [])
    poi = next((p for p in pois if p["name"] == poi_name), None)

    if poi is None:
        raise ValueError(f"POI with name '{poi_name}' not found in JSON.")

    obj = next((o for o in poi["arriving_objects"] if o["type"] == object_type), None)
    if obj is None:
        raise ValueError(f"Object type '{object_type}' not found for POI '{poi_name}'.")

    rates = obj["hourly_arrival_rate"]
    hours = list(range(len(rates)))

    # Plot
    plt.figure(figsize=(10, 5))
    plt.bar(hours, rates, width=0.8, align="center", alpha=0.7, edgecolor="black")
    plt.xticks(hours, [str(h) for h in hours])
    plt.xlabel("Hour of Day")
    plt.ylabel("Arrival Rate (per building per hour)")
    plt.title(f"Hourly Arrival Distribution\nPOI='{poi_name}' | Object='{object_type}'")
    plt.grid(axis="y", linestyle="--", alpha=0.5)

    # Save as scalable vector graphic
    if save_dir:
        save_dir = Path(save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{poi_name}_{object_type}_arrival_distribution.svg"
        save_path = save_dir / filename
        plt.savefig(save_path, format="svg", bbox_inches="tight")
        print(f"Saved plot to {save_path}")
    else:
        plt.show()

def plot_pull_distribution(json_file, poi_name, object_type, save_dir=None):
    """Plot the hourly pull distribution for a given POI and object type and save as SVG."""
    # load config
    with json_file.open() as config_file:
        config = SimulationConfig.from_json(config_file.read())
    pull_distributions = get_pull_distribution_for_objects(config)

    rates = pull_distributions[poi_name][object_type]

    hours = list(range(len(rates)))

    # Plot
    plt.figure(figsize=(10, 5))
    plt.bar(hours, rates, width=0.8, align="center", alpha=0.7, edgecolor="black")
    plt.xticks(hours, [str(h) for h in hours])
    plt.xlabel("Hour of Day")
    plt.ylabel(f"Pull on Object of type {object_type} from POI {poi_name}")
    plt.title(f"Normalized Hourly Pull Distribution\nPOI='{poi_name}' | Object='{object_type}'")
    plt.grid(axis="y", linestyle="--", alpha=0.5)

    # Save as scalable vector graphic
    if save_dir:
        save_dir = Path(save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{poi_name}_{object_type}_pull_distribution.svg"
        save_path = save_dir / filename
        plt.savefig(save_path, format="svg", bbox_inches="tight")
        print(f"Saved plot to {save_path}")
    else:
        plt.show()


if __name__ == "__main__":
    json_file = Path("configs/example/config.json")
    poi_name = "education"
    object_type = "bicycle"
    save_dir = Path("tools/plots")

    plot_pull_distribution(json_file, poi_name, object_type, save_dir)
