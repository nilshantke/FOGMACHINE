from des4sg.distribution_server import DistributionServer

class SimpleDistributionServer(DistributionServer): 
    def __init__(self, sim):
        super().__init__(sim)
        
    def get_lifetime_distribution_for_object_at_node(self, node_id, object_type):
        node_type = self.sim.sim_state.gt_scene_graph.nodes[node_id]["type"]
        for poi in self.sim.sim_state.config.pois_for_semi_static_objects:
            if str(node_type) in poi.types:
                for object in poi.arriving_objects:
                    if str(object.type) == str(object_type):
                        return object.lifetime
        return None
    
    def get_arrival_distribution_for_object_at_node(self, node_id, object_type):
        node_type = self.sim.sim_state.gt_scene_graph.nodes[node_id]["type"]
        for poi in self.sim.sim_state.config.pois_for_semi_static_objects:
            if str(node_type) in poi.types:
                for object in poi.arriving_objects:
                    if str(object.type) == str(object_type):
                        return object.hourly_arrival_rate
        return None
