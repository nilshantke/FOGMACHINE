from pathlib import Path

import des4sg.state_loader
from scene_graph_generator.scene_graph import SceneGraph

# states = des4sg.state_loader.load_all_adr_states("results/example/run_00", 4200)
# for state in states:
#     print(len(states))
#     print(state)

# order_states = des4sg.state_loader.load_order_states_before("results/example/run_00/orders.csv", input_timestamp=1500.0)

# for order in order_states:
#     print(order.order_uuid, order.status.name, order.adr_uuid, order.time_issued, order.time_started, order.time_completed)

# config = des4sg.state_loader.load_config("configs/example")
# print(config)

# node_observations = des4sg.state_loader.load_node_observations_before("results/example/run_00/nodes_observed.csv", 1500)
# print(node_observations)

# gt_scene_graph = SceneGraph("configs/example/scene_graph_easy.json")
# obs_scene_graph = SceneGraph("configs/example/scene_graph_easy.json")
# print(gt_scene_graph)
# print(obs_scene_graph)

# test generator for all adrs
# for timestamp, adr_state in des4sg.state_loader.all_adr_states_generator("results/example/run_00"):
#     print(f"{timestamp:.3f}: {adr_state.adr_uuid} is {adr_state.status.name}")

# test generator for order states
# for ts, state in des4sg.state_loader.order_state_generator("results/example/run_00/orders.csv"):
#     print(f"{ts:.2f} → {state.status.name} ({state.order_uuid})")

# test generator for observed nodes
# for ts, observed_nodes in des4sg.state_loader.node_observations_generator("results/example/run_00/nodes_observed.csv"):
#     print(f"{ts:.2f} → {observed_nodes}")

# test generator for gt_objects
# for ts, object_dict in des4sg.state_loader.gt_objects_generator("results/example/run_00/gt_objects.csv"):
#     print(f"{ts:.2f} → {object_dict}")

# test generator for obs_objects
# for ts, object_dict in des4sg.state_loader.obs_objects_generator("results/example/run_00/observed_objects.csv"):
#     print(f"{ts:.2f} → {object_dict}")

# TEST FINAL FUNCTION
results_path = Path("results/example/run_00")
config_path = Path("configs/example")
state = des4sg.state_loader.get_simulation_state_at(results_path, config_path, 86400)
state.to_json(results_path)
