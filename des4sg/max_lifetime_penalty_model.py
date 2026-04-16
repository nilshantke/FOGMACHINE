from des4sg.penalty_model import PenaltyModel

class MaxLifetimePenaltyModel(PenaltyModel):

    def get_node_penalty(self, node_tuple, node_arrival_timestamp):
        # penalty time cannot be negative
        penalty_time = 0

        for child in node_tuple[1]['children']:
            remaining_lifetime = child['spawn_time'] + child['lifetime'] - node_arrival_timestamp
            penalty_time = max(remaining_lifetime, penalty_time)

        return penalty_time
