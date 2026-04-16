from pathlib import Path
import argparse

import des4sg.visualize_adr_heatmap

parser = argparse.ArgumentParser(description='Run route planner evaluation')
parser.add_argument('--results', type=str, default='results/example/run_00')
parser.add_argument('--html', type=bool, default=False)
args = parser.parse_args()

des4sg.visualize_adr_heatmap.create_observation_heatmap(nodes_observed_csv_path=Path(args.results).joinpath("nodes_observed.csv"),
                                                        save_as_html=args.html)
