from des4sg.states import ADRState
from abc import ABC, abstractmethod

class RoutePlanner(ABC):
    adr_state: ADRState
    def __init__(self, sim, weight: str = 'cost'):
        self.sim = sim
        self.weight = weight
        self.adr_state = None

    @abstractmethod
    def plan_path(self, adr_state, target):
        pass

    @abstractmethod
    def estimate_path_cost(self, adr_state, target):
        pass
