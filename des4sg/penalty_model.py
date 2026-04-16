from abc import ABC, abstractmethod

class PenaltyModel(ABC):
    def __init__(self, sim):
        self.sim = sim

    def update_all_penalties(self, node_tuples):
        pass

    def update_node_penalty(self, node_tuple):
        pass

    @abstractmethod
    def get_node_penalty(self, node_tuple, node_arrival_timestamp):
        pass
