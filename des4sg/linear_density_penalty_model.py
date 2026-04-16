from des4sg.penalty_model import PenaltyModel

class LinearDensityPenaltyModel(PenaltyModel):
    def __init__(self, sim):
        super().__init__(sim)
        self.setup()

    def setup(self, adr_width = 1.0, walkway_width = 1.8, walkway_length = 20):
        # maybe extend config and extract it from there
        self.walkway_length = walkway_length
        self.adr_width = adr_width
        self.adr_velocity = self.sim.sim_state.config.adr_velocity

        # see Richtlinien für die Anlage von Stadtstraßen RASt
        # there, the usable walkway width is 1.8 m
        self.walkway_width = walkway_width

        full_area = self.walkway_length * self.walkway_width
        adr_min_area = self.walkway_length * self.adr_width
        self.available_area = full_area - adr_min_area
        self.default_travel_time = self.walkway_length / self.adr_velocity
        self.node_penalty_store = {}

    @staticmethod    
    def lifetime_sort(child):
        return child['lifetime'] + child['spawn_time']

    def update_all_penalties(self, node_tuples):
        self.node_penalty_store = {node[0]: self.calculate_node_penalty(node[1]) for node in node_tuples}

    def update_node_penalty(self, node_tuple):
        self.node_penalty_store[node_tuple[0]] = self.calculate_node_penalty(node_tuple[1])

    def get_node_penalty(self, node_tuple, node_arrival_timestamp):
        penalty_time, depends_on_arrival = self.node_penalty_store[node_tuple[0]]
        if depends_on_arrival:
            penalty_time = penalty_time - node_arrival_timestamp
        return penalty_time

    def calculate_node_penalty(self, node_data):
        '''returns a tuple: penalty_time (float), depends_on_arrival_timestamp (bool)
        if depends_on_arrival_timestamp is True, the node_arrival_time must be substracted from the penalty_time'''
        children = node_data.get('children', [])
        if not children:
            return 0, False
        
        occupied_area = sum(child['footprint'] for child in children)

        if occupied_area == 0:
            return 0, False
        else:
            occupancy_ratio = occupied_area / self.available_area
            
            if occupancy_ratio < 1:
                return self.get_additional_travel_time(occupancy_ratio), False
            else:
                sorted_children = sorted(children, key=LinearDensityPenaltyModel.lifetime_sort)
                index = -1
                while occupancy_ratio >= 1:
                    index += 1
                    occupied_area -= sorted_children[index]['footprint']
                    occupancy_ratio = occupied_area / self.available_area
                remaining_lifetime = sorted_children[index]['spawn_time'] + sorted_children[index]['lifetime']
                return remaining_lifetime + self.get_additional_travel_time(occupancy_ratio), True

    def get_additional_travel_time(self, occupancy_ratio):
        current_velocity = self.adr_velocity * (1 - occupancy_ratio)
        current_travel_time = self.walkway_length / current_velocity
        additional_travel_time = current_travel_time - self.default_travel_time
        return additional_travel_time
