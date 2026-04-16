from dataclasses import dataclass, asdict, field
from typing import Dict, List, Optional, Tuple
from enum import IntEnum
import json

from des4sg.simulation_config import SimulationConfig
from scene_graph_generator.scene_graph import SceneGraph

from des4sg.utils import get_unique_filename, seconds_to_time

class ADRStatus(IntEnum):
    """Status of an ADR"""
    IDLE = 0
    MOVING = 1
    WAITING = 2
    UNLOADING = 3
    LOADING = 4
    
class OrderStatus(IntEnum):
    """Status of an order"""
    PENDING = 0
    IN_PROGRESS = 1
    COMPLETED = 2
    CANCELLED = 3
    FAILED = 4

@dataclass
class ADRState:
    """State of an ADR"""
    adr_uuid: str
    status: ADRStatus
    current_node: str
    current_edge: Optional[Tuple[str,str]] = None
    node_exit_time: Optional[float] = None
    edge_travel_time: Optional[float] = None
    path: Optional[List[str]] = None
    
@dataclass
class OrderState:
    """State of an order"""
    # General
    order_uuid: str
    status: OrderStatus
    time_issued: float

    # When order gets assigned to ADR
    adr_uuid: Optional[str] = None
    expected_completion: Optional[float] = None
    no_objects_completion: Optional[float] = None
    
    # Time Statistics
    time_started: Optional[float] = None
    time_completed: Optional[float] = None
    time_returned_to_depot: Optional[float] = None

@dataclass
class SimulationState:
    """Complete state representation of the simulation"""
    # Configuration
    config: SimulationConfig
    
    # simulation 
    time: float

    # Scene Graph
    gt_scene_graph: SceneGraph
    observed_scene_graph: SceneGraph
    
    # ADRs
    adr_states: List[ADRState] = field(default_factory=list)
    
    # orders:
    orders: List[OrderState] = field(default_factory=list)

    def scene_graphs_to_json(self, path_gt, path_obs):
        self.gt_scene_graph.save_to_json(path_gt)
        self.observed_scene_graph.save_to_json(path_obs)

    def to_json(self, output_directory):
        data = asdict(self)

        # Remove config
        data.pop('config')

        path_gt = get_unique_filename(output_directory.joinpath('scene_graph_gt_' + seconds_to_time(self.time) + '.json'))
        path_obs = get_unique_filename(output_directory.joinpath('scene_graph_obs_' + seconds_to_time(self.time) + '.json'))
        path_state = get_unique_filename(output_directory.joinpath('simulation_state_' + seconds_to_time(self.time) + '.json'))

        self.scene_graphs_to_json(path_gt, path_obs)

        # Only store file paths
        data['gt_scene_graph'] = str(path_gt)
        data['observed_scene_graph'] = str(path_obs)

        # Write final JSON file
        with open(path_state, 'w') as f:
            json.dump(data, f, indent=2)
