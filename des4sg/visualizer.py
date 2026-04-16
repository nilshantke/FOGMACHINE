from dataclasses import dataclass

import matplotlib
matplotlib.use("Agg")   # must be called before importing pyplot
from matplotlib import pyplot as plt

import numpy as np
from des4sg.state_loader import StateLoader, get_simulation_state_at
from pathlib import Path
import networkx as nx
# visualization
import plotly.graph_objects as go
import geopandas as gpd
from shapely.geometry import shape
import json
from shapely.geometry import LineString, Point
import contextily as ctx
from des4sg.states import SimulationState
from scene_graph_generator.scene_graph import SceneGraph
from des4sg.utils import seconds_to_time, get_node_id_in_right_format

@dataclass(frozen=True)
class StyleSheet:
    # Color palette from LaTeX definitions (RGB converted to hex)
    palette1: str = "#66C2A5"  # RGB(102,194,165) - palette1
    palette2: str = "#FC8D62"  # RGB(252,141,98) - palette2
    palette3: str = "#8DA0CB"  # RGB(141,160,203) - palette3
    palette4: str = "#E78AC3"  # RGB(231,138,195) - palette4
    palette5: str = "#A6D854"  # RGB(166,216,84) - palette5
    palette6: str = "#FFD92F"  # RGB(255,217,47) - palette6
    palette7: str = "#E5C494"  # RGB(229,196,148) - palette7
    palette8: str = "#B3B3B3"  # RGB(179,179,179) - palette8
    
    # Semantic colors
    agent_color: str = "#2BBDD7"     # RGB(43,189,215) - agent
    place_color: str = "#78A7D5"     # RGB(120,167,213) - place
    object_color: str = "#E56B6D"    # RGB(229,107,109) - object
    poi_color: str = "#F7BB61"       # RGB(247,187,97) - poi
    bg_dark_emph: str = "#435063"    # RGB(67,80,99) - bgDarkEmph
    
    # Node colors by type (using semantic colors)
    building_color: str = "#F7BB61"    # poi color for buildings
    sidewalk_color: str = "#78A7D5"    # place color for sidewalks
    depot_color: str = "#A6D854"       # object color for depot
    
    # Node colors by state (using palette colors)
    node_never_observed_color: str = "#B3B3B3"  # palette8 - grey
    node_recent_observed_color: str = "#FC8D62"  # palette2 - orange-red
    node_old_observed_color: str = "#E78AC3"     # palette4 - pink
    node_default_color: str = "#B3B3B3"          # palette8 - grey
    node_occupied_color: str = "#A6D854"         # palette5 - green
    node_marked_color: str = "#8DA0CB"           # palette3 - purple-blue
    
    # Edge colors (using palette colors)
    access_edge_color: str = "#66C2A5"  # palette1 - teal
    other_edge_color: str = "#8DA0CB"   # palette3 - purple-blue
    
    # ADR colors (using agent color)
    adr_marker_color: str = "#2BBDD7"      # agent color
    adr_marker_edge_color: str = "#435063" # bgDarkEmph for contrast
    adr_path_color: str = "#435063"        # agent color
    
    # Sizes
    building_markersize: int = 60
    sidewalk_markersize: int = 60
    object_markersize: int = 20
    depot_markersize: int = 80
    adr_markersize: int = 20
    
    # lengths
    object_separation_length: int = 5  # meters between objects when inflating graph
    
    # Line widths and styles
    edge_linewidth: int = 2
    adr_path_linewidth: int = 1.5
    adr_marker_linewidth: int = 1
    
    # Alpha values
    other_edge_alpha: float = 0.8
    adr_path_alpha: float = 0.75
    
    # Fog parameters
    fog_decay_time: float = 3600.0  # Time in seconds after which fog is fully opaque (default: 1 hour)
    fog_color: tuple = (200, 200, 200)  # RGB color for fog overlay (light gray)
    fog_max_alpha: float = 0.85  # Maximum opacity of fog
    fog_resolution: float = 0.5  # Grid resolution in pixels per meter for fog interpolation

    @classmethod
    def create_custom(cls, **kwargs):
        """Create a custom stylesheet with overridden values."""
        return cls(**kwargs)

class Visualizer:
    def __init__(self, results_path = Path('results/example/run_00'), config_path=Path('configs/example')):
        self.results_path = results_path
        self.config_path = config_path

    def load_at_timestamp(self, timestamp):
        sim_state = get_simulation_state_at(results_path=self.results_path, config_path=self.config_path, timestamp=timestamp)

        time = sim_state.time
        self.scene_graph_gt = sim_state.gt_scene_graph
        self.scene_graph_obs = sim_state.observed_scene_graph
        self.adr_states = sim_state.adr_states


    def visualize_at_timestamp(self, timestamp, marked_node_id=None):
        """Visualizes the scene graph at a specific timestamp. If marked_node_id is provided, it highlights that node in magenta."""
        self.load_at_timestamp(timestamp)
        node_x, node_y, hover_texts, node_colors, node_occupancy, node_sizes = [], [], [], [], [], []

        # Prepare node data
        for node_id, data in self.scene_graph_gt.nodes(data=True):
            if "geometry" not in data:
                continue
            geom = shape(data["geometry"])
            geom_latlon = gpd.GeoSeries([geom], crs="EPSG:3857").to_crs("EPSG:4326").iloc[0]

            node_x.append(geom_latlon.x)
            node_y.append(geom_latlon.y)

            hover_text = f"<b>ID:</b> {node_id}<br>"
            hover_text += f"<b>Type:</b> {data.get('type', 'N/A')}<br>"
            hover_text += f"<b>Last Observed:</b> {data.get('last_observed', 'N/A')}<br>"
            hover_text += f"<b>Children:</b> {data.get('children', [])}"
            hover_texts.append(hover_text)

            # Node color and size logic
            node_type = data.get("type")
            if node_type == "side_walk":
                #gt occupied --> solid disk
                if len(data['children']) > 0:
                    if len(self.scene_graph_obs.nodes[node_id]['children']) > 0:
                        color = "grey"
                    else:
                        color = "red"
                #gt not occupied --> circle
                else:
                    if len(self.scene_graph_obs.nodes[node_id]['children']) > 0:
                        color = "orange"
                    else:
                        color = "grey"

                occupancy = True if len(data.get("children")) > 0 else False
                size = 5
            elif node_type == "depot":
                color = "green"
                # to display solid disk
                occupancy = True
                size = 7
            else:
                color = "yellow"
                # to display solid disk
                occupancy = True
                size = 5
            if marked_node_id is not None and node_id == marked_node_id:
                color = "magenta"  # Highlight the marked node in magenta
                size = 10  # Increase size for visibility
                

            node_colors.append(color)
            node_occupancy.append(occupancy)
            node_sizes.append(size)

        # Prepare edge data
        edge_x, edge_y = [], []
        edge_colors = []

        for u, v, data in self.scene_graph_gt.edges(data=True):
            if "geometry" not in data:
                continue
            geom = shape(data["geometry"])
            geom_latlon = gpd.GeoSeries([geom], crs="EPSG:3857").to_crs("EPSG:4326").iloc[0]

            x, y = geom_latlon.xy
            edge_x += list(x) + [None]  # None breaks line between segments
            edge_y += list(y) + [None]

            edge_colors.append("green" if data.get("relation") == "access_edge" else "blue")

        # Build figure
        fig = go.Figure()

        # Add edges
        fig.add_trace(go.Scattergeo(
            lon=edge_x,
            lat=edge_y,
            mode="lines",
            line=dict(width=1, color="blue"),
            opacity=0.5,
            showlegend=False
        ))

        marker_symbol =  [
            'circle' if occupied else 'circle-open'
            for occupied in node_occupancy
        ]

        # Add nodes
        fig.add_trace(go.Scattergeo(
            lon=node_x,
            lat=node_y,
            text=hover_texts,
            mode="markers",
            marker=dict(size=node_sizes,
                        color=node_colors,
                        symbol=marker_symbol,
                        line=dict(width=1.0, color=node_colors)),
            hoverinfo="text",
            showlegend=False
        ))

        # Layout settings
        fig.update_layout(
            title="Scene Graph Visualization (Plotly)",
            geo=dict(
                projection_type="mercator",
                showland=True,
                landcolor="rgb(229, 229, 229)",
                showcountries=False,
                showlakes=False,
                showocean=False,
                fitbounds="locations"
            ),
            margin=dict(l=0, r=0, t=30, b=0)
        )

        self.visualize_adrs(fig, timestamp)

        fig.show()

    def visualize_adrs(self, figure, timestamp):
        adr_x, adr_y, hover_texts, edge_x, edge_y = [], [], [], [], []

        for adr in self.adr_states:
            node_id = get_node_id_in_right_format(self.scene_graph_gt, adr.current_node)
            current_node_coordinates = self.scene_graph_gt.nodes[get_node_id_in_right_format(self.scene_graph_gt, node_id)]['geometry']['coordinates']
            if adr.current_edge is not None:
                currrent_edge = self.scene_graph_gt[get_node_id_in_right_format(self.scene_graph_gt, adr.current_edge[0])][get_node_id_in_right_format(self.scene_graph_gt, adr.current_edge[1])]
                coordinates = currrent_edge['geometry']['coordinates']
                if coordinates[0] != current_node_coordinates:
                    coordinates = list(reversed(coordinates))
                linestring = LineString(coordinates)
                total_length = linestring.length
                passed_distance = (timestamp - adr.node_exit_time) / adr.edge_travel_time * total_length
                position = linestring.interpolate(passed_distance)
            else:
                position = Point(current_node_coordinates[0], current_node_coordinates[1])

            # TODO: add hover text
            hover_text = f"<b>ADR_UUID:</b> {adr.adr_uuid}<br>"
            hover_texts.append(hover_text)

            geom_latlon = gpd.GeoSeries([Point(position.x, position.y)], crs="EPSG:3857").to_crs("EPSG:4326")
            adr_x.append(geom_latlon.geometry.x.values[0])
            adr_y.append(geom_latlon.geometry.y.values[0])

            if adr.path is not None:
                coordinates = [self.scene_graph_gt.nodes[node_id]['geometry']['coordinates'] for node_id in adr.path]
                coordinates_latlon = [gpd.GeoSeries([Point(point[0], point[1])], crs="EPSG:3857").to_crs("EPSG:4326") for point in coordinates]

                for point in coordinates_latlon:
                    edge_x.append(point.geometry.x.values[0])
                    edge_y.append(point.geometry.y.values[0])

                edge_x += [None]  # None breaks line between segments
                edge_y += [None]

        # Add adr paths
        figure.add_trace(go.Scattergeo(
            lon=edge_x,
            lat=edge_y,
            mode="lines",
            line=dict(width=1, color="blue"),
            opacity=0.5,
            showlegend=False
        ))

        # Add adrs
        figure.add_trace(go.Scattergeo(
            lon=adr_x,
            lat=adr_y,
            text=hover_texts,
            mode="markers",
            marker=dict(size=5,
                        color='green',
                        symbol='square'),
            hoverinfo="text",
            showlegend=False
        ))



class Renderer:
    def __init__(self, results_path = Path('results/example/run_00'), 
                 config_path=Path('configs/example'),
                focus_node_id=None,
                bbox=None,
                stylesheet: StyleSheet = None,
                observed: bool = False,
                foggy: bool = False
                ):
        self.results_path = results_path
        self.config_path = config_path
        self.focus_node_id = focus_node_id
        self.bbox = bbox  # (width, height) in meters
        self.stylesheet = stylesheet or StyleSheet()
        self.observed = observed
        self.foggy = foggy
        
        # state loader
        self.state_loader = StateLoader(results_path=self.results_path, config_path=self.config_path)
        
    def render_at_timestamp(self, timestamp: float):
        # load system state
        system_state = self.state_loader.load_at_timestamp(timestamp)
        
        # render system state
        image = self.render_system_state(system_state, timestamp=timestamp)
        
        # return image
        return image
    
    def render_adr(self, fig, ax, adr_state, system_state, timestamp=None):
        """Render a single ADR on the matplotlib axis."""
        
        # Get the ADR's current node
        node_id = get_node_id_in_right_format(system_state.gt_scene_graph, adr_state.current_node)
        
        current_node_data = system_state.gt_scene_graph.nodes.get(node_id)
        if not current_node_data or 'geometry' not in current_node_data:
            return
            
        current_node_coordinates = current_node_data['geometry']['coordinates']
        
        # Determine ADR position
        if adr_state.current_edge is not None and timestamp is not None:
            # ADR is on an edge - interpolate position based on timestamp
            try:
                edge_data = system_state.gt_scene_graph[
                    get_node_id_in_right_format(system_state.gt_scene_graph, adr_state.current_edge[0])
                ][
                    get_node_id_in_right_format(system_state.gt_scene_graph, adr_state.current_edge[1])
                ]
                
                coordinates = edge_data['geometry']['coordinates']
                if coordinates[0] != current_node_coordinates:
                    coordinates = list(reversed(coordinates))
                
                linestring = LineString(coordinates)
                total_length = linestring.length
                
                # Calculate actual position based on timestamp and travel time
                if hasattr(adr_state, 'node_exit_time') and hasattr(adr_state, 'edge_travel_time') and adr_state.edge_travel_time > 0:
                    progress_ratio = (timestamp - adr_state.node_exit_time) / adr_state.edge_travel_time
                    progress_ratio = max(0, min(1, progress_ratio))  # Clamp to [0,1]
                else:
                    progress_ratio = 0.5  # Fallback to middle of edge
                
                passed_distance = progress_ratio * total_length
                position = linestring.interpolate(passed_distance)
                
                adr_x, adr_y = position.x, position.y
            except:
                # Fallback to node position
                adr_x, adr_y = current_node_coordinates[0], current_node_coordinates[1]
        else:
            # ADR is at a node
            adr_x, adr_y = current_node_coordinates[0], current_node_coordinates[1]
        
        # Plot the ADR as a circle
        ax.scatter(adr_x, adr_y, c=self.stylesheet.adr_marker_color, 
                   s=self.stylesheet.adr_markersize, marker='o', 
                   label='ADR' if not hasattr(ax, '_adr_labeled') else '', 
                   zorder=10, edgecolors=self.stylesheet.adr_marker_edge_color, 
                   linewidths=self.stylesheet.adr_marker_linewidth)
        
        # Mark that we've added the ADR label to avoid duplicates
        ax._adr_labeled = True
        
        # Optionally plot the ADR's planned path
        if hasattr(adr_state, 'path') and adr_state.path is not None:
            try:
                path_coordinates = []
                for path_node_id in adr_state.path:
                    path_node_data = system_state.gt_scene_graph.nodes.get(path_node_id)
                    if path_node_data and 'geometry' in path_node_data:
                        path_coordinates.append(path_node_data['geometry']['coordinates'])
                
                if len(path_coordinates) > 1:
                    path_x = [coord[0] for coord in path_coordinates]
                    path_y = [coord[1] for coord in path_coordinates]
                    ax.plot(path_x, path_y, '--', color=self.stylesheet.adr_path_color,
                            alpha=self.stylesheet.adr_path_alpha, 
                            linewidth=self.stylesheet.adr_path_linewidth,
                            label='ADR Path' if not hasattr(ax, '_path_labeled') else '')
                    ax._path_labeled = True
            except:
                pass  # Skip path rendering if there are issues

    def inflate_graph(self, scene_graph: SceneGraph):
        """Inflate the objects into the underlying graph structure.
        Applies a spring layout to position objects.
        """
        fixed_positions = {}
        init_positions = {}
        inflated_graph = scene_graph.copy()
        # go through all places and add their children to the graph
        for node_id, data in scene_graph.nodes(data=True):
            node_coords = data.get('geometry', {'coordinates': [0, 0]})['coordinates']
            fixed_positions[node_id] = node_coords
            init_positions[node_id] = node_coords
            for i, object in enumerate(data.get('children', [])):
                # position objects in a small circle around the parent node
                angle = (i / max(len(data.get('children', [])), 1)) * 2 * np.pi
                radius = self.stylesheet.object_separation_length
                obj_x = node_coords[0] + radius * np.cos(angle)
                obj_y = node_coords[1] + radius * np.sin(angle)
                object['geometry'] = {'type': 'Point', 'coordinates': [obj_x, obj_y]}
                init_positions[object['id']] = [obj_x, obj_y]
                
                # add node to graph
                inflated_graph.add_node(object['id'], **object)
                inflated_graph.add_edge(node_id, object['id'], relation='on')

        return inflated_graph

    def render_system_state(self, system_state: SimulationState, size=1, timestamp=None):
        
        # inflate graph to include objects
        sg = self.inflate_graph(system_state.observed_scene_graph 
                                if self.observed else system_state.gt_scene_graph)
        
        # Create GeoDataFrame for edges (must be LineString)
        edge_geoms = []
        for u, v, data in sg.edges(data=True):
            geom = data.get("geometry")
            if geom:
                if isinstance(geom, dict):
                    geom = LineString(geom["coordinates"])
                edge_geoms.append({"geometry": geom, "relation": data.get("relation", "walk_edge")})

        edges_gdf = gpd.GeoDataFrame(edge_geoms, crs="EPSG:3857")

        # Create GeoDataFrame for nodes (must be Point)
        node_geoms = []
        for node, data in sg.nodes(data=True):
            geom = data.get("geometry")
            if geom:
                if isinstance(geom, dict):
                    geom = shape(geom)
                node_geoms.append({"geometry": geom, "type": data.get("type", "node")})

        nodes_gdf = gpd.GeoDataFrame(node_geoms, crs="EPSG:3857")

        # Plotting
        fig, ax = plt.subplots(figsize=(size*10, size*10))

        # Plot edges
        edges_gdf[edges_gdf["relation"] == "access_edge"].plot(
            ax=ax, color=self.stylesheet.access_edge_color, 
            linewidth=self.stylesheet.edge_linewidth, label="Access edge"
        )
        edges_gdf[edges_gdf["relation"] != "access_edge"].plot(
            ax=ax, color=self.stylesheet.other_edge_color, 
            linewidth=self.stylesheet.edge_linewidth, 
            alpha=self.stylesheet.other_edge_alpha, label="Other edges"
        )

        object_types = ['car', 'trash_can', 'bicycle']

        # Plot walkable nodes (e.g., sidewalks)
        nodes_gdf[nodes_gdf["type"] == "side_walk"].plot(
            ax=ax, color=self.stylesheet.sidewalk_color, 
            markersize=self.stylesheet.sidewalk_markersize, label="Sidewalks"
        )

        # Plot buildings (excluding object types and depot)
        building_filter = (nodes_gdf["type"] != "side_walk") & (nodes_gdf["type"] != "depot")
        for obj_type in object_types:
            building_filter = building_filter & (nodes_gdf["type"] != obj_type)
        
        nodes_gdf[building_filter].plot(
            ax=ax, color=self.stylesheet.building_color, 
            markersize=self.stylesheet.building_markersize, label="PoIs"
        )

        # Plot all object nodes (POIs) in one scatter with poi color
        object_filter = nodes_gdf["type"].isin(object_types)
        obj_nodes = nodes_gdf[object_filter]
        if not obj_nodes.empty:
            obj_nodes.plot(
                ax=ax, color=self.stylesheet.object_color,
                markersize=self.stylesheet.object_markersize, 
                label="Objects"
            )

        # Plot depot
        nodes_gdf[nodes_gdf["type"] == "depot"].plot(
            ax=ax, color=self.stylesheet.depot_color, 
            markersize=self.stylesheet.depot_markersize, label="Depot"
        )


        # Plot ADRs
        for adr in system_state.adr_states:
            self.render_adr(fig, ax, adr, system_state, timestamp)
            


        # Apply cropping BEFORE adding basemap to get proper zoom level
        if self.focus_node_id and self.bbox:
            formatted_node_id = get_node_id_in_right_format(system_state.gt_scene_graph, self.focus_node_id)
            focus_node_data = system_state.gt_scene_graph.nodes.get(formatted_node_id)
            
            if focus_node_data and 'geometry' in focus_node_data:
                geom = focus_node_data['geometry']
                if isinstance(geom, dict):
                    geom = shape(geom)
                
                # Get the center point of the focus node
                center_x, center_y = geom.x, geom.y
                
                # Calculate bounding box in meters (bbox is in meters)
                bbox_width, bbox_height = self.bbox
                half_width = bbox_width / 2
                half_height = bbox_height / 2
                
                # Set axis limits to crop around the focus node BEFORE adding basemap
                ax.set_xlim(center_x - half_width, center_x + half_width)
                ax.set_ylim(center_y - half_height, center_y + half_height)

        # Add basemap AFTER setting limits for proper tile resolution
        # Use higher zoom for cropped views to get better quality
        if self.focus_node_id and self.bbox:
            # For cropped views, use a higher zoom level for better detail
            ctx.add_basemap(ax, source=ctx.providers.CartoDB.Positron, zoom='auto')
        else:
            # For full views, use default zoom
            ctx.add_basemap(ax, source=ctx.providers.CartoDB.Positron)
            
        # add simulation time box in upper right corner
        if timestamp is not None:
            time_str = seconds_to_time(timestamp)
            ax.text(0.95, 0.95, f"Time: {time_str}", transform=ax.transAxes,
                    fontsize=14, verticalalignment='top', horizontalalignment='right',
                    bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.7))

        # Style
        ax.axis("off")
        plt.legend(bbox_to_anchor=(0.5, -0.05), loc='upper center', ncol=3)
        plt.tight_layout()
        
        # Draw the figure to an RGB image
        fig.canvas.draw()
        buf = fig.canvas.buffer_rgba()
        frame = np.asarray(buf)
        
        # Convert RGBA to RGB by dropping the alpha channel
        frame = frame[:, :, :3]
        plt.close(fig)
        
        # Apply fog overlay if foggy mode is enabled
        if self.foggy:
            frame = self._apply_fog_overlay(frame, system_state, timestamp, ax)

        return frame
    
    def _apply_fog_overlay(self, frame, system_state, timestamp, ax):
        """Apply fog overlay based on node observation times.
        
        Creates a bilinear interpolated fog mask where regions that haven't been
        observed for longer periods appear foggier.
        """
        from scipy.interpolate import griddata
        from scipy.ndimage import gaussian_filter
        
        fig = ax.get_figure()
        
        # Get axis bounds
        xlim = ax.get_xlim()
        ylim = ax.get_ylim()
        
        # Calculate grid dimensions based on resolution (pixels per meter)
        width_meters = xlim[1] - xlim[0]
        height_meters = ylim[1] - ylim[0]
        grid_width = max(10, int(width_meters * self.stylesheet.fog_resolution))
        grid_height = max(10, int(height_meters * self.stylesheet.fog_resolution))
        
        # Create grid for interpolation
        x_grid = np.linspace(xlim[0], xlim[1], grid_width)
        y_grid = np.linspace(ylim[0], ylim[1], grid_height)
        X, Y = np.meshgrid(x_grid, y_grid)
        
        # Collect node positions and fog intensities (only nodes in view)
        node_positions = []
        fog_intensities = []
        
        for node_id, data in system_state.gt_scene_graph.nodes(data=True):
            geom = data.get('geometry')
            if not geom:
                continue
            
            if isinstance(geom, dict):
                geom = shape(geom)
            
            # Get node coordinates
            node_x, node_y = geom.x, geom.y
            
            # Filter out nodes outside viewing area (with some margin for interpolation)
            margin = max(width_meters, height_meters) * 0.1
            if node_x < xlim[0] - margin or node_x > xlim[1] + margin or node_y < ylim[0] - margin or node_y > ylim[1] + margin:
                continue
            
            node_positions.append([node_x, node_y])
            
            # Calculate fog intensity based on last_observed
            last_observed = data.get('last_observed', None)
            
            if last_observed is None:
                # Never observed - maximum fog
                fog_intensity = 1.0
            else:
                time_since_observed = timestamp - last_observed
                # Linear decay: 0 (just observed) to 1 (fully foggy after decay_time)
                fog_intensity = min(1.0, time_since_observed / self.stylesheet.fog_decay_time)
            
            fog_intensities.append(fog_intensity)
        
        if len(node_positions) == 0:
            return frame
        
        node_positions = np.array(node_positions)
        fog_intensities = np.array(fog_intensities)
        
        # Interpolate fog intensities over the grid
        fog_grid = griddata(
            node_positions, 
            fog_intensities, 
            (X, Y), 
            method='linear',
            fill_value=1.0  # Assume fully foggy in areas without nodes
        )
        
        # Apply Gaussian blur for smooth transitions
        fog_grid = gaussian_filter(fog_grid, sigma=10)
        
        # Clamp values to [0, 1]
        fog_grid = np.clip(fog_grid, 0, 1)
        
        # Flip fog grid vertically to match image coordinate system (y-axis inverted)
        fog_grid = np.flipud(fog_grid)
        
        # Get axis position in pixel coordinates within the frame
        axis_bbox_display = ax.get_position()
        
        # Calculate pixel positions in the frame
        frame_height, frame_width = frame.shape[:2]
        x0_pix = int(axis_bbox_display.x0 * frame_width)
        y0_pix = int(axis_bbox_display.y0 * frame_height)
        x1_pix = int(axis_bbox_display.x1 * frame_width)
        y1_pix = int(axis_bbox_display.y1 * frame_height)
        
        # Flip y coordinates because frame origin is top-left
        y0_pix_flipped = frame_height - y1_pix
        y1_pix_flipped = frame_height - y0_pix
        
        # Resize fog grid to match the axis area dimensions
        from PIL import Image
        axis_width = x1_pix - x0_pix
        axis_height = y1_pix_flipped - y0_pix_flipped
        
        if axis_width <= 0 or axis_height <= 0:
            return frame
        
        fog_image = Image.fromarray((fog_grid * 255).astype(np.uint8), mode='L')
        fog_image = fog_image.resize((axis_width, axis_height), Image.BILINEAR)
        fog_alpha = np.array(fog_image).astype(np.float32) / 255.0
        
        # Apply maximum alpha scaling
        fog_alpha = fog_alpha * self.stylesheet.fog_max_alpha
        
        # Create fog overlay only for the axis area
        frame_float = frame.astype(np.float32)
        
        # Extract the axis region from the frame
        axis_region = frame_float[y0_pix_flipped:y1_pix_flipped, x0_pix:x1_pix, :]
        
        # Create fog overlay with same dimensions as axis region
        fog_overlay = np.ones_like(axis_region, dtype=np.float32)
        fog_overlay[:, :, 0] = self.stylesheet.fog_color[0]
        fog_overlay[:, :, 1] = self.stylesheet.fog_color[1]
        fog_overlay[:, :, 2] = self.stylesheet.fog_color[2]
        
        # Blend axis region with fog overlay
        fog_alpha_3d = fog_alpha[:, :, np.newaxis]
        blended_region = axis_region * (1 - fog_alpha_3d) + fog_overlay * fog_alpha_3d
        
        # Place the blended region back into the frame
        frame_float[y0_pix_flipped:y1_pix_flipped, x0_pix:x1_pix, :] = blended_region
        
        return frame_float.astype(np.uint8)