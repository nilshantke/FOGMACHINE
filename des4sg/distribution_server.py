
from abc import ABC, abstractmethod

class DistributionServer(ABC):
    def __init__(self, sim):
        self.sim = sim
        

    @abstractmethod
    def get_lifetime_distribution_for_object_at_node(self, node_id, object_type):
        pass
    
    @abstractmethod
    def get_arrival_distribution_for_object_at_node(self, node_id, object_type):
        pass
    