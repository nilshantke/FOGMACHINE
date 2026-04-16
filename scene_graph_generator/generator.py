
import argparse
import matplotlib
matplotlib.use('TkAgg')  # interactive backend for window display
import matplotlib.pyplot as plt
from shapely.geometry import LineString, Point, box, Polygon
from shapely.ops import nearest_points
from shapely.geometry import mapping  # <--- for GeoJSON conversion
import json
import geopandas as gpd
import contextily as ctx

from shapely.geometry import shape
from pathlib import Path
import sys

# add project root to sys.path to import helper
sys.path.append(str(Path(__file__).resolve().parents[1]))
from des4sg.simulation_config import SimulationConfig
from scene_graph_generator.scene_graph import SceneGraph


def _make_bbox_polygon(center_x, center_y, distance_m, norm):
    """Return a Shapely polygon in EPSG:3857 representing the bounding region."""
    if norm == 'linf':
        return box(center_x - distance_m, center_y - distance_m,
                   center_x + distance_m, center_y + distance_m)
    elif norm == 'l2':
        return Point(center_x, center_y).buffer(distance_m)
    elif norm == 'l1':
        return Polygon([
            (center_x,            center_y + distance_m),
            (center_x + distance_m, center_y),
            (center_x,            center_y - distance_m),
            (center_x - distance_m, center_y),
        ])
    else:
        raise ValueError(f"Unknown norm '{norm}'. Choose from: l1, l2, linf")


def display_area_preview(latitude, longitude, distance_m, norm='linf'):
    """Display the area that will be used for scene graph construction."""
    # Create center point
    center = Point(longitude, latitude)
    center_gdf = gpd.GeoDataFrame({'geometry': [center]}, crs='EPSG:4326')
    center_proj = center_gdf.to_crs('EPSG:3857')

    center_x, center_y = center_proj.geometry.iloc[0].x, center_proj.geometry.iloc[0].y
    bbox = _make_bbox_polygon(center_x, center_y, distance_m, norm)
    bbox_gdf = gpd.GeoDataFrame({'geometry': [bbox]}, crs='EPSG:3857')

    # Plot
    fig, ax = plt.subplots(figsize=(12, 12))
    bbox_gdf.boundary.plot(ax=ax, color='red', linewidth=2,
                           label=f'Area boundary ({distance_m}m, {norm.upper()} norm)')
    center_proj.plot(ax=ax, color='blue', markersize=100, label='Center point', zorder=5)

    # Add basemap
    ctx.add_basemap(ax, source=ctx.providers.CartoDB.Positron, zoom=14)

    ax.set_title(f"Scene Graph Area Preview\nCenter: ({latitude:.6f}, {longitude:.6f}), norm={norm.upper()}")
    ax.legend()
    plt.tight_layout()
    output_file = 'area_preview.png'
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"Area preview saved to {output_file}. Center: ({latitude}, {longitude}), Radius: {distance_m}m, Norm: {norm.upper()}")
    plt.show(block=True)


def parse_args():
    parser = argparse.ArgumentParser(
        description='Generate a scene graph from OpenStreetMap data.'
    )
    parser.add_argument('latitude', type=float,
                        help='Center latitude in decimal degrees')
    parser.add_argument('longitude', type=float,
                        help='Center longitude in decimal degrees')
    parser.add_argument('distance_m', type=float,
                        help='Bounding radius in meters')
    parser.add_argument('--config', default='configs/karlsruhe_large',
                        dest='config_directory',
                        help='Path to simulation config directory (default: configs/karlsruhe_large)')
    parser.add_argument('--walk-node-frequency', type=int, default=20,
                        dest='walk_node_frequency_m',
                        help='Frequency of walk nodes in meters (default: 20)')
    parser.add_argument('--output', default='scene_graph_easy.json',
                        help='Output JSON file path (default: scene_graph_easy.json)')
    parser.add_argument('--norm', choices=['l1', 'l2', 'linf'], default='linf',
                        help='Distance norm for bounding box computation: '
                             'l1 (diamond), l2 (circle), linf (square, default)')
    parser.add_argument('--no-preview', action='store_true',
                        help='Skip saving the area preview image')
    return parser.parse_args()


args = parse_args()

# --- Load config ---
config_directory = Path(args.config_directory)
print(f"Loading simulation configuration from: {config_directory.joinpath('config.json')}")
with config_directory.joinpath('config.json').open() as config_file:
    config = SimulationConfig.from_json(config_file.read())

latitude = args.latitude
longitude = args.longitude
distance_m = args.distance_m
norm = args.norm
walk_node_frequency_m = args.walk_node_frequency_m
observation_radius = config.adr_observation_radius  # Observation radius from config

tags = {
    'building': [
        "yes", "residential", "university", "house", "detached", "apartments",
        "semidetached_house", "terrace", "industrial", "commercial", "school", "retail"
    ],
    'amenity': ["restaurant", "cafe", "bar", "pub", "fast_food"]
}

# --- 2. Display the area on a map ---
if not args.no_preview:
    print("Displaying area preview...")
    display_area_preview(latitude, longitude, distance_m, norm=norm)

# --- 3. Generate the scene graph ---
scene_graph = SceneGraph()
print("Generating scene graph...")
scene_graph.construct_scene_graph(
    latitude=latitude,
    longitude=longitude,
    rad_m=distance_m,
    tags=tags,
    walk_node_frequency_m=walk_node_frequency_m,
    norm=norm,
)
print("Scene graph generated.")
infos = scene_graph.get_basic_infos()
for line in infos["node_types_with_quantity"]:
    print(line)
scene_graph.save_to_json(args.output)
scene_graph.build_spatial_dependencies(observation_radius)

rec_scene_graph = SceneGraph(args.output)


rec_scene_graph.visualize()
