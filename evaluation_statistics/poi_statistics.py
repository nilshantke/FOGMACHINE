from scene_graph_generator.scene_graph import SceneGraph
import pandas as pd
from pathlib import Path

def get_number_of_pois(scene_graph) -> int:
    """Return number of POIs, excluding sidewalks and depots."""
    return sum(
        1
        for _, data in scene_graph.nodes(data=True)
        if data.get("type") not in {"side_walk", "depot"}
    )

def get_number_of_sidewalk_nodes(scene_graph: SceneGraph) -> int:
    """Return the number of sidewalks in the given scene  graph"""
    return sum(1 for _, data in scene_graph.nodes(data=True)
        if data.get("type") == "side_walk")

def get_number_of_spawns_per_day(gt_objects_path: str | Path) -> float:
    """
    Read gt_objects.csv and return the average number of spawns per day.

    Args:
        gt_objects_path: Path to the ground-truth objects CSV.

    Returns:
        Average number of spawns per day (float).
    """
    df = pd.read_csv(gt_objects_path)

    if "spawn_time" not in df.columns:
        raise ValueError("CSV must contain a 'spawn_time' column.")

    # total spawns
    n_spawns = len(df)

    # determine number of days from max spawn_time
    max_time = df["spawn_time"].max()
    n_days = int(max_time // 86400) + 1   # 86400 sec = 1 day

    return n_spawns / n_days

def get_spawns_per_poi(gt_objects_path: str | Path, number_of_pois: int) -> float:
    """
    Compute the average number of spawns per POI per day.

    Args:
        gt_objects_path: Path to the ground-truth objects CSV.
        number_of_pois:  Total number of POIs in the scene graph.

    Returns:
        Average number of spawns per POI per day.
    """
    avg_spawns_per_day = get_number_of_spawns_per_day(gt_objects_path)
    return avg_spawns_per_day / number_of_pois


def get_spawns_per_sidewalk_node(gt_objects_path: str | Path, scene_graph: SceneGraph) -> float:
    """
    Compute the average number of spawns per sidewalk_node per day.

    Args:
        gt_objects_path: Path to the ground-truth objects CSV.
        number_of_sidwalknodes:  Total number of sidwalk nodes in the scene graph.

    Returns:
        Average number of spawns per sidewalk node per day.
    """
    avg_spawns_per_day = get_number_of_spawns_per_day(gt_objects_path)
    return avg_spawns_per_day / get_number_of_sidewalk_nodes(scene_graph)