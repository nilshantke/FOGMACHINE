import networkx as nx
from des4sg.route_planner import RoutePlanner

class SimpleRoutePlanner(RoutePlanner): 
    def __init__(self, sim, weight: str = 'cost'):
        super().__init__(sim, weight)
        self.previous_node = None
        self.current_node = None
        self.adr_velocity_inverse = 1 / self.sim.sim_state.config.adr_velocity

    def check_if_access_edge(self, d):
        if d.get('relation', "") != "access_edge":
            self.sim.logger.log(f"Edge {d} is not an access edge but has no weight.")
        return 0

    def calculate_remaining_lifespan(self, semi_static_object):
        remaining_lifetime = semi_static_object['spawn_time'] + semi_static_object['lifetime'] - self.sim.env.now
        return max(remaining_lifetime, 0)

    def dynamic_weight(self, u, v, d):
        if self.weight in d:
            base_weight = d[self.weight] * self.adr_velocity_inverse
        else:
            base_weight = self.check_if_access_edge(d)

        node_penalty = self.sim.penalty_model_obs.get_node_penalty((v, self.sim.sim_state.observed_scene_graph.nodes[v]),
                                                                   self.sim.env.now)

        # if current_node u is blocked, vehicle can return immediately but if it wants to pass, the penalty time has to expire
        if u == self.adr_state.current_node and v != self.previous_node:
            node_penalty += self.sim.penalty_model_obs.get_node_penalty((u, self.sim.sim_state.observed_scene_graph.nodes[u]),
                                                                        self.sim.env.now)
        return base_weight + node_penalty

    def prepare_routing(self, adr_state):
        self.adr_state = adr_state
        self.current_node = self.adr_state.current_node
        if self.adr_state.path != None and len(self.adr_state.path) > 1 and self.adr_state.path[1] == self.current_node:
            self.previous_node = self.adr_state.path[0]
        else:
            self.previous_node = None

    def euclidean_heuristic(self, u, v):
        pos_u = self.sim.sim_state.observed_scene_graph.nodes[u]['geometry']['coordinates']
        pos_v = self.sim.sim_state.observed_scene_graph.nodes[v]['geometry']['coordinates']
        # Calculating euclidean distance this way for epsg:3857 coordinates has a small error,
        # but should be sufficient for the heuristic
        return ((pos_u[0] - pos_v[0]) ** 2 + (pos_u[1] - pos_v[1]) ** 2) ** 0.5 * self.adr_velocity_inverse

    def plan_path(self, adr_state, target):
        self.prepare_routing(adr_state)

        # path = nx.shortest_path(self.sim.sim_state.observed_scene_graph, self.current_node, target, self.dynamic_weight)
        path = nx.astar_path(self.sim.sim_state.observed_scene_graph, self.current_node, target,
                             heuristic=self.euclidean_heuristic, weight=self.dynamic_weight)
        return path

    def estimate_path_cost(self, adr_state, target):
        self.prepare_routing(adr_state)

        # cost = nx.shortest_path_length(self.sim.sim_state.observed_scene_graph, self.current_node, target, self.dynamic_weight)
        cost = nx.astar_path_length(self.sim.sim_state.observed_scene_graph, self.current_node, target,
                                           heuristic=self.euclidean_heuristic, weight=self.dynamic_weight)
        return cost
