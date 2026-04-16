import argparse
import os
import numpy as np
import pandas as pd
from pathlib import Path

from evaluation_statistics.inter_observation_times import get_average_inter_observation_time

parser = argparse.ArgumentParser(description='Calculate mean/std of average inter observation time')
parser.add_argument('--results', type=str, default='results/bruchsal')
parser.add_argument('--store-at', type=str, default='~')
parser.add_argument('--node', type=str, default='c562c745-7677-4ede-bba2-3ecc06d0eb01')
parser.add_argument('--mintime', type=float, default=172800.0)
args = parser.parse_args()

results_of_all_runs_folder = Path(args.results)
store_at_folder = Path(args.store_at)
run_folders = [ Path(f.path) for f in os.scandir(args.results) if f.is_dir() ]
average_inter_observation_times = []

for run_folder in run_folders:
    average_inter_observation_times.append(get_average_inter_observation_time(args.node,
                                                                              run_folder.joinpath('nodes_observed.csv'),
                                                                              args.mintime))
    print(average_inter_observation_times[-1])

mean = np.mean(average_inter_observation_times)
std = np.std(average_inter_observation_times)

inter_observation_statistics = {}
inter_observation_statistics["place"] = results_of_all_runs_folder.name.capitalize()
inter_observation_statistics["interObservationTimeMean"] = mean
inter_observation_statistics["interObservationTimeStd"] = std

statistics_df = pd.DataFrame([inter_observation_statistics])
statistics_df.to_csv(store_at_folder.joinpath(f'observations_{args.node}.csv'), index=False)

print(f"Inter observation time (in s) mean: {mean}, std: {std} for node {args.node} in {args.results}")
