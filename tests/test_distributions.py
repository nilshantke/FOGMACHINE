from pytest import approx
import numpy as np
from des4sg.sim import SimulationManager
from tqdm import tqdm
import tools.verify_distributions as vd
from pathlib import Path
from des4sg.simulation_config import SimulationConfig

def test_distributions():
    # set relative config and number of runs
    config_directory = Path('tests/test_distribution_config')
    number_of_runs = 1
    
    sim_manager = SimulationManager('tests/test_distribution_config', output_directory=Path('tests/test_distribution_config/temp'))
    
    print('running simulations...')
    for i in tqdm(range(number_of_runs)):
        sim = sim_manager.create_simulation(f'run_{i:02d}', console_output=False, save_scene_graphs=False, enable_logging=True)
        sim.run()
    print("calculating results...")
    # load config
    with config_directory.joinpath('config.json').open() as config_file:
        config = SimulationConfig.from_json(config_file.read())
    results = vd.execute_verification(number_of_runs, config, rel_path_to_resuluts_folder="tests/test_distribution_config/temp/test_distribution_config", visualize=False)
    print("checking results...")
    for result in results:
        for entry in range(len(result["gt_arrivals"])):
            rel_ok = result["gt_arrivals"][entry] == approx(result["estimated_arrivals"][entry], rel=0.1)
            abs_ok = result["gt_arrivals"][entry] == approx(result["estimated_arrivals"][entry], abs=0.3)
            assert rel_ok or abs_ok, (
                f"failed due to {result['gt_arrivals'][entry]}:{result['estimated_arrivals'][entry]} "
                f"with error {result['gt_arrivals'][entry] - result['estimated_arrivals'][entry]}"
            )
        if "gt_mean_lifetime" in result:
            assert result["estimated_mean_lifetime"] == approx(result["gt_mean_lifetime"], rel=0.3)
