from pathlib import Path
import pandas as pd
import ast
import pyproj
import plotly.express as px

from scene_graph_generator.scene_graph import SceneGraph

def create_observation_heatmap(scene_graph_path: Path = Path("configs/example/scene_graph_easy.json"),
                               nodes_observed_csv_path: Path = Path("results/example/run_00/nodes_observed.csv"),
                               save_as_html: bool = False):
    # Get node dictionary
    scene_graph = SceneGraph(scene_graph_path)
    nodes = scene_graph.nodes(data=True)

    # --- STEP 1: Convert projected coords to lat/lon ---
    # Adjust CRS if needed; guessing EPSG:3857 for now
    proj = pyproj.Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)

    node_coords = {}
    for nid, data in nodes:
        x, y = data["geometry"]["coordinates"]
        lon, lat = proj.transform(x, y)
        node_coords[nid] = {"lat": lat, "lon": lon}

    # --- STEP 2: Load observations ---
    df_obs = pd.read_csv(nodes_observed_csv_path)
    df_obs["observed_nodes"] = df_obs["observed_nodes"].apply(ast.literal_eval)

    # --- STEP 3: Count visits per node ---
    visit_counts = {}
    for observed_list in df_obs["observed_nodes"]:
        for node_id in observed_list:
            if node_id in node_coords:
                visit_counts[node_id] = visit_counts.get(node_id, 0) + 1

    # --- STEP 4: Merge data ---
    plot_data = []
    for nid, coords in node_coords.items():
        visits = visit_counts.get(nid, 0)
        plot_data.append({"node": nid, "lat": coords["lat"], "lon": coords["lon"], "visits": visits})

    df_plot = pd.DataFrame(plot_data)

    # --- STEP 5: Plot ---
    fig = px.scatter_mapbox(
        df_plot,
        lat="lat",
        lon="lon",
        size="visits",
        size_max=40,
        color="visits",
        color_continuous_scale="hot",
        hover_name="node",
        zoom=15
    )
    fig.update_layout(mapbox_style="carto-positron", margin={"r":0,"t":0,"l":0,"b":0})
    if save_as_html:
        fig.write_html("heatmap.html")
    else:
        fig.show()
