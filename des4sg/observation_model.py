from shapely.geometry import shape
import json
import copy
class ObservationModel:

    def __init__(self, sim, path_to_observation_dependencies):
        self.observed_records = sim.observed_records
        self.observed_arrivals = sim.observed_arrivals
        self.nodes_observed_records = sim.nodes_observed_records
        self.logger = sim.logger
        self.env = sim.env
        self.observed_scene_graph = sim.sim_state.observed_scene_graph
        self.gt_scene_graph = sim.sim_state.gt_scene_graph
        self.observation_radius = sim.sim_state.config.adr_observation_radius
        self.penalty_model_obs = sim.penalty_model_obs
        self.flush_to_disk = sim.flush_to_disk
        self._stream_writers = sim._stream_writers  # shared reference, populated after _open_stream_writers
        with open(path_to_observation_dependencies, "r") as f:
            self.spatial_dependencies = json.load(f)
        return

    
    def observe_at_node(self, node_id):
        """Observe a node and its nearby nodes within the observation radius. Copies their data from the ground truth graph to the observed graph."""
        
        if node_id not in self.gt_scene_graph:
            raise ValueError(f"Node {node_id} not found in ground truth scene graph.")
        
        observation_time = self.env.now
        nodes_to_observe = [node_id] + self.spatial_dependencies.get(str(node_id))
        if self.flush_to_disk:
            self._stream_writers['nodes_obs'].writerow({'timestamp': observation_time, 'observed_nodes': nodes_to_observe})
        else:
            self.nodes_observed_records[observation_time] = nodes_to_observe

        for this_node_id in nodes_to_observe:
            if this_node_id in self.gt_scene_graph:
                self.logger.log(f"Observing node {this_node_id} at time {self.env.now}")
                # update last observed time in ground truth scene graph
                last_observed = self.gt_scene_graph.nodes[this_node_id].get('last_observed', 0.0) #0.0 default as no objects are alive before
                if last_observed == None:
                    last_observed = 0.0
                self.gt_scene_graph.nodes[this_node_id]['last_observed'] = observation_time
                self.observed_scene_graph.nodes[this_node_id]['last_observed'] = observation_time
                for object in self.gt_scene_graph.nodes[this_node_id]["children"]:
                    object["last_observed"] = observation_time
                
                # IDs in both graphs
                gt_ids = {obj["id"] for obj in self.gt_scene_graph.nodes[this_node_id]["children"]}
                observed_ids = {obj["id"] for obj in self.observed_scene_graph.nodes[this_node_id]["children"]}

                # Objects to remove (gone from GT)
                deleted_objects = [obj for obj in self.observed_scene_graph.nodes[this_node_id]["children"] if obj["id"] not in gt_ids]
                # Objects to add (new in GT)
                new_objects = [obj for obj in self.gt_scene_graph.nodes[this_node_id]["children"] if obj["id"] not in observed_ids]
                # Objects to update (already observed, but with updated data)
                outdated_objects = [obj for obj in self.gt_scene_graph.nodes[this_node_id]["children"] if obj["id"] in observed_ids]

                # remove deleted objects from observed scene graph
                for obj in deleted_objects:
                    for observed_obj in self.observed_scene_graph.nodes[this_node_id]["children"]:
                        if observed_obj["id"] == obj["id"]:
                            self.observed_scene_graph.nodes[this_node_id]["children"].remove(observed_obj)
                            self.logger.log(f"Removed object {obj['id']} from observed scene graph at node {this_node_id}.")
                            obs_row = {"id": observed_obj["id"], "type": observed_obj["type"], "spawn_time": observed_obj["spawn_time"], "deletion_time": self.env.now, "parent_node_id": observed_obj["parent_node_id"], "footprint": observed_obj["footprint"], "last_not_seen_before_arrival": observed_obj["last_not_seen"], "last_observed_alive": last_observed}
                            if self.flush_to_disk:
                                self._stream_writers['obs'].writerow(obs_row)
                            else:
                                self.observed_records.append(obs_row)
                            self.observed_arrivals.pop(observed_obj["id"], None)  # Remove from arrivals
                            break
                # add new objects to observed scene graph
                for obj in new_objects:
                    observed_obj = copy.deepcopy(obj)
                    observed_obj["spawn_time"] = observation_time
                    observed_obj["last_not_seen"] = last_observed
                    #TODO: Dont copy lifetime, estimate is based on data
                    observed_obj["lifetime"] = obj["expected_lifetime"]
                    self.observed_scene_graph.nodes[this_node_id]["children"].append(observed_obj)
                    self.logger.log(f"Added object {observed_obj['id']} to observed scene graph at node {this_node_id} with spawn time {observed_obj['spawn_time']}.")
                    arrival_row = {"id": observed_obj["id"], "type": observed_obj["type"], "spawn_time": observed_obj["spawn_time"], "deletion_time": None ,"parent_node_id": this_node_id, "footprint": observed_obj["footprint"], "last_not_seen_before_arrival": observed_obj["last_not_seen"], "last_observed_alive": None}
                    if not self.flush_to_disk:
                        self.observed_arrivals[observed_obj["id"]] = arrival_row
                    else:
                        # In flush mode we keep arrivals dict to flush at sim end (still alive objects)
                        self.observed_arrivals[observed_obj["id"]] = arrival_row
                # update existing objects in observed scene graph
                for obj in outdated_objects:
                    for observed_obj in self.observed_scene_graph.nodes[this_node_id]["children"]:
                        if observed_obj["id"] == obj["id"]:
                            # Update last observed in observed scene graph
                            observed_obj["last_observed"] = observation_time
                            self.logger.log(f"Updated object {observed_obj['id']} in observed scene graph at node {this_node_id} with last observed time {observed_obj['last_observed']}.")
                # update node penalty (which is stored in penalty model) if scene graph changed
                if (len(deleted_objects) + len(new_objects)) > 0:
                    self.penalty_model_obs.update_node_penalty((this_node_id, self.observed_scene_graph.nodes[this_node_id]))
            else:
                raise ValueError(f"Node {this_node_id} not found in ground truth scene graph.")
        return


