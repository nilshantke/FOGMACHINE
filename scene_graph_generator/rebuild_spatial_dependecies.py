#script to rebuild the spatial denpendancies for a scene graph and a given configuaration
from .scene_graph import SceneGraph
from des4sg.simulation_config import SimulationConfig
from pathlib import Path


#load config
config_directory = Path('tests/test_adr_navigation_config') # Adjust the path as needed

with config_directory.joinpath('config.json').open() as config_file:
        config = SimulationConfig.from_json(config_file.read())

observation_radius = config.adr_observation_radius  # Observation radius from config

rec_scene_graph = SceneGraph("tests/test_adr_navigation_config/scene_graph_80.json") #Adjust the path as needed
rec_scene_graph.build_spatial_dependencies(observation_radius)