import osmnx as ox
import networkx as nx
import json
from networkx.readwrite import json_graph
import geopandas as gpd
import contextily as ctx
import matplotlib.pyplot as plt
from shapely.geometry import LineString, Point, box, Polygon
from shapely.geometry import shape
from shapely.geometry import mapping  # <--- for GeoJSON conversion
import uuid
import pandas as pd
import heapq
import itertools
import math
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor, as_completed
import multiprocessing
import os


def _make_bbox_polygon(center_x, center_y, distance_m, norm):
    """Return a Shapely polygon in EPSG:3857 for the given norm and radius."""
    if norm == 'linf':
        return box(center_x - distance_m, center_y - distance_m,
                   center_x + distance_m, center_y + distance_m)
    elif norm == 'l2':
        return Point(center_x, center_y).buffer(distance_m)
    elif norm == 'l1':
        return Polygon([
            (center_x,             center_y + distance_m),
            (center_x + distance_m, center_y),
            (center_x,             center_y - distance_m),
            (center_x - distance_m, center_y),
        ])
    else:
        raise ValueError(f"Unknown norm '{norm}'. Choose from: l1, l2, linf")

# Global parameter for number of workers in parallel operations
# Can be overridden with environment variable: export NUM_WORKERS=8
NUM_WORKERS = int(os.getenv('NUM_WORKERS', '4'))

class SceneGraph(nx.Graph):
    def __init__(self, json_file_path=None):
        super().__init__()
        if json_file_path:
            self.load_from_json(json_file_path)

    def load_from_json(self, json_file_path):
        try:
            with open(json_file_path, 'r') as f:
                data = json.load(f)
            G = json_graph.node_link_graph(data, edges="links")

            # Ensure G is a Graph (not MultiGraph or DiGraph)
            if not isinstance(G, nx.Graph) or isinstance(G, (nx.DiGraph, nx.MultiGraph)):
                raise TypeError("The loaded graph must be an undirected simple Graph.")

            self.add_nodes_from(G.nodes(data=True))
            self.add_edges_from(G.edges(data=True))

        except FileNotFoundError:
            raise FileNotFoundError(f"File not found: {json_file_path}")
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON format: {e}")
        except Exception as e:
            raise RuntimeError(f"Error loading scene graph: {e}")
        
    def get_node_with_id(self, node_id):
        """Returns the node with the given ID, or raise Error if it does not exist."""
        if node_id in self.nodes:
            return self.nodes[node_id]
        else:
            raise ValueError(f"Node with ID {node_id} does not exist in the graph.")
    
        
    def find_nearest_node_with_type(self, start_node_id, nodes_with_capacity):
        if start_node_id not in self.nodes:
            raise ValueError(f"Start node with id {start_node_id} does not exist in the graph.")
        
        visited = set()
        counter = itertools.count()  # eindeutiger Tie-Breaker
        queue = [(0, next(counter), start_node_id)]

        while queue:
            cost, _, current = heapq.heappop(queue)

            if current in visited:
                continue
            visited.add(current)

            for node in nodes_with_capacity:
                if self.nodes[current]["type"] == node.node_type and \
                len(self.nodes[current].get("children", [])) < node.capacity:
                    return self.nodes[current], current

            for neighbor in self.neighbors(current):
                if neighbor not in visited:
                    edge_weight = self[current][neighbor].get("cost", 1)
                    heapq.heappush(queue, (cost + edge_weight, next(counter), neighbor))

        raise ValueError(
            f"No suitable node found for type(s) {[node.node_type for node in nodes_with_capacity]} with available capacity.")
        
    
        
    def save_to_json(self, json_file_path):
        # Convert to JSON-serializable format
        data = json_graph.node_link_data(self, edges="links")
        # Save to JSON file
        with open(json_file_path, "w") as f:
            json.dump(data, f, indent=2)
                
    def add_static_node(self, id, type, geometry, last_observed=None, children=[], arrival_time_distr=None, ADRs=[]):
        self.add_node(
            node_for_adding = id,
            geometry = geometry,
            type = type,
            last_observed = last_observed,
            children = children,
            arrival_time_distr = arrival_time_distr,
            ADRs = ADRs
        )

    def add_cost_edge(self, start_node, ende_node, cost=None):
        if start_node not in self.nodes or ende_node not in self.nodes:
            raise ValueError("Both nodes must exist in the graph.")
        
        # Add edge with geometry and cost attributes
        self.add_edge(start_node, ende_node, cost=cost)

    def visualize(self):
        # Create GeoDataFrame for edges (must be LineString)
        edge_geoms = []
        for u, v, data in self.edges(data=True):
            geom = data.get("geometry")
            if geom:
                if isinstance(geom, dict):
                    geom = LineString(geom["coordinates"])
                edge_geoms.append({"geometry": geom, "relation": data.get("relation", "walk_edge")})

        edges_gdf = gpd.GeoDataFrame(edge_geoms, crs="EPSG:3857")

        # Create GeoDataFrame for nodes (must be Point)
        node_geoms = []
        for node, data in self.nodes(data=True):
            geom = data.get("geometry")
            if geom:
                if isinstance(geom, dict):
                    geom = shape(geom)
                node_geoms.append({"geometry": geom, "type": data.get("type", "node")})

        nodes_gdf = gpd.GeoDataFrame(node_geoms, crs="EPSG:3857")

        # Plotting
        fig, ax = plt.subplots(figsize=(10, 10))

        # Plot edges
        edges_gdf[edges_gdf["relation"] == "access_edge"].plot(ax=ax, color="green", linewidth=1, label="Access edge")
        edges_gdf[edges_gdf["relation"] != "access_edge"].plot(ax=ax, color="blue", linewidth=1, alpha=0.5, label="Other edges")

        # Plot walkable nodes (e.g., sidewalks)
        nodes_gdf[nodes_gdf["type"] == "side_walk"].plot(ax=ax, color="black", markersize=10, label="Sidewalks")

        # Plot buildings in yellow
        nodes_gdf[nodes_gdf["type"] != "side_walk"].query('type != "depot"').plot(ax=ax, color="yellow", markersize=30, label="Buildings")

        # Plot depot in red
        nodes_gdf[nodes_gdf["type"] == "depot"].plot(ax=ax, color="red", markersize=40, label="Depot")

        # Add basemap
        ctx.add_basemap(ax, source=ctx.providers.CartoDB.Positron)

        # Style
        ax.set_title("Full Scene Graph")
        ax.axis("off")
        plt.legend()
        plt.tight_layout()
        output_file = 'scene_graph_visualization.png'
        plt.savefig(output_file, dpi=150, bbox_inches='tight')
        plt.close(fig)
        print(f"Scene graph visualization saved to {output_file}")



    def add_interpolated_nodes_along_edges(self, walk_nodes, frequency=10):
        new_nodes = []
        interpolated_nodes_to_add = []
        interpolated_edges_to_add = []
        edges_to_process = list(self.edges(data=True))
        self.remove_edges_from([(u, v) for u, v, _ in edges_to_process])  # Remove original edges

        for u, v, data in edges_to_process:
            geom = shape(data["geometry"])
            points = interpolate_points(geom, frequency)

            if not points:
                self.add_edge(u, v, **data)
                continue

            # Create node sequence: u -> p1 -> p2 -> ... -> v
            node_sequence = [v]
            for point in points:
                new_id = str(uuid.uuid4())
                interpolated_nodes_to_add.append((new_id, {
                    "type": "side_walk",
                    "geometry": mapping(point),
                    "last_observed": None,
                    "children": [],
                    "arrival_time_distr": None,
                    "ADRs": []
                }))
                new_nodes.append({
                    "osmid": new_id,
                    "geometry": point
                })
                node_sequence.append(new_id)
            node_sequence.append(u)
            
            # Store node sequence for edge creation (after nodes are added)
            for i in range(len(node_sequence) - 1):
                node1_id = node_sequence[i]
                node2_id = node_sequence[i + 1]
                # We'll compute geometries after adding nodes
                interpolated_edges_to_add.append((node1_id, node2_id))
        
        # Batch add all interpolated nodes
        if interpolated_nodes_to_add:
            print(f"Adding {len(interpolated_nodes_to_add)} interpolated nodes in batch...")
            self.add_nodes_from(interpolated_nodes_to_add)
            
            # Now compute edge geometries and costs
            edges_with_attrs = []
            for node1_id, node2_id in interpolated_edges_to_add:
                p1 = shape(self.nodes[node1_id]["geometry"])
                p2 = shape(self.nodes[node2_id]["geometry"])
                seg_geom = LineString([p1, p2])
                edges_with_attrs.append((
                    node1_id,
                    node2_id,
                    {
                        "geometry": mapping(seg_geom),
                        "cost": seg_geom.length
                    }
                ))
            
            print(f"Adding {len(edges_with_attrs)} interpolated edges in batch...")
            self.add_edges_from(edges_with_attrs)

        # Add new nodes to walk_nodes GeoDataFrame
        if new_nodes:
            new_nodes_gdf = gpd.GeoDataFrame(new_nodes, geometry="geometry", crs=walk_nodes.crs)
            walk_nodes = pd.concat([walk_nodes, new_nodes_gdf], ignore_index=True)

        return walk_nodes

    def construct_scene_graph(self, latitude, longitude, rad_m, walk_node_frequency_m=None, tags=None, norm='linf'):
        """Constructs a scene graph based on OSM data within a given radius from a center point.

        Args:
            norm: Distance norm for the bounding region. One of:
                  'linf' (Chebyshev / axis-aligned square, default),
                  'l1'   (Manhattan / diamond),
                  'l2'   (Euclidean / circle).
        """
        # Compute projected center once so it can be reused later
        center_point_wgs84 = Point(longitude, latitude)
        center_proj = gpd.GeoSeries([center_point_wgs84], crs='EPSG:4326').to_crs('EPSG:3857').iloc[0]
        center_x, center_y = center_proj.x, center_proj.y

        # Build download polygons in EPSG:3857, then project to WGS84 for OSMnx
        poly_buildings = _make_bbox_polygon(center_x, center_y, rad_m + 100, norm)
        poly_network   = _make_bbox_polygon(center_x, center_y, rad_m + 200, norm)

        poly_buildings_wgs84 = gpd.GeoSeries([poly_buildings], crs='EPSG:3857').to_crs('EPSG:4326').iloc[0]
        poly_network_wgs84   = gpd.GeoSeries([poly_network],   crs='EPSG:3857').to_crs('EPSG:4326').iloc[0]

        # Download OSM data
        walk_graph = ox.graph_from_polygon(poly_network_wgs84, network_type='walk', retain_all=True)
        walk_nodes, walk_edges = ox.graph_to_gdfs(walk_graph, nodes=True, edges=True, node_geometry=True, fill_edge_geometry=True)
        walk_nodes = walk_nodes.to_crs(epsg=3857)
        walk_edges = walk_edges.to_crs(epsg=3857)
        print("downloaded osm network")

        # Download buildings
        gdf = ox.features.features_from_polygon(poly_buildings_wgs84, tags=tags)
        # This will keep all rows with geometry (point, polygon, multipolygon)
        gdf = gdf[gdf.geometry.notnull() & gdf["geometry"].apply(lambda x: x.geom_type in ["Polygon", "MultiPolygon", "Point"])]
        gdf = gdf.to_crs(epsg=3857)
        gdf = gdf[gdf.apply(keep_building_or_amenity, axis=1)].copy()
        print("downloaded buildings")

        # Compute centroids
        gdf["centroid"] = gdf.geometry.centroid
        print("computed centroids")

        # Remove all polygons that contain at least one other centroid (so keep only "innermost" ones)
        to_remove = set()
        print(f"size gdf:{len(gdf)} ")
        
        # Create spatial index for efficient spatial queries
        sindex = gdf.sindex
        
        # Helper function for parallel polygon containment checking
        def check_polygon_containment(indices_chunk, worker_id, position):
            """Check if polygons in indices_chunk contain other centroids."""
            local_to_remove = set()
            pbar = tqdm(indices_chunk, desc=f"Worker {worker_id}", position=position, leave=True, ncols=80)
            for idx in pbar:
                row = gdf.loc[idx]
                polygon = row.geometry
                # Query spatial index for geometries that might intersect with this polygon
                possible_matches_index = list(sindex.query(polygon, predicate="intersects"))
                possible_matches = gdf.iloc[possible_matches_index]
                
                # Check if this polygon contains any other centroid
                for other_idx, other_row in possible_matches.iterrows():
                    if idx == other_idx:
                        continue
                    if polygon.contains(other_row["centroid"]):
                        local_to_remove.add(idx)
                        break
            pbar.close()
            return local_to_remove
        
        # Split indices into chunks for parallel processing
        n_workers = min(NUM_WORKERS, len(gdf), os.cpu_count() or 4)
        indices = list(gdf.index)
        chunk_size = max(1, len(indices) // n_workers)
        index_chunks = [indices[i:i + chunk_size] for i in range(0, len(indices), chunk_size)]
        
        print(f"Checking polygon containment with {len(index_chunks)} workers...")
        with ThreadPoolExecutor(max_workers=n_workers) as executor:
            futures = [executor.submit(check_polygon_containment, chunk, i, i) 
                      for i, chunk in enumerate(index_chunks)]
            
            # Wait for all to complete
            for future in as_completed(futures):
                to_remove.update(future.result())
        
        gdf = gdf.drop(list(to_remove))
        print(f"Removed {len(to_remove)} polygons that contain other centroids")

        # Add walkable nodes
        walk_nodes = walk_nodes.reset_index()
        print(f"walknode counts{walk_nodes.geometry.geom_type.value_counts()}")
        print("Preparing walkable nodes...")
        walk_node_list = [
            (row["osmid"], {
                "type": "side_walk",
                "geometry": mapping(row.geometry),
                "last_observed": None,
                "children": [],
                "arrival_time_distr": None,
                "ADRs": []
            })
            for idx, row in walk_nodes.iterrows()
        ]
        print(f"Adding {len(walk_node_list)} walkable nodes in batch...")
        self.add_nodes_from(walk_node_list)

        # Add walkable edges
        print("Preparing walkable edges...")
        walk_edge_list = [
            (row.name[0], row.name[1], {
                "geometry": mapping(row['geometry']),
                "cost": row['geometry'].length
            })
            for idx, row in walk_edges.iterrows()
        ]
        print(f"Adding {len(walk_edge_list)} walkable edges in batch...")
        self.add_edges_from(walk_edge_list)
        if walk_node_frequency_m is not None:
            walk_nodes = self.add_interpolated_nodes_along_edges(walk_nodes, walk_node_frequency_m)

        # Compute center point for depot selection  (already projected above)
        gdf["distance_to_center"] = gdf.geometry.centroid.distance(center_proj)
        depot_idx = gdf["distance_to_center"].idxmin()

        # Add building nodes (using centroid for node location)
        print("Preparing building nodes and access edges...")
        
        # Helper function for parallel building node preparation
        def prepare_building_nodes_batch(items_batch, worker_id, position):
            """Prepare a batch of building nodes and their access edges."""
            batch_building_nodes = []
            batch_access_edges = []
            
            pbar = tqdm(items_batch, desc=f"Worker {worker_id}", position=position, leave=True, ncols=80)
            for idx, row in pbar:
                node_id = str(uuid.uuid4())
                geom = row.geometry
                if geom.geom_type in ["Polygon", "MultiPolygon"]:
                    node_geom = geom.centroid  # use centroid for placement
                else:
                    node_geom = geom          # use the point or linestring as-is
                
                # Assign 'depot' type to the closest building
                if idx == depot_idx:
                    node_type = "depot"
                elif pd.notnull(row.get("building")) and row.get("building") == "yes" and pd.notnull(row.get("addr:housenumber")):
                    node_type = "residential"
                elif pd.notnull(row.get("building")):
                    node_type = row.get("building")
                elif pd.notnull(row.get("amenity")):
                    node_type = row.get("amenity")
                else:
                    node_type = "unknown"

                building_node = (node_id, {
                    "type": node_type,
                    "geometry": mapping(node_geom),
                    "last_observed": None,
                    "children": [],
                    "arrival_time_distr": None,
                    "ADRs": []
                })

                # Find nearest walk node
                nearest_idx = walk_nodes.distance(node_geom).idxmin()
                nearest_node = walk_nodes.loc[nearest_idx]["osmid"]
                nearest_geom = walk_nodes.loc[nearest_idx]["geometry"]

                # Prepare access edge
                edge_geom = LineString([node_geom, nearest_geom])
                access_edge = (node_id, nearest_node, {
                    "relation": "access_edge",
                    "geometry": mapping(edge_geom)
                })
                
                batch_building_nodes.append(building_node)
                batch_access_edges.append(access_edge)
            
            pbar.close()
            return batch_building_nodes, batch_access_edges
        
        # Process buildings in parallel batches
        n_workers = min(NUM_WORKERS, len(gdf), os.cpu_count() or 4)
        gdf_items = list(gdf.iterrows())
        chunk_size = max(1, len(gdf_items) // n_workers)
        item_chunks = [gdf_items[i:i + chunk_size] for i in range(0, len(gdf_items), chunk_size)]
        
        building_nodes = []
        access_edges = []
        
        print(f"Processing {len(gdf)} buildings with {len(item_chunks)} workers...")
        with ThreadPoolExecutor(max_workers=n_workers) as executor:
            # Submit batches to workers
            futures = [executor.submit(prepare_building_nodes_batch, chunk, i, i) 
                      for i, chunk in enumerate(item_chunks)]
            
            # Collect results
            for future in as_completed(futures):
                batch_nodes, batch_edges = future.result()
                building_nodes.extend(batch_nodes)
                access_edges.extend(batch_edges)
        
        print(f"Adding {len(building_nodes)} building nodes in batch...")
        self.add_nodes_from(building_nodes)
        print(f"Adding {len(access_edges)} access edges in batch...")
        self.add_edges_from(access_edges)
        
        # Remove walkway nodes outside the radius using vectorized operations
        print("Removing walkway nodes outside radius...")
        # (center_x, center_y already computed above)

        # Create GeoDataFrame from all nodes for vectorized distance calculation
        sidewalk_nodes = [(n, shape(d.get("geometry"))) for n, d in self.nodes(data=True) if d["type"] == "side_walk"]
        if sidewalk_nodes:
            node_ids, geometries = zip(*sidewalk_nodes)
            sidewalk_gdf = gpd.GeoDataFrame({'node_id': node_ids, 'geometry': geometries}, crs='EPSG:3857')

            # Vectorized distance calculation using the selected norm
            if norm == 'l1':
                sidewalk_gdf['distance'] = (
                    abs(sidewalk_gdf.geometry.x - center_x) +
                    abs(sidewalk_gdf.geometry.y - center_y)
                )
            elif norm == 'l2':
                sidewalk_gdf['distance'] = sidewalk_gdf.geometry.distance(center_proj)
            else:  # linf
                sidewalk_gdf['distance'] = sidewalk_gdf.geometry.apply(
                    lambda g: max(abs(g.x - center_x), abs(g.y - center_y))
                )

            # Filter nodes outside radius
            outer_nodes = sidewalk_gdf[sidewalk_gdf['distance'] > rad_m]['node_id'].tolist()
            self.remove_nodes_from(outer_nodes)
            print(f"Removed {len(outer_nodes)} walkway nodes outside radius ({norm.upper()} norm)")
        
         # Find largest weakly connected component in the SceneGraph (self)
        print("Finding largest connected component...")
        largest_subgraph_nodes = max(nx.connected_components(self), key=len)
        # Remove all nodes not in the largest component
        to_remove = [n for n in self.nodes if n not in largest_subgraph_nodes]
        self.remove_nodes_from(to_remove)
        print(f"Removed {len(to_remove)} nodes not in largest component")

        # Remove POI nodes without an access edge
        print("Checking POI access edges...")
        
        def check_poi_access_edges_batch(nodes_batch, worker_id, position):
            """Check if POI nodes in batch have access edges."""
            batch_to_remove = []
            pbar = tqdm(nodes_batch, desc=f"Worker {worker_id}", position=position, leave=True, ncols=80)
            for n, d in pbar:
                if d["type"] not in ["side_walk", "depot"]:
                    has_access_edge = any(self.has_edge(n, nbr) and self.edges[n, nbr].get("relation") == "access_edge"
                                        for nbr in self.neighbors(n))
                    if not has_access_edge:
                        batch_to_remove.append(n)
            pbar.close()
            return batch_to_remove
        
        # Get all nodes to check and split into batches
        nodes_to_check = list(self.nodes(data=True))
        n_workers = min(NUM_WORKERS, max(1, len(nodes_to_check) // 100), os.cpu_count() or 4)
        chunk_size = max(1, len(nodes_to_check) // n_workers)
        node_chunks = [nodes_to_check[i:i + chunk_size] for i in range(0, len(nodes_to_check), chunk_size)]
        
        to_remove = []
        print(f"Checking {len(nodes_to_check)} nodes with {len(node_chunks)} workers...")
        with ThreadPoolExecutor(max_workers=n_workers) as executor:
            futures = [executor.submit(check_poi_access_edges_batch, chunk, i, i) 
                      for i, chunk in enumerate(node_chunks)]
            
            for future in as_completed(futures):
                to_remove.extend(future.result())
        
        self.remove_nodes_from(to_remove)
        print(f"Removed {len(to_remove)} POI nodes without access edges")

        
    def build_spatial_dependencies(self, observation_radius):
        """Build spatial dependencies based on the scene graph. Saves a json with
        dictionary where keys are node IDs and value is a list of nearby node IDs within the observation radius."""
        print("Building spatial dependencies with spatial index...")
        
        # Build GeoDataFrame with all nodes for spatial indexing
        node_data = []
        for node_id, data in self.nodes(data=True):
            position = data.get('geometry')
            if position is not None:
                node_data.append({
                    'node_id': node_id,
                    'geometry': shape(position)
                })
        
        if not node_data:
            print("No nodes with geometry found")
            return
        
        nodes_gdf = gpd.GeoDataFrame(node_data, geometry='geometry', crs='EPSG:3857')
        sindex = nodes_gdf.sindex
        
        # Helper function for parallel spatial dependency computation
        def compute_dependencies_batch(indices_batch, worker_id, position):
            """Compute spatial dependencies for a batch of nodes."""
            batch_dependencies = {}
            pbar = tqdm(indices_batch, desc=f"Worker {worker_id}", position=position, leave=True, ncols=80)
            for idx in pbar:
                row = nodes_gdf.iloc[idx]
                node_id = row['node_id']
                center = row['geometry']
                
                # Create buffer to query nearby nodes
                buffer = center.buffer(observation_radius)
                
                # Query spatial index for candidates within buffer bounds
                possible_matches_idx = list(sindex.query(buffer, predicate="intersects"))
                
                # Filter by exact distance
                nearby_nodes = []
                for match_idx in possible_matches_idx:
                    other_node_id = nodes_gdf.iloc[match_idx]['node_id']
                    if other_node_id == node_id:
                        continue
                    other_point = nodes_gdf.iloc[match_idx]['geometry']
                    
                    if center.distance(other_point) <= observation_radius + 0.0000001:
                        nearby_nodes.append(other_node_id)
                
                batch_dependencies[node_id] = nearby_nodes
            pbar.close()
            return batch_dependencies
        
        # Split nodes into batches for parallel processing
        n_workers = min(NUM_WORKERS, len(nodes_gdf), os.cpu_count() or 4)
        indices = list(range(len(nodes_gdf)))
        chunk_size = max(1, len(indices) // n_workers)
        index_chunks = [indices[i:i + chunk_size] for i in range(0, len(indices), chunk_size)]
        
        dependencies = {}
        print(f"Computing spatial dependencies with {len(index_chunks)} workers...")
        with ThreadPoolExecutor(max_workers=n_workers) as executor:
            futures = [executor.submit(compute_dependencies_batch, chunk, i, i) 
                      for i, chunk in enumerate(index_chunks)]
            
            for future in as_completed(futures):
                dependencies.update(future.result())
        
        # Save to JSON file once at the end
        print(f"Saving {len(dependencies)} spatial dependencies to observation_dependencies.json")
        with open("observation_dependencies.json", "w") as f:
            json.dump(dependencies, f, indent=2)
        return
        
    def get_basic_infos(self):
        """Returns basic information about the scene graph."""
        num_nodes = self.number_of_nodes()
        num_edges = self.number_of_edges()
        
        # Count node types in a single pass
        node_type_counts = {}
        for _, data in self.nodes(data=True):
            node_type = data.get("type", "unknown")
            node_type_counts[node_type] = node_type_counts.get(node_type, 0) + 1
        
        node_types_with_quantity = [
            f"node_type {node_type} has {count} nodes"
            for node_type, count in sorted(node_type_counts.items())
        ]

        return {
            "num_nodes": num_nodes,
            "num_edges": num_edges,
            "node_types_with_quantity": node_types_with_quantity
        }
       

def interpolate_points(geom: LineString, interval: float):
        """Returns list of Points along a LineString every `interval` meters."""
        length = geom.length
        num_points = int(length // interval)
        return [geom.interpolate(i * interval) for i in range(1, num_points)]

# Keep building=yes only if addr:housenumber exists, keep other buildings and amenities as is
def keep_building_or_amenity(row):
    btag = row.get("building", None)
    atag = row.get("amenity", None)
    if btag == "yes":
        return bool(row.get("addr:housenumber", False)) or (atag is not None)
    return (btag is not None) or (atag is not None)
