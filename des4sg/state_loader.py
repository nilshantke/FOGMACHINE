import pandas as pd
import polars as pl
import ast
import copy
import heapq
import os
from heapq import merge
from pathlib import Path
from typing import Any, Callable, Optional, Tuple, List, Dict, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed

from des4sg.states import *

# HELPER FUNCTIONS FOR PARQUET/CSV LOADING
def _try_parquet_first_polars(csv_path: str) -> pl.LazyFrame:
    """Try to load Parquet file first, fall back to CSV if not found"""
    parquet_path = csv_path.replace('.csv', '.parquet')
    
    if os.path.exists(parquet_path):
        try:
            return pl.scan_parquet(parquet_path)
        except Exception as e:
            print(f"Failed to read Parquet {parquet_path}, falling back to CSV: {e}")
    
    # Fall back to CSV
    return pl.scan_csv(csv_path)

def _try_parquet_first_pandas(csv_path: str) -> pd.DataFrame:
    """Try to load Parquet file first, fall back to CSV if not found"""
    parquet_path = csv_path.replace('.csv', '.parquet')
    
    if os.path.exists(parquet_path):
        try:
            return pd.read_parquet(parquet_path)
        except Exception as e:
            print(f"Failed to read Parquet {parquet_path}, falling back to CSV: {e}")
    
    # Fall back to CSV
    return pd.read_csv(csv_path)

# CONFIG
def load_config(config_directory: Path) -> SimulationConfig:
    config_filepath = config_directory.joinpath('config.json')
    with config_filepath.open() as config_file:
        config = SimulationConfig.from_json(config_file.read())
    return config


# CSV manipulation utils
def get_latest_row_query(csv_path: str, timestamp: float):
    # Build lazy query
    df = _try_parquet_first_polars(csv_path)

    query = (
        df.filter(pl.col("timestamp") <= timestamp)  # filter rows ≤ threshold
          .tail(1)   # only need the last row ≤ threshold
    )

    # Execute query in streaming mode
    result = query.collect(streaming=True)

    if result.is_empty():
        return None
    return result.row(0, named=True)

def get_objects_at_timestamp_query(csv_path: str, timestamp: float):
    """Optimized object loading using Polars lazy execution"""
    df = _try_parquet_first_polars(csv_path)
    
    query = (
        df.filter(pl.col("spawn_time") <= timestamp)  # Filter objects spawned up to timestamp
          .filter(
              (pl.col("deletion_time").is_null()) |  # Objects with no deletion time
              (pl.col("deletion_time") > timestamp)   # Or deletion time after current timestamp
          )
    )
    
    # Execute query in streaming mode
    result = query.collect(streaming=True)
    
    if result.is_empty():
        return []
    
    return result.to_dicts()

def get_orders_at_timestamp_query(csv_path: str, timestamp: float):
    """Optimized order loading using Polars lazy execution"""
    df = _try_parquet_first_polars(csv_path)
    
    query = df.filter(pl.col("time_issued") <= timestamp)  # Filter orders issued up to timestamp
    
    # Execute query in streaming mode
    result = query.collect(streaming=True)
    
    if result.is_empty():
        return []
    
    return result.to_dicts()

def get_node_observations_query(csv_path: str, timestamp: float):
    """Optimized node observations loading using Polars lazy execution"""
    df = _try_parquet_first_polars(csv_path)
    
    query = df.filter(pl.col("timestamp") <= timestamp)  # Filter observations up to timestamp
    
    # Execute query in streaming mode
    result = query.collect(streaming=True)
    
    if result.is_empty():
        return []
    
    return result.to_dicts()

# Process-safe function for parallel graph loading
def _load_graph_data_at_timestamp(
    gt_objects_file: str, 
    obs_objects_file: str, 
    orders_file: str, 
    node_observations_file: str,
    timestamp: float,
    load_observations: bool = True,
    load_orders: bool = True,
    load_node_observations: bool = True
):
    """Standalone function for loading graph-related data - thread-safe"""
    try:
        result = {}
        
        # Load GT objects
        result['gt_objects'] = load_gt_objects_at_timestamp(Path(gt_objects_file), timestamp)
        
        # Load observed objects
        if load_observations:
            result['obs_objects'] = load_obs_objects_at_timestamp(Path(obs_objects_file), timestamp)
        else:
            result['obs_objects'] = {}
            
        # Load orders
        if load_orders:
            result['orders'] = load_order_states_at_timestamp(Path(orders_file), timestamp)
        else:
            result['orders'] = []
            
        # Load node observations
        if load_node_observations:
            result['node_observations'] = load_node_observations_before(Path(node_observations_file), timestamp)
        else:
            result['node_observations'] = {}
            
        return result
        
    except Exception as e:
        print(f"Failed to load graph data: {e}")
        return {
            'gt_objects': {},
            'obs_objects': {},
            'orders': [],
            'node_observations': {}
        }

# Thread-safe function for parallel ADR loading
def _load_single_adr_state(adr_file_path: str, adr_uuid: str, timestamp: float) -> Optional[ADRState]:
    """Standalone function for loading a single ADR state - thread-safe"""
    try:
        # load latest row
        latest_row = get_latest_row_query(adr_file_path, timestamp)
        if latest_row is None:
            return None
        
        # Parse the fields
        state = ADRState(
            adr_uuid=adr_uuid,
            status=ADRStatus(int(latest_row['status'])),
            current_node=str(latest_row['current_node']),
            current_edge=ast.literal_eval(latest_row['current_edge']) if pd.notna(latest_row['current_edge']) else None,
            node_exit_time=float(latest_row['node_exit_time']) if pd.notna(latest_row['node_exit_time']) else None,
            edge_travel_time=float(latest_row['edge_travel_time']) if pd.notna(latest_row['edge_travel_time']) else None,
            path=ast.literal_eval(latest_row['path']) if pd.notna(latest_row['path']) else None
        )
        return state
    except Exception as e:
        print(f"Failed to parse ADR state for {adr_uuid}: {e}")
        return None


class StateLoader:
    def __init__(self, results_path: Path, config_path: Path, 
                 load_adrs: bool = True, load_orders: bool = True, 
                 load_observations: bool = True, 
                 load_node_observations: bool = True, 
                 num_workers: int = 4):
        # params
        self.load_adrs = load_adrs
        self.load_orders = load_orders
        self.load_observations = load_observations
        self.load_node_observations = load_node_observations
        self.num_workers = num_workers

        # paths
        self.results_path = results_path
        self.config_path = config_path
        
        # check if passed results contain parquet files
        self.parquet_results = any(results_path.glob("*.parquet"))
        self.data_suffix = ".parquet" if self.parquet_results else ".csv"
        
        # config
        self.config = load_config(config_path)
        
        # file paths for different data types
        self.orders_file = self.results_path / "orders.csv"
        self.gt_objects_file = self.results_path / "gt_objects.csv"
        self.obs_objects_file = self.results_path / "observed_objects.csv"
        self.node_observations_file = self.results_path / "nodes_observed.csv"
        self.adr_files = list(self.results_path.glob(f"ADR_*{self.data_suffix}"))
        self.scene_graph_path = config_path.joinpath(self.config.path_to_scene_graph)
        
        # cached data
        self.adr_names = [file.stem.replace("ADR_", "") for file in self.adr_files]
        self.gt_scene_graph = SceneGraph(self.scene_graph_path)
        self.obs_scene_graph = SceneGraph(self.scene_graph_path)
        
    def load_at_timestamp(self, timestamp: float) -> SimulationState:
        """Load simulation state using parallel threading for graph and ADR data"""
        
        # Create base simulation state
        sim_state = SimulationState(
            config=self.config, 
            time=timestamp, 
            gt_scene_graph=None,  # Will be set from graph process
            observed_scene_graph=None  # Will be set from graph process
        )

        # Use concurrent processing for different data types
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Submit graph data loading (one thread)
            graph_future = executor.submit(
                self._load_graph_data_at_timestamp,
                timestamp
            )
            
            # Submit ADR data loading (one thread)
            adr_future = executor.submit(
                self._load_adr_states_threaded,
                timestamp
            ) if self.load_adrs else None
            
            # Wait for results
            graph_data = graph_future.result()
            adr_states = adr_future.result() if adr_future else {}
        
        # Populate scene graphs
        sim_state.gt_scene_graph = copy.deepcopy(self.gt_scene_graph)
        sim_state.observed_scene_graph = copy.deepcopy(self.obs_scene_graph)
        
        # Populate GT objects
        for key in graph_data['gt_objects'].keys():
            for obj in graph_data['gt_objects'][key]:
                parent_node_id = int(obj["parent_node_id"]) if obj["parent_node_id"].isdigit() else obj["parent_node_id"]
                sim_state.gt_scene_graph.nodes[parent_node_id]["children"].append(obj)

        # Populate observed objects
        for key in graph_data['obs_objects'].keys():
            for obj in graph_data['obs_objects'][key]:
                parent_node_id = int(obj["parent_node_id"]) if obj["parent_node_id"].isdigit() else obj["parent_node_id"]
                sim_state.observed_scene_graph.nodes[parent_node_id]["children"].append(obj)

        # Update last observed times
        for node_id in graph_data['node_observations'].keys():
            if len(graph_data['node_observations'][node_id]) > 0:
                last_observed = graph_data['node_observations'][node_id][-1]
                sim_state.gt_scene_graph.nodes[node_id]["last_observed"] = last_observed
                sim_state.observed_scene_graph.nodes[node_id]["last_observed"] = last_observed
        
        # Set loaded data
        sim_state.orders = graph_data['orders']
        sim_state.adr_states = adr_states
        
        return sim_state

    def _load_graph_data_at_timestamp(self, timestamp: float) -> Dict:
        """Load graph data (objects, orders, node observations) at timestamp"""
        return _load_graph_data_at_timestamp(
            str(self.gt_objects_file),
            str(self.obs_objects_file), 
            str(self.orders_file),
            str(self.node_observations_file),
            timestamp,
            self.load_observations,
            self.load_orders,
            self.load_node_observations
        )

    def _load_adr_states_threaded(self, timestamp: float) -> Dict[str, ADRState]:
        """Load ADR states using ThreadPoolExecutor for I/O parallelism"""
        adr_states = []
        
        # Prepare arguments for parallel processing
        adr_args = [
            (str(self.results_path / f"ADR_{adr_uuid}.csv"), adr_uuid, timestamp)
            for adr_uuid in self.adr_names
        ]
        
        with ThreadPoolExecutor(max_workers=self.num_workers) as executor:
            # Submit all ADR loading tasks
            futures = [
                executor.submit(_load_single_adr_state, *args)
                for args in adr_args
            ]
            
            # Collect results as they complete
            for future in as_completed(futures):
                try:
                    adr_state = future.result()
                    if adr_state is not None:
                        adr_states.append(adr_state)
                except Exception as exc:
                    print(f'ADR loading generated an exception: {exc}')
        
        return adr_states

    def load_adr_states_at_timestamp(self, timestamp: float) -> List[ADRState]:
        """Load ADR states in parallel using ThreadPoolExecutor"""
        adr_states = []
        
        with ThreadPoolExecutor(max_workers=self.num_workers) as executor:
            # Submit all ADR loading tasks
            future_to_adr = {
                executor.submit(self.load_adr_state_at_timestamp, adr_uuid, timestamp): adr_uuid 
                for adr_uuid in self.adr_names
            }
            
            # Collect results as they complete
            for future in as_completed(future_to_adr):
                adr_uuid = future_to_adr[future]
                try:
                    adr_state = future.result()
                    if adr_state is not None:
                        adr_states.append(adr_state)
                except Exception as exc:
                    print(f'ADR {adr_uuid} generated an exception: {exc}')
        
        return adr_states

    def load_adr_state_at_timestamp(self, adr_uuid: str, timestamp: float) -> Optional[ADRState]:
        csv_path = self.results_path / f"ADR_{adr_uuid}.csv"
        
        # load latest row
        latest_row = get_latest_row_query(str(csv_path), timestamp)
        if latest_row is None:
            return None
        
        # Parse the fields
        try:
            state = ADRState(
                adr_uuid=adr_uuid,
                status=ADRStatus(int(latest_row['status'])),
                current_node=str(latest_row['current_node']),
                current_edge=ast.literal_eval(latest_row['current_edge']) if pd.notna(latest_row['current_edge']) else None,
                node_exit_time=float(latest_row['node_exit_time']) if pd.notna(latest_row['node_exit_time']) else None,
                edge_travel_time=float(latest_row['edge_travel_time']) if pd.notna(latest_row['edge_travel_time']) else None,
                path=ast.literal_eval(latest_row['path']) if pd.notna(latest_row['path']) else None
            )
            return state
        except Exception as e:
            print(f"Failed to parse ADR state: {e}")
            return None
        
        
    
   

# ADR STATES
# ADRs are stateless. Therefore, the last state contains all the required knowledge.

def load_adr_state_at_timestamp(csv_path: Path, adr_uuid: str, timestamp: float) -> Optional[ADRState]:
    '''csv must be sorted according to timestamp'''
    # Load CSV or Parquet
    df = _try_parquet_first_pandas(str(csv_path))

    # Filter to only rows <= timestamp
    df = df[df['timestamp'] <= timestamp]
    if df.empty:
        return None

    # Find the row with the latest timestamp (last occurrence)
    max_ts = df['timestamp'].max()
    latest_rows = df[df['timestamp'] == max_ts]
    latest_row = latest_rows.iloc[-1]  # Pick the last occurrence (furthest down)
    # Parse the fields
    try:
        state = ADRState(
            adr_uuid=adr_uuid,
            status=ADRStatus(int(latest_row['status'])),
            current_node=str(latest_row['current_node']),
            current_edge=ast.literal_eval(latest_row['current_edge']) if pd.notna(latest_row['current_edge']) else None,
            node_exit_time=float(latest_row['node_exit_time']) if pd.notna(latest_row['node_exit_time']) else None,
            edge_travel_time=float(latest_row['edge_travel_time']) if pd.notna(latest_row['edge_travel_time']) else None,
            path=ast.literal_eval(latest_row['path']) if pd.notna(latest_row['path']) else None
        )
        return state
    except Exception as e:
        print(f"Failed to parse ADR state: {e}")
        return None

def adr_state_generator(csv_path: Path, adr_uuid: str) -> Iterator[Tuple[float, ADRState]]:
    '''csv must be sorted according to timestamp'''
    df = _try_parquet_first_pandas(str(csv_path))

    for idx, row in df.iterrows():
        current_ts = row['timestamp']

        # If this is the last occurrence of this timestamp (look ahead or rely on order)
        is_last_of_timestamp = (
            idx == len(df) - 1 or df.iloc[idx + 1]['timestamp'] != current_ts
        )

        if is_last_of_timestamp:
            try:
                adr_state = ADRState(
                    adr_uuid=adr_uuid,
                    status=ADRStatus(int(row['status'])),
                    current_node=str(row['current_node']),
                    current_edge=ast.literal_eval(row['current_edge']) if pd.notna(row['current_edge']) else None,
                    node_exit_time=float(row['node_exit_time']) if pd.notna(row['node_exit_time']) else None,
                    edge_travel_time=float(row['edge_travel_time']) if pd.notna(row['edge_travel_time']) else None,
                    path=ast.literal_eval(row['path']) if pd.notna(row['path']) else None
                )
                yield current_ts, adr_state
            except Exception as e:
                print(f"Failed to parse ADR state in row {idx}: {e}")

def load_all_adr_states(results_folder: Path, timestamp: float) -> List[ADRState]:
    states: List[ADRState] = []

    for file in results_folder.glob("ADR_*.csv"):
        adr_uuid = file.stem
        state = load_adr_state_at_timestamp(file, adr_uuid, timestamp)
        if state:
            states.append(state)

    return states

def update_sim_state_for_adrs(sim_state: SimulationState, updated_adr_state: ADRState):
    for i, adr_state in enumerate(sim_state.adr_states):
        if updated_adr_state.adr_uuid == adr_state.adr_uuid:
            sim_state.adr_states[i] = updated_adr_state
            return
    # add if it does not exist so far
    sim_state.adr_states.append(updated_adr_state)


# ORDER STATES

def load_order_states_at_timestamp(order_csv_path: Path, input_timestamp: float) -> List[OrderState]:
    '''Optimized order states loading using Polars lazy execution'''
    try:
        # Use optimized Polars query
        rows = get_orders_at_timestamp_query(str(order_csv_path), input_timestamp)
        
        if not rows:
            return []
        
        orders: List[OrderState] = []

        for row in rows:
            # Parse fields
            order_uuid = row['order_uuid']
            time_issued = float(row['time_issued'])
            adr_uuid = row.get('adr_uuid') if row.get('adr_uuid') is not None else None
            time_started = float(row['time_started']) if row.get('time_started') is not None else None
            time_completed = float(row['time_completed']) if row.get('time_completed') is not None else None

            # Determine status
            raw_status = int(row['status'])
            if time_completed is not None and time_completed > input_timestamp:
                if time_started is not None and time_started > input_timestamp:
                    status = OrderStatus.PENDING
                    time_started = None  # hasn't happened yet
                else:
                    status = OrderStatus.IN_PROGRESS
                time_completed = None  # hasn't happened yet
            else:
                status = OrderStatus(raw_status)

            orders.append(OrderState(
                order_uuid=order_uuid,
                status=status,
                time_issued=time_issued,
                adr_uuid=adr_uuid,
                time_started=time_started,
                time_completed=time_completed
            ))

        return orders
        
    except Exception as e:
        print(f"Error loading order states: {e}")
        return []

def order_state_generator(order_csv_path: Path) -> Iterator[Tuple[float, OrderState]]:
    '''csv must be sorted according to time_issued
    generator outputs are not chronologically sorted'''
    df = _try_parquet_first_pandas(str(order_csv_path))

    for _, row in df.iterrows():
        order_uuid = row['order_uuid']
        time_issued = float(row['time_issued'])

        adr_uuid = row['adr_uuid'] if pd.notna(row['adr_uuid']) else None
        time_started: Optional[float] = float(row['time_started']) if pd.notna(row['time_started']) else None
        time_completed: Optional[float] = float(row['time_completed']) if pd.notna(row['time_completed']) else None

        # 1. Yield state at time_issued → PENDING (only if it is not immediately processed)
        if time_issued != time_started:
            yield (
                time_issued,
                OrderState(
                    order_uuid=order_uuid,
                    status=OrderStatus.PENDING,
                    time_issued=time_issued,
                    adr_uuid=adr_uuid,
                    time_started=None,
                    time_completed=None
                )
            )

        # 2. If time_started is present → IN_PROGRESS
        if time_started is not None:
            yield (
                time_started,
                OrderState(
                    order_uuid=order_uuid,
                    status=OrderStatus.IN_PROGRESS,
                    time_issued=time_issued,
                    adr_uuid=adr_uuid,
                    time_started=time_started,
                    time_completed=None
                )
            )

        # 3. If time_completed is present → COMPLETED
        if time_completed is not None:
            yield (
                time_completed,
                OrderState(
                    order_uuid=order_uuid,
                    status=OrderStatus.COMPLETED,
                    time_issued=time_issued,
                    adr_uuid=adr_uuid,
                    time_started=time_started,
                    time_completed=time_completed
                )
            )

def update_sim_state_for_orders(sim_state: SimulationState, updated_order_state: OrderState):
    if (updated_order_state.time_started is None or
            (updated_order_state.time_completed is None and updated_order_state.time_issued == updated_order_state.time_started)):
        sim_state.orders.append(updated_order_state)
    else:
        for order_state in reversed(sim_state.orders):
            if updated_order_state.order_uuid == order_state.order_uuid:
                order_state = updated_order_state
                break





# NODE OBSERVATIONS

def load_node_observations_before(csv_path: Path, input_timestamp: float) -> Dict:
    '''Optimized node observations loading using Polars lazy execution'''
    try:
        # Use optimized Polars query
        rows = get_node_observations_query(str(csv_path), input_timestamp)
        
        if not rows:
            return {}
        
        node_observations = {}

        for row in rows:
            # Parse fields
            timestamp = row['timestamp']
            observed_nodes_raw = row.get('observed_nodes')
            
            # Handle observed_nodes parsing
            if observed_nodes_raw is not None:
                try:
                    observed_nodes_at_timestamp = ast.literal_eval(observed_nodes_raw)
                except (ValueError, SyntaxError):
                    observed_nodes_at_timestamp = []
            else:
                observed_nodes_at_timestamp = []

            for node in observed_nodes_at_timestamp:
                if node in node_observations:
                    node_observations[node].append(timestamp)
                else:
                    node_observations[node] = [timestamp]

        return node_observations
        
    except Exception as e:
        print(f"Error loading node observations: {e}")
        return {}

def node_observations_generator(csv_path: Path) -> Iterator[Tuple[float, List[str]]]:
    '''csv must be sorted according to timestamp'''
    df = _try_parquet_first_pandas(str(csv_path))

    for _, row in df.iterrows():
        timestamp = float(row['timestamp'])
        observed_nodes_at_timestamp = ast.literal_eval(row['observed_nodes']) if pd.notna(row['observed_nodes']) else None
        yield (timestamp, observed_nodes_at_timestamp)

def update_sim_state_for_node_observations(sim_state: SimulationState, observed_nodes_at_timestamp: List[str]):
    timestamp = sim_state.time
    for observed_node in observed_nodes_at_timestamp:
        # update gt. Removing/adding childs is not done here (done based on gt_objects.csv).
        sim_state.gt_scene_graph.nodes[observed_node]["last_observed"] = timestamp
        for child in sim_state.gt_scene_graph.nodes[observed_node]["children"]:
            child["last_observed"] = timestamp
        
        # update obs. Removing/adding childs is not done here (done based on observed_objects.csv).
        sim_state.observed_scene_graph.nodes[observed_node]["last_observed"] = timestamp
        for child in sim_state.observed_scene_graph.nodes[observed_node]["children"]:
            child["last_observed"] = timestamp


# OBJECTS

def load_gt_objects_at_timestamp(csv_path: Path, timestamp: float):
    '''Optimized ground truth objects loading using Polars lazy execution'''
    try:
        # Use optimized Polars query
        rows = get_objects_at_timestamp_query(str(csv_path), timestamp)
        
        if not rows:
            return {}
        
        node_objects = {}
        
        for row in rows:
            # Parse fields
            deletion_time = row.get('deletion_time')
            
            id = row['id']
            type = row['type']
            spawn_time = float(row['spawn_time'])
            parent_node_id = row['parent_node_id']
            footprint = float(row['footprint'])
            expected_lifetime = "TODO: Read from config"

            # structure copied from sim.py
            object_dict = {
                "id": id,
                "type": type,
                "lifetime": (deletion_time - spawn_time) if deletion_time is not None else None,
                "spawn_time": spawn_time,
                "parent_node_id": parent_node_id,
                "footprint": footprint,
                "expected_lifetime": expected_lifetime
            }
            
            if parent_node_id in node_objects:
                node_objects[parent_node_id].append(object_dict)
            else:
                node_objects[parent_node_id] = [object_dict]

        return node_objects
        
    except Exception as e:
        print(f"Error loading GT objects: {e}")
        return {}

def gt_objects_generator(csv_path: Path) -> Iterator[Tuple[float, Dict]]:
    '''csv must be sorted according to spawn_time'''
    df = _try_parquet_first_pandas(str(csv_path))

    for _, row in df.iterrows():
        id = row['id']
        type = row['type']
        spawn_time = float(row['spawn_time'])
        deletion_time = float(row['deletion_time'])
        parent_node_id = row['parent_node_id']
        footprint = float(row['footprint'])
        expected_lifetime = "TODO: Read from config"

        # structure copied from sim.py    
        object_dict = {"id": id,
                       "type": type,
                       "lifetime": deletion_time - spawn_time,
                       "spawn_time": spawn_time,
                       "parent_node_id": parent_node_id,
                       "footprint": footprint,
                       "expected_lifetime": expected_lifetime}
        yield (spawn_time, object_dict)
        yield (deletion_time, object_dict)

def update_sim_state_for_gt_objects(sim_state: SimulationState, updated_object: Dict):
    if sim_state.time == updated_object["spawn_time"]:
        # object is added
        sim_state.gt_scene_graph.nodes[updated_object["parent_node_id"]]["children"].append(updated_object)
    else:
        # object is deleted
        sim_state.gt_scene_graph.nodes[updated_object["parent_node_id"]]["children"].remove(updated_object)

def load_obs_objects_at_timestamp(csv_path: Path, timestamp: float):
    '''Optimized observed objects loading using Polars lazy execution'''
    try:
        # Use optimized Polars query
        rows = get_objects_at_timestamp_query(str(csv_path), timestamp)
        
        if not rows:
            return {}
        
        node_objects = {}
        
        for row in rows:
            # Parse fields - observed objects have different structure
            id = row['id']
            type = row['type']
            spawn_time = float(row['spawn_time'])
            parent_node_id = row['parent_node_id']
            footprint = float(row['footprint'])
            expected_lifetime = "TODO: Read from config"

            # structure copied from observation_model.py
            # !! Differs from ground_truth semi-static objects (deletion_time instead of lifetime)
            object_dict = {
                "id": id,
                "type": type,
                "deletion_time": None,  # For observed objects, this starts as None
                "spawn_time": spawn_time,
                "parent_node_id": parent_node_id,
                "footprint": footprint,
                "expected_lifetime": expected_lifetime
            }
            
            if parent_node_id in node_objects:
                node_objects[parent_node_id].append(object_dict)
            else:
                node_objects[parent_node_id] = [object_dict]

        return node_objects
        
    except Exception as e:
        print(f"Error loading observed objects: {e}")
        return {}

def obs_objects_generator(csv_path: Path) -> Iterator[Tuple[float, Dict]]:
    '''csv must be sorted according to spawn_time'''
    df = _try_parquet_first_pandas(str(csv_path))

    for _, row in df.iterrows():
        id = row['id']
        type = row['type']
        spawn_time = float(row['spawn_time'])
        deletion_time: Optional[float] = float(row['deletion_time']) if pd.notna(row['deletion_time']) else None
        parent_node_id = row['parent_node_id']
        footprint = float(row['footprint'])
        expected_lifetime = "TODO: Read from config"

        # structure copied from observation_model.py
        # !! Differs from ground_truth semi-static objects (deletion_time instead of lifetime)
        object_dict = {"id": id,
                       "type": type,
                       "deletion_time": None,
                       "spawn_time": spawn_time,
                       "parent_node_id": parent_node_id,
                       "footprint": footprint,
                       "expected_lifetime": expected_lifetime}
        print(f"yield for {spawn_time}")
        yield (spawn_time, object_dict)

        if deletion_time is not None:
            object_dict["deletion_time"] = deletion_time
            print(f"yield for {deletion_time}")
            yield (deletion_time, object_dict)

def update_sim_state_for_observed_objects(sim_state: SimulationState, updated_object: Dict):
    if sim_state.time == updated_object["spawn_time"]:
        # object is added
        sim_state.observed_scene_graph.nodes[updated_object["parent_node_id"]]["children"].append(updated_object)
    else:
        # object is deleted
        sim_state.observed_scene_graph.nodes[updated_object["parent_node_id"]]["children"].remove(updated_object)


# SIMULATION STATE GENERATOR

def tag_generator(gen, index):
    return ((timestamp, index, event_data) for (timestamp, event_data) in gen)

def resimulation_generator(
        initial_sim_state: SimulationState,
        generators: List[Iterator[Tuple[float, Any]]],
        update_functions: List[Callable[[SimulationState, Any], SimulationState]],
        simulate_until: float = float('inf')
) -> Iterator[SimulationState]:
    """
    initial_sim_state: Initial simulation state, containing scene graphs and config
    generators: List of sorted iterators yielding (timestamp, event_data)
    update_functions: One function per generator, taking the current state and event_data
                      and returning an updated state.
    simulate_until: States will be resimulated until this timestamp is reached.
    """
    assert len(generators) == len(update_functions), "Each generator must have an update function"

    # Tag each generator with its index to associate it with the correct update function
    tagged_generators = [tag_generator(gen, i) for i, gen in enumerate(generators)
    ]

    # Merge all tagged generators chronologically
    merged_events = merge(*tagged_generators, key=lambda x: x[0])

    state: SimulationState  = initial_sim_state

    for timestamp, source_idx, event_data in merged_events:
        print(f"timestamp: {timestamp}, index: {source_idx}")
        if timestamp > simulate_until:
            break
        state = copy.deepcopy(state)
        state.time = timestamp
        # state is updated
        update_functions[source_idx](state, event_data)
        yield state

def get_simulation_history_until(results_path: Path,
                                 config_path: Path,
                                 until_timestamp: float,
                                 ignore_node_observations: bool = False,
                                 ignore_orders: bool = False,
                                 ignore_adrs: bool = False):
    # Initialize simulation state
    config = load_config(config_path)
    scene_graph_path = config_path.joinpath(config.path_to_scene_graph)
    gt_scene_graph = SceneGraph(scene_graph_path)
    obs_scene_graph = SceneGraph(scene_graph_path)
    state = SimulationState(config=config, time=0.0, gt_scene_graph=gt_scene_graph, observed_scene_graph=obs_scene_graph)

    # order of generators and update_functions must match!
    generators = [
        gt_objects_generator(results_path.joinpath("gt_objects.csv")),
        obs_objects_generator(results_path.joinpath("observed_objects.csv"))
    ]
    update_functions = [
        update_sim_state_for_gt_objects,
        update_sim_state_for_observed_objects
    ]
    if not ignore_node_observations:
        generators.append(node_observations_generator(results_path.joinpath("nodes_observed.csv")))
        update_functions.append(update_sim_state_for_node_observations)
    if not ignore_orders:
        generators.append(order_state_generator(results_path.joinpath("orders.csv")))
        update_functions.append(update_sim_state_for_orders)
    if not ignore_adrs:
        for file in results_path.glob("ADR_*.csv"):
            adr_uuid = file.stem
            gen = adr_state_generator(str(file), adr_uuid)
            generators.append(gen)
            update_functions.append(update_sim_state_for_adrs)

    # If the function should not behave as a generator, keep the following lines
    history: List[SimulationState] = list(resimulation_generator(state, generators, update_functions, until_timestamp))
    return history

    # If the function should behave as a generator, comment out the lines above and comment in the following line
    # yield from resimulation_generator(state, generators, update_functions, until_timestamp)

def get_simulation_state_at(results_path: Path,
                            config_path: Path,
                            timestamp: float):
    config = load_config(config_path)
    scene_graph_path = config_path.joinpath(config.path_to_scene_graph)
    gt_scene_graph = SceneGraph(scene_graph_path)
    obs_scene_graph = SceneGraph(scene_graph_path)
    state = SimulationState(config=config, time=timestamp, gt_scene_graph=gt_scene_graph, observed_scene_graph=obs_scene_graph)

    gt_objects = load_gt_objects_at_timestamp(results_path.joinpath("gt_objects.csv"), timestamp)
    obs_objects = load_obs_objects_at_timestamp(results_path.joinpath("observed_objects.csv"), timestamp)
    node_observations = load_node_observations_before(results_path.joinpath("nodes_observed.csv"), timestamp)

    for key in gt_objects.keys():
        for obj in gt_objects[key]:
            # to get either int or str type
            parent_node_id = int(obj["parent_node_id"]) if obj["parent_node_id"].isdigit() else obj["parent_node_id"]
        [state.gt_scene_graph.nodes[parent_node_id]["children"].append(obj) for obj in gt_objects[key]]

    for key in obs_objects.keys():
        for obj in obs_objects[key]:
            # to get either int or str type
            parent_node_id = int(obj["parent_node_id"]) if obj["parent_node_id"].isdigit() else obj["parent_node_id"]
        [state.observed_scene_graph.nodes[parent_node_id]["children"].append(obj) for obj in obs_objects[key]]

    for node_id in node_observations.keys():
        if len(node_observations[node_id]) > 0:
            last_observed = node_observations[node_id][-1]
            state.gt_scene_graph.nodes[node_id]["last_observed"] = last_observed
            state.observed_scene_graph.nodes[node_id]["last_observed"] = last_observed

    state.orders = load_order_states_at_timestamp(results_path.joinpath("orders.csv"), timestamp)
    state.adr_states = load_all_adr_states(results_path, timestamp)

    return state
