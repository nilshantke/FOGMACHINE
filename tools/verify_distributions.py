

import os
import re
from collections import defaultdict
import numpy as np
import pandas as pd
from scipy.stats import expon
import matplotlib.pyplot as plt
from datetime import datetime
from pathlib import Path

# add project root to sys.path
import sys
sys.path.append(str(Path(__file__).resolve().parents[1]))
from des4sg.simulation_config import SimulationConfig
from des4sg.utils import seconds_to_hour



base_folder = "results/example" #execute in des4sg folder


import os
import re
from datetime import datetime
from collections import defaultdict

def extract_number_of_nodes(base_folder):
    pattern = r'node_type (\w+) has (\d+) nodes'
    node_counts = {}
    run_folder = os.path.relpath(os.path.join(base_folder, f"run_00"))
    log_file = os.path.join(run_folder, "log.csv")
    if os.path.exists(log_file):
        with open(log_file, "r") as f:
            for line in f:
                match = re.search(pattern, line)
                if match:
                    node_type, count = match.groups()
                    node_counts[node_type] = int(count)
    return node_counts

def extract_orders_multiple_runs(base_folder, number_of_runs, order_category, number_of_nodes):
    pattern = r'(\d+:\d{2}:\d{2}),New Order .*? from category (\w+) with destination node (.+?)'

    arrivals_per_hour = defaultdict(list)
    active_nodes= set()  # To track active nodes
    node_normalized_orders_per_hour = defaultdict(list)

    for run_idx in range(number_of_runs):
        run_folder = os.path.relpath(os.path.join(base_folder, f"run_{run_idx:02d}"))
        log_file = os.path.join(run_folder, "log.csv")

        if os.path.exists(log_file):
            with open(log_file, "r") as f:
                for line in f:
                    match = re.search(pattern, line)
                    if match:
                        time_str, category, node_id = match.groups()
                        if category != order_category:
                            continue
                        h, m, s = map(int, time_str.split(":"))
                        hour = h % 24
                        arrivals_per_hour[hour].append(1)
                        active_nodes.add(node_id)
        else:
            print(f"⚠️  Warning: {log_file} not found.")

    for hour in range(24):
        node_normalized_orders_per_hour[hour] = (len(arrivals_per_hour[hour]) / number_of_nodes if number_of_nodes > 0 else 0)
    print(f"number of active nodes for category {order_category}: {len(active_nodes)}")

    return node_normalized_orders_per_hour
    

def extract_arrivals_multiple_runs(base_folder, number_of_runs, object_type, poi_types, number_of_nodes):
    pattern = r'(\d+:\d{2}:\d{2}).*?Created (\w+) with id .*? at node (.*?) with type (\w+) and lifetime of ([\d\.]+) seconds'

    arrivals_per_hour = defaultdict(list)
    deletions_per_hour = defaultdict(list)
    node_normalized_arrivals_per_hour = defaultdict(list)
    node_normalized_delitions_per_hour = defaultdict(list)
    lifetimes = []


    for run_idx in range(number_of_runs):
        run_folder = os.path.relpath(os.path.join(base_folder, f"run_{run_idx:02d}"))
        log_file = os.path.join(run_folder, "log.csv")
        
        if os.path.exists(log_file):
            with open(log_file, "r") as f:
                for line in f:
                    match = re.search(pattern, line)
                    if match:
                        time_str, obj_type, node_id, node_type, lifetime = match.groups()

                        if obj_type != object_type or node_type not in poi_types:
                            continue  # Skip if object or poi type doesn't match
                        lifetimes.append(float(lifetime))
                        h, m, s = map(int, time_str.split(":"))
                        hour = h % 24
                        time_in_sec = h * 3600 + m * 60 + s
                        arrivals_per_hour[hour].append(time_in_sec)
                        deletion_time_s = time_in_sec + float(lifetime)
                        hour_of_deletion = int((deletion_time_s // 3600) % 24)
                        deletions_per_hour[hour_of_deletion].append(deletion_time_s) 
 
        else:
            print(f"⚠️  Warning: {log_file} not found.")
    for hour in range(24):
        node_normalized_arrivals_per_hour[hour] = len(arrivals_per_hour[hour]) / number_of_nodes if number_of_nodes > 0 else 0
        node_normalized_delitions_per_hour[hour] = len(deletions_per_hour[hour]) / number_of_nodes if number_of_nodes > 0 else 0

    return node_normalized_arrivals_per_hour, node_normalized_delitions_per_hour, np.mean(lifetimes)



def compute_normalized_lambda(normalized_arrivals_per_hour, number_of_runs, number_of_days):
    rows = []
    for hour in sorted(normalized_arrivals_per_hour.keys()):
        normalized_lambda =  normalized_arrivals_per_hour[hour] / number_of_runs / number_of_days # Divide through number of runs for normalization
        rows.append({
            "hour": hour,
            "lambda_normalized": normalized_lambda
        })
    return pd.DataFrame(rows)



def plot_normalized_lambda(df, title, gd_hourly_arrival_rate, visulize = False, safe_dir = None):
    plt.figure(figsize=(10, 6))
    plt.bar(df["hour"], df["lambda_normalized"], color="darkorange", edgecolor="black", label="Berechnete Ankunftsrate")
    plt.plot(range(24), gd_hourly_arrival_rate, color="blue", marker='o', linestyle='-', label="Originale Ankunftsrate")

    plt.xlabel("Stunde des Tages")
    plt.ylabel("Normalisierte Ankunftsrate λ (Ankünfte/h/Knoten)")
    plt.title(title)
    plt.xticks(range(24))
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend()
    plt.tight_layout()
    if visulize:
        plt.show()
    if safe_dir:
        safe_dir.mkdir(parents=True, exist_ok=True)
        slug = _slugify(title)
        plt.savefig(safe_dir / f"{slug}.svg", bbox_inches="tight")
    plt.close()

def _slugify(s: str) -> str:
    return "".join(c.lower() if c.isalnum() else "-" for c in s).strip("-").replace("--", "-")

def execute_verification(number_of_runs, config, rel_path_to_resuluts_folder="results/example", visualize=True, safe_dir = None):
    number_of_nodes_per_type = extract_number_of_nodes(rel_path_to_resuluts_folder)
    results = [] #List with GT Distribution and estinmated distribution for each object type and poi type
    for poi in config.pois_for_semi_static_objects:
        number_of_nodes = number_of_nodes_for_category(number_of_nodes_per_type, poi.types)
        for object in poi.arriving_objects: 
            node_normalized_arrivals_per_hour, node_normalized_deletions_per_hour, mean_lifetime = extract_arrivals_multiple_runs(rel_path_to_resuluts_folder, number_of_runs, object.type, poi.types, number_of_nodes)
            lambda_df_arrivals = compute_normalized_lambda(node_normalized_arrivals_per_hour, number_of_runs, config.max_time / (3600 * 24))
            lambda_df_deletions = compute_normalized_lambda(node_normalized_deletions_per_hour, number_of_runs, config.max_time / (3600 * 24))
            plot_normalized_lambda(lambda_df_deletions, f"Normalisierte Deletionrate pro Stunde für {object.type} bei {poi.types}", object.hourly_arrival_rate, visualize, safe_dir)
            plot_normalized_lambda(lambda_df_arrivals, f"Normalisierte Ankunftsrate pro Stunde für {object.type} bei {poi.types}", object.hourly_arrival_rate, visualize, safe_dir)
            print(f"mean deletion rate for {object.type} at {poi.types}: {np.mean(lambda_df_deletions)}")
            results.append({"gt_arrivals":object.hourly_arrival_rate, "estimated_arrivals": lambda_df_arrivals["lambda_normalized"].tolist(), "gt_mean_lifetime":object.lifetime, "estimated_mean_lifetime":mean_lifetime, "estimated_deletions":lambda_df_deletions["lambda_normalized"].tolist()})
    for order_category in config.order_categories:
        number_of_nodes = number_of_nodes_for_category(number_of_nodes_per_type, order_category.building_types)
        node_normalized_orders_per_hour = extract_orders_multiple_runs(rel_path_to_resuluts_folder, number_of_runs, order_category.name, number_of_nodes)
        lambda_df = compute_normalized_lambda(node_normalized_orders_per_hour, number_of_runs, config.max_time / (3600 * 24)) 
        plot_normalized_lambda(lambda_df, f"Normalisierte Ankunftsrate pro Stunde für Bestellungen der Kategorie {order_category}", order_category.hourly_rates, visualize, safe_dir)
        results.append({"gt_arrivals":order_category.hourly_rates, "estimated_arrivals":lambda_df["lambda_normalized"].tolist()})
    return results

def number_of_nodes_for_category(number_of_nodes_per_type, poi_types):
    """sums up all node of a config category"""
    return sum(number_of_nodes_per_type.get(poi_type, 0) for poi_type in poi_types)


if __name__ == "__main__":
    location = "bruchsal"
    number_of_runs = 1
    results_folder = Path("results")/location
    # load config
    config_directory = Path("configs")/location
    with config_directory.joinpath('config.json').open() as config_file:
        config = SimulationConfig.from_json(config_file.read())

    safe_dir = Path("tools/plots")/location
    execute_verification(number_of_runs=number_of_runs, rel_path_to_resuluts_folder=results_folder, config=config, visualize=True, safe_dir = safe_dir)