from pytest import approx
import numpy as np
from des4sg.sim import SimulationManager
from tqdm import tqdm
from pathlib import Path
from des4sg.simulation_config import SimulationConfig

def test_simple_distribution_server():
    """
    Integration test for the DistributionServer inside the simulation.
    It checks whether the correct lifetime and hourly arrival distribution
    are returned for a selected node and object type.
    """
    # set config directory and number of runs
    config_directory = Path('tests/test_distribution_config')
    number_of_runs = 1

    # Create simulation manager and run a simulation
    sim_manager = SimulationManager(
        str(config_directory),
        output_directory=config_directory / "temp"
    )

    print('running simulations...')
    for i in tqdm(range(number_of_runs)):
        sim = sim_manager.create_simulation(f'run_{i:02d}', console_output=False, save_scene_graphs=False)

    # Load the config
    with config_directory.joinpath('config.json').open() as config_file:
        config = SimulationConfig.from_json(config_file.read())

    # Get the distribution server from the simulation
    distribution_server = sim.distribution_server

    # Pick an example node and object type that should exist according to your config
    # For example: node_id = 1 (should match a "residential" node)
    # and "bicycle" as object_type, if present in your test config

    # Try to find a node id of the correct type from the simulation scene graph
    node_id = "385a9f78-a332-4254-ace1-e63ada816fce"
    node_type = "residential"
    object_type = "bicycle"

    # Find expected values directly from config (reference)
    expected_lifetime = 43200
    expected_arrival_rates = [
            0.004117891, 0.004117891, 0.004117891, 0.004117891, 0.004117891,
            0.003843365, 0.003843365, 0.003843365,
            0.017295141, 0.017295141,
            0.032668599, 0.032668599, 0.032668599,
            0.046120375, 0.046120375, 0.046120375,
            0.061493833, 0.061493833, 0.061493833,
            0.028825234, 0.028825234, 0.028825234,
            0.004117891, 0.004117891
          ]

    # Call distribution server and compare
    obtained_lifetime = distribution_server.get_lifetime_distribution_for_object_at_node(node_id, object_type)
    obtained_arrival_dist = distribution_server.get_arrival_distribution_for_object_at_node(node_id, object_type)

    assert obtained_lifetime == expected_lifetime, (
        f"Obtained lifetime {obtained_lifetime} does not match expected {expected_lifetime}."
    )
    assert np.allclose(
        np.array(obtained_arrival_dist),
        np.array(expected_arrival_rates),
        atol=1e-8
    ), f"Obtained arrival distribution does not match expected."

