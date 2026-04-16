from dataclasses import dataclass
from typing import List, Optional, Tuple
from des4sg.states import ADRStatus, OrderStatus
@dataclass
class ADRStateRecord:
    """State of an ADR as it is recorded in the csv file"""
    timestamp: float
    status: ADRStatus
    current_node: str
    current_edge: Optional[Tuple[str,str]] = None #Tuple of start and end node IDs
    node_exit_time: Optional[float] = None
    edge_travel_time: Optional[float] = None
    path: Optional[List[str]] = None

    def has_same_state_as(self, other):
        return (self.status == other.status
                and self.current_node == other.current_node
                and self.current_edge == other.current_edge
                and self.node_exit_time == other.node_exit_time
                and self.edge_travel_time == other.edge_travel_time
                and self.path == other.path)
