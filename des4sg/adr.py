import simpy
import numpy as np
from typing import Tuple
from des4sg.order import Order
from des4sg.states import ADRStatus, ADRState
from des4sg.static_route_planner import StaticRoutePlanner

class Depot:
    def __init__(self, sim, gt_scene_graph, capactiy) -> None:
        self.sim = sim
        self.adr_storage = simpy.Store(self.sim.env, capacity=capactiy)
        self.node_id = self.get_depot_id(gt_scene_graph)
        

    @property 
    def adrs_available(self):
        return len(self.adr_storage.items)
    
    def get_depot_id(self, scene_graph):
        # Get the depot node ID from the scene graph by iterating through the nodes and checking for type "depot"
        for node_id, data in scene_graph.nodes(data=True):
            if data.get("type") == "depot":
                return node_id

        # If the depot is not found
        raise ValueError("Depot node not found in the scene graph.")
    

class ADR:
    state: ADRState

    def __init__(self, sim, uuid:str, depot:Depot, route_planner_class):
        self.sim = sim
        self.depot = depot
        self.state = ADRState(uuid, ADRStatus.IDLE, self.depot.node_id)
        self.last_planed = None
        self.route_planner = route_planner_class(sim)
        self.static_route_planner = StaticRoutePlanner(sim)

        sim.env.process(self.register_in_depot())

    def register_in_depot(self):
        self.state.status = ADRStatus.IDLE
        yield self.depot.adr_storage.put(self)

    def return_to_depot(self):
        # drive back to depot
        yield self.sim.env.process(self.drive_to_node_process(self.depot.node_id))

        yield self.sim.env.process(self.register_in_depot())

    def drive_to_node_process(self, target_node_id):
        self.state.path = self.route_planner.plan_path(self.state, target_node_id)
        self.last_planed = self.sim.env.now

        while target_node_id != self.state.current_node:
            previous_node = self.state.current_node
            next_node = self.state.path[1]
            yield self.sim.env.process(self.drive_to_next_node(next_node))
            self.observe_environment()
            penalty_time = self.sim.penalty_model_gt.get_node_penalty((self.state.current_node,
                                                                       self.sim.sim_state.gt_scene_graph.nodes[self.state.current_node]),
                                                                      self.sim.env.now)
            if penalty_time > 0:
                # replan path to maybe avoid the penalty
                self.state.path = self.route_planner.plan_path(self.state, target_node_id)
                self.last_planed = self.sim.env.now
                # If the node is already the last node or if the ADR still wants to pass the node, the penalty time must expire.
                # In the other case (vehicle moves back to previous node), no penalty and no second observation/replanning is required.
                if len(self.state.path) < 2 or self.state.path[1] != previous_node:
                    yield self.sim.env.timeout(penalty_time)
                    self.sim.logger.log(f"ADR drives through node with penalty time of {penalty_time}")
                    self.observe_environment()
                else:
                    continue

            if self.state.current_node != target_node_id:
                if self.sim.env.now - self.last_planed >= self.sim.sim_state.config.adr_max_time_to_replaning:
                    # replan path
                    self.state.path = self.route_planner.plan_path(self.state, target_node_id)
                    self.last_planed = self.sim.env.now
                elif self.state.path and self.state.path[1] == self.state.current_node:
                    # After each successful movement without replaning delete the first node in the path, because it is already passed by.
                    self.state.path.pop(0)

        self.state.path = None
        # reset route planner
        self.route_planner.__init__(self.sim)

    def drive_to_next_node(self, next_node_id):
        self.state.current_edge = (str(self.state.current_node),str(next_node_id))
        self.state.node_exit_time = self.sim.env.now
        self.state.edge_travel_time = self.calculate_travel_time(next_node_id)
        self.state.status = ADRStatus.MOVING
        self.sim.logger.log(f'{self.state.adr_uuid} drives to node {next_node_id}')
        yield self.sim.env.timeout(self.state.edge_travel_time)

        self.state.current_node = next_node_id
        self.state.current_edge = None
        self.state.node_exit_time = None
        self.state.edge_travel_time = None
        self.sim.logger.log(f'{self.state.adr_uuid} arrived at node {next_node_id}')

    def observe_environment(self):
        # Perform observation immediately (might be changed in future versions)
        self.sim.observation_model.observe_at_node(self.state.current_node)
        self.sim.logger.log(f'{self.state.adr_uuid} observed environment at node {self.state.current_node}')

    def order_execution_process(self, order:Order):
        # estimate completion time with utilized route planner
        path_cost = self.route_planner.estimate_path_cost(self.state, order.destination)
        order_completion_estimation = path_cost + 2 * self.sim.sim_state.config.transfer_time_mean + self.sim.env.now

        # calculate completion time if objects are ignored
        path_cost_no_objects = self.static_route_planner.estimate_path_cost(self.state, order.destination)
        order_completion_no_objects = (path_cost_no_objects + 2 * self.sim.sim_state.config.transfer_time_mean
                                        + self.sim.env.now)

        self.sim.register_order_completion_estimation(order, order_completion_estimation, order_completion_no_objects)

        # load at depot
        self.state.status = ADRStatus.LOADING
        transfer_time = self.sample_transfer_time()
        self.sim.logger.log(f'{self.state.adr_uuid} loading will take {transfer_time} s.')
        yield self.sim.env.timeout(transfer_time)
        self.sim.logger.log(f'{self.state.adr_uuid} loaded.')

        # drive to destination node
        yield self.sim.env.process(self.drive_to_node_process(order.destination))
        self.sim.logger.log(f'{self.state.adr_uuid} arrived at destination node.')

        # unload at destination node
        self.state.status = ADRStatus.UNLOADING
        transfer_time = self.sample_transfer_time()
        self.sim.logger.log(f'{self.state.adr_uuid} unloading will take {transfer_time} s.')
        yield self.sim.env.timeout(self.sim.sim_state.config.transfer_time_mean)
        self.sim.logger.log(f'{self.state.adr_uuid} unloaded.')
        self.sim.finish_order(order)

        # return to depot
        yield self.sim.env.process(self.return_to_depot())
        self.sim.logger.log(f'{self.state.adr_uuid} returned to depot.')
        self.sim.register_returned_to_depot(order)

    def sample_transfer_time(self):
        return max(0, np.random.normal(self.sim.sim_state.config.transfer_time_mean,
                                       self.sim.sim_state.config.transfer_time_standard_deviation))

    def calculate_travel_time(self, next_node_id):
        edge_data = self.sim.sim_state.gt_scene_graph[self.state.current_node][next_node_id]
        if 'relation' in edge_data and edge_data['relation'] == 'access_edge':
            # no travel time, loading/unloading is handled separately
            return 0

        edge_cost = edge_data['cost']
        velocity = self.sim.sim_state.config.adr_velocity
        travel_time = edge_cost / velocity

        return travel_time
