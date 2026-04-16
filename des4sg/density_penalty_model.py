import numpy as np

from des4sg.penalty_model import PenaltyModel

class DensityPenaltyModel(PenaltyModel):
    def __init__(self, sim):
        super().__init__(sim)
        self.setup()

    def setup(self):
        # TODO: perform setup process here to avoid repeating calculations at any get_node_penalty function call
        pass

    def get_node_penalty(self, node_tuple, node_arrival_timestamp):
        # THE FOLLOWING VALUES ARE ASSUMED HARDCODED VALUES AND NOT FINAL VALUES!
        distance = 20 # 20 m assumed for calculation of penalty time from decreased velocity
        velocity = self.sim.sim_state.config.adr_velocity
        design_parameter = 0.5
        area_trashcan = 0.5
        area_bicycle = 1.0
        area_car = 5.0

        occupied_area = 0.0

        for child in node_tuple[1]['children']:
            child_type = child['type']
            if child_type == "trashcan":
                occupied_area += area_trashcan
            elif child_type == "bicycle":
                occupied_area += area_bicycle
            elif child_type == "car":
                occupied_area += area_car
            else:
                self.sim.logger.log("Unknown type of semi-static object.")
        
        if occupied_area == 0.0:
            return 0
        else:
            default_travel_time = distance / velocity
            current_velocity = velocity * (1 - np.exp(-design_parameter * (1 / occupied_area)))
            current_travel_time = distance / current_velocity
            penalty_time = current_travel_time - default_travel_time
            return penalty_time
