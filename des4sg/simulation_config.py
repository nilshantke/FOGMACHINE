from dataclasses import dataclass
from dataclasses_json import dataclass_json
from typing import List, Dict
@dataclass_json
@dataclass
class ParentNode:
    node_type: str
    capacity: int

@dataclass_json
@dataclass
class ArrivingObjectConfig:
    type: str
    hourly_arrival_rate: List[float]
    lifetime: float
    possible_parent_nodes_with_capacity: List[ParentNode]  # List of ParentNode with type and capacity
    arrival_spawn_factor: float = 1.0 # 1.0 is the default value if not given in json

@dataclass_json
@dataclass
class POIConfig:
    name: str
    num_of_buildings: int
    types: List[str]
    arriving_objects: List[ArrivingObjectConfig]

@dataclass_json
@dataclass
class OrderConfig:
    name: str
    building_types: List[str]
    distribution: str
    hourly_rates: List[float]

@dataclass_json
@dataclass
class SimulationConfig:
    path_to_scene_graph: str
    path_to_observation_dependencies: str

    # simulation
    max_time: float
    random_seed: int

    # scaling factor for order_generation and n_adrs
    order_generation_scaling_factor: float

    # depot parameters
    n_adrs: int
    depot_radius: float

    # adr parameters
    adr_velocity: float
    adr_observation_radius: float
    adr_max_time_to_replaning: float  # Maximum time before re-planning a path

    # transfer time when destination node was reached
    transfer_time_mean: float
    transfer_time_standard_deviation: float

    # Semi-static object behavior
    objects_footprint: Dict[str, float]

    pois_for_semi_static_objects: List[POIConfig]
    
    order_categories: List[OrderConfig]
