from des4sg.sim import SimulationManager
from tqdm import tqdm
import tools.verify_distributions as vd
from pathlib import Path
from des4sg.simulation_config import SimulationConfig
import json

#test scene graph
#         (0,20)            (20,20)           (40,20)
#        depot -------------- 20001 ----------- 20004
#                                |                 |
#                                |                 |
#        (0,0)               (20,0)           (40,0)
#    university ------------- 20002 ----------- 20005
#                                |                 |
#                                |                 |
#        (0,-20)            (20,-20)          (40,-20)
#  residential ------------- 20003 ----------- 20006


def test_adr_navigation():
    # set relative config and number of runs
    number_of_runs = 1
    
    sim_manager = SimulationManager('tests/test_adr_navigation_config', output_directory=Path('tests/test_adr_navigation_config/temp'))
    
    print('running simulations...')
    for i in tqdm(range(number_of_runs)):
        sim = sim_manager.create_simulation(f'run_{i:02d}', console_output=False, save_system_state=True)
        sim.run()

    print("verifying navigation...")
    #check path when no bycicles are present
    import json

#load config
with open("tests/test_adr_navigation_config/config.json", "r") as f:
    config = SimulationConfig.from_json(f.read())
adr_velocity = config.adr_velocity

#path when receiving order
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_06:32:26_02.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == ["building_('way', 10001)",20001,20002,20003,"building_('way', 10003)"]
assert sim_state["adr_states"][0]["current_node"] == "building_('way', 10001)"
#path after leaving depot
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_06:32:26_08.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == [20001,20002,20003,"building_('way', 10003)"]
assert sim_state["adr_states"][0]["current_node"] == 20001
#path after observing second walk_way node - no replaning
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_06:32:38_05.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == [20002,20003,"building_('way', 10003)"]
assert sim_state["adr_states"][0]["current_node"] == 20002
assert sim_state["adr_states"][0]["node_exit_time"] == 23558.06975182532
assert sim_state["adr_states"][0]["edge_travel_time"] == 20 / adr_velocity
assert sim_state["adr_states"][0]["current_edge"] == {
        "geometry": {
          "type": "LineString",
          "coordinates": [
            [
              20.0,
              0.0
            ],
            [
              20.0,
              -20.0
            ]
          ]
        },
        "cost": 20.0
      }
#path after arriving at destination
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_06:32:50_10.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == None
#path back to depot
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_06:33:20_04.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == ["building_('way', 10003)",20003,20002,20001,"building_('way', 10001)"]

#path with undetected bycicles
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_12:45:17_02.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == ["building_('way', 10001)",20001,20002,20003,"building_('way', 10003)"]
#path after detecting bycicles
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_12:45:29_04.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == [20002,20001,20004,20005,20006,20003,"building_('way', 10003)"]
assert sim_state["adr_states"][0]["current_node"] == 20002
#path with already observed bycicles and before lifetime is expected to be over after 20000 seconds = 5h 33min 20s
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_17:16:51_02.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == ["building_('way', 10001)",20001,20004,20005,20006,20003,"building_('way', 10003)"]
#path after ecpexting bicycles to be vanished at 12:45:29 + 5h 33min 20 sec = 18:18:49
with open("tests/test_adr_navigation_config/temp/test_adr_navigation_config/run_00/simulation_state_19:19:15_02.json", "r") as f:
    sim_state = json.load(f)
assert sim_state["adr_states"][0]["path"] == ["building_('way', 10001)",20001,20002,20003,"building_('way', 10003)"]