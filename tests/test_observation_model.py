import pytest
import tempfile
from pathlib import Path
import re
from des4sg.sim import SimulationManager
from scene_graph_generator.scene_graph import SceneGraph

def test_observation_model():
    with tempfile.TemporaryDirectory() as temp_dir:
        sim_manager = SimulationManager('tests/test_observation_model_config', temp_dir)
        sim = sim_manager.create_simulation('run_00', console_output=False)
        sim.run()

        pattern = r'(\d+:\d{2}:\d{2}),Observing node 21657142 at time ([\d\.]+)'

        patterns_to_find_counter = 2
        with open(temp_dir + '/test_observation_model_config/run_00/log.csv', "r") as f:
            for line in f:
                match = re.search(pattern, line)
                if match:
                    time_hhmmss, time_seconds = match.groups()

                    if patterns_to_find_counter > 1:
                        first_observed_gt = float(time_seconds)
                        patterns_to_find_counter -= 1
                    elif patterns_to_find_counter > 0:
                        last_observed_gt = float(time_seconds)
                        file_timestamp = time_hhmmss
                        break

        # load observed scene graph of last_observed_gt and check if the three bicycles were observed correctly at
        # node ...808 and no bicycles were observed at ...846
        scene_graph_gt = SceneGraph(get_newest_file(Path(temp_dir + '/test_observation_model_config/run_00/'), 'scene_graph_gt_' + file_timestamp))
        scene_graph_obs = SceneGraph(get_newest_file(Path(temp_dir + '/test_observation_model_config/run_00/'), 'scene_graph_obs_' + file_timestamp))

        nodes_gt = scene_graph_gt.nodes(data=True)
        nodes_obs = scene_graph_obs.nodes(data=True)

        node_in_range_gt = nodes_gt[1680528808]
        node_in_range_obs = nodes_obs[1680528808]
        node_out_of_range_obs = nodes_obs[1772489846]

        # node in range
        assert node_in_range_obs['last_observed'] == last_observed_gt
        assert len(node_in_range_obs['children']) == len(node_in_range_gt['children'])

        for i in range(len(node_in_range_obs['children'])):
            child_gt = node_in_range_gt['children'][i]
            child_obs = node_in_range_obs['children'][i]
            if child_gt['spawn_time'] > first_observed_gt:
                assert child_obs['spawn_time'] == last_observed_gt
            else:
                assert child_obs['spawn_time'] == first_observed_gt
            
            assert child_obs['last_observed'] == last_observed_gt

        # node out of range
        assert len(node_out_of_range_obs['children']) == 0
        assert node_out_of_range_obs['last_observed'] == None

def get_newest_file(directory: Path, base_name: str, extension: str = ".json") -> Path:
    # List all matching files
    files = list(directory.glob(f"{base_name}*{extension}"))
    if not files:
        raise FileNotFoundError(f"No files matching {base_name}*{extension} in {directory}")

    # Regex to extract suffix number, treating 'base_name.extension' as 0
    def extract_number(file_path):
        match = re.search(rf"{base_name}_(\d+){re.escape(extension)}$", file_path.name)
        if match:
            return int(match.group(1))
        elif file_path.name == f"{base_name}{extension}":
            return 0
        else:
            return -1  # fallback if pattern doesn't match

    # Pick the file with the highest number
    newest_file = max(files, key=extract_number)
    return newest_file
