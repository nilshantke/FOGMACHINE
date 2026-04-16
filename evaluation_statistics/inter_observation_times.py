import pandas as pd
import ast
import argparse
import numpy as np
from pathlib import Path

def get_average_inter_observation_time(node_id, node_observations_path: Path, min_time = 0.0):
    inter_observation_times = get_inter_observation_times(node_id, node_observations_path, min_time)
    return np.mean(inter_observation_times)

def get_median_inter_observation_time(node_id, node_observations_path: Path, min_time = 0.0):
    inter_observation_times = get_inter_observation_times(node_id, node_observations_path, min_time)
    return np.median(inter_observation_times)

def get_inter_observation_times(node_id, node_observations_path: Path, min_time = 0.0):
    observations_df = pd.read_csv(node_observations_path)

    # make sure "observed_nodes" becomes a real Python list instead of a string
    observations_df["observed_nodes"] = observations_df["observed_nodes"].apply(ast.literal_eval)

    # filter timestamps where node_id is in the list
    node_timestamps = observations_df.loc[
        (observations_df["observed_nodes"].apply(lambda obs: node_id in obs)) &
        (observations_df["timestamp"] >= min_time),
        "timestamp"
    ]
    observation_timestamps_list = node_timestamps.tolist()
    inter_observation_times = sorted([observation_timestamps_list[i+1] - observation_timestamps_list[i] for i in range(len(node_timestamps) - 1)])
    return inter_observation_times

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Calculate average inter observation time')
    parser.add_argument('--results', type=str, default='results/bruchsal/run_00')
    parser.add_argument('--node', type=str, default='c562c745-7677-4ede-bba2-3ecc06d0eb01')
    parser.add_argument('--mintime', type=float, default=172800.0)
    args = parser.parse_args()

    print(get_average_inter_observation_time(args.node, Path(args.results).joinpath('nodes_observed.csv'), args.mintime))
