import os
import argparse
import pandas as pd
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

from des4sg.simulation_config import SimulationConfig
from scene_graph_generator.scene_graph import SceneGraph
from evaluation_statistics.delay_statistics import get_average_relative_delay, get_average_relative_no_objects_delay
from evaluation_statistics.exploration_evaluation import get_up_to_date_nodes_share
from evaluation_statistics.poi_statistics import get_number_of_pois, get_spawns_per_sidewalk_node, get_spawns_per_poi, get_number_of_sidewalk_nodes

def calculate_statistics_for_one_run(results_folder: Path, config_path: Path, min_time: float):
    scene_graph = SceneGraph(config_path.joinpath("scene_graph_easy.json"))
    number_of_nodes = len(scene_graph.nodes)
    number_of_sidewalk_nodes = get_number_of_sidewalk_nodes(scene_graph)
    number_of_pois = get_number_of_pois(scene_graph)
    with config_path.joinpath('config.json').open() as config_file:
        config = SimulationConfig.from_json(config_file.read())
        simulation_time = config.max_time

    order_csv_path = results_folder.joinpath("orders.csv")
    gt_objects_path = results_folder.joinpath("gt_objects.csv")
    obs_objects_path = results_folder.joinpath("observed_objects.csv")
    statistics = {}
    statistics["place"] = config_path.name.capitalize()
    statistics["spawnPoiMean"] = get_spawns_per_poi(gt_objects_path, number_of_pois)
    statistics["spawnPoiStd"] = 0 # Relevant for multiple runs only
    statistics["spawnNodeMean"] = get_spawns_per_sidewalk_node(gt_objects_path, scene_graph)
    statistics["spawnNodeStd"] = 0 # Relevant for multiple runs only
    statistics["upToDateMean"] = get_up_to_date_nodes_share(gt_objects_path,
                                                            obs_objects_path,
                                                            max_time=simulation_time,
                                                            number_of_nodes=number_of_sidewalk_nodes,
                                                            min_time=min_time
                                                            )
    statistics["upToDateStd"] = 0 # Relevant for multiple runs only
    statistics["delayNoObstMean"] = get_average_relative_no_objects_delay(order_csv_path, min_starting_time=min_time, only_positive_delays=True)
    statistics["delayNoObstStd"] = 0 # Relevant for multiple runs only
    statistics["delayObsMean"] = get_average_relative_delay(order_csv_path, min_starting_time=min_time, only_positive_delays=True)
    statistics["delayObsStd"] = 0 # Relevant for multiple runs only
    statistics["adrs"] = config.n_adrs
    statistics["pois"] = number_of_pois
    statistics["nodes"] = number_of_nodes

    statistics_df = pd.DataFrame([statistics])
    statistics_df.to_csv(results_folder.joinpath('evaluation_statistics.csv'), index=False)

def calculate_statistics_for_all_runs(results_of_all_runs_folder: Path, config_path: Path, min_time: float, force: bool):
    scene_graph = SceneGraph(config_path.joinpath("scene_graph_easy.json"))
    number_of_nodes = len(scene_graph.nodes)
    number_of_pois = get_number_of_pois(scene_graph)
    with config_path.joinpath('config.json').open() as config_file:
        config = SimulationConfig.from_json(config_file.read())
    run_folders = [ Path(f.path) for f in os.scandir(results_of_all_runs_folder) if f.is_dir() ]

    futures = []
    with ProcessPoolExecutor() as executor:
        for run_folder in run_folders:
            evaluation_statistics_file = Path(run_folder).joinpath('evaluation_statistics.csv')
            
            # create csv file if it does not exist
            if force or not os.path.exists(evaluation_statistics_file):
                futures.append(executor.submit(calculate_statistics_for_one_run, run_folder, config_path, min_time))
        
        for f in as_completed(futures):
            f.result()

    run_statistics_dfs = []
    for run_folder in run_folders:
        # load data
        evaluation_statistics_file = Path(run_folder).joinpath('evaluation_statistics.csv')
        run_statistics_dfs.append(pd.read_csv(evaluation_statistics_file))
    
    combined_df = pd.concat(run_statistics_dfs, ignore_index=True)
    mean_std_columns = ["spawnPoiMean", "spawnNodeMean", "upToDateMean", "delayNoObstMean", "delayObsMean"]
    means = combined_df[mean_std_columns].mean()
    stds = combined_df[mean_std_columns].std()

    overall_statistics = {}
    overall_statistics["place"] = config_path.name.capitalize()
    overall_statistics["spawnPoiMean"] = means["spawnPoiMean"]
    overall_statistics["spawnPoiStd"] = stds["spawnPoiMean"]
    overall_statistics["spawnNodeMean"] = means["spawnNodeMean"]
    overall_statistics["spawnNodeStd"] = stds["spawnNodeMean"]
    overall_statistics["upToDateMean"] = means["upToDateMean"]
    overall_statistics["upToDateStd"] = stds["upToDateMean"]
    overall_statistics["delayNoObstMean"] = means["delayNoObstMean"]
    overall_statistics["delayNoObstStd"] = stds["delayNoObstMean"]
    overall_statistics["delayObsMean"] = means["delayObsMean"]
    overall_statistics["delayObsStd"] = stds["delayObsMean"]
    overall_statistics["adrs"] = config.n_adrs
    overall_statistics["pois"] = number_of_pois
    overall_statistics["nodes"] = number_of_nodes

    statistics_df = pd.DataFrame([overall_statistics])
    statistics_df.to_csv(results_of_all_runs_folder.joinpath('evaluation_statistics.csv'), index=False)

parser = argparse.ArgumentParser(description='Run route planner evaluation')
parser.add_argument('--results', type=str, default='results/bruchsal')
parser.add_argument('--config', type=str, default='configs/bruchsal')
parser.add_argument('--mintime', type=float, default=172800.0)
parser.add_argument("--force", action="store_true", help="Enable force mode")
parser.set_defaults(force=False)
args = parser.parse_args()

results_folder = Path(args.results)
config_path = Path(args.config)
min_time = args.mintime

calculate_statistics_for_all_runs(results_folder, config_path, min_time, args.force)
