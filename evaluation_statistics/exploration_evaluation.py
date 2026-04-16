# DISCLAIMER:
# The following functions were copied from
# https://gitlab.kit.edu/kit/ifl/abschlussarbeiten/masterarbeiten/531-weisser/multicriterial-route-planning/
# on 27.08.2025 (last update: 09.10.2025). The functions will not be maintained here.

import pandas as pd
from pathlib import Path
from collections import defaultdict

def get_object_existence_fn_tp_fp(observed, time_spawned, time_observed, time_despawned, time_despawn_detected):
    if observed:
        existence_in_system = time_despawn_detected - time_spawned
        false_negative = time_observed - time_spawned
        true_positive = time_despawned - time_observed
        false_positive = time_despawn_detected - time_despawned
    else:
        existence_in_system = false_negative = time_despawned - time_spawned
        true_positive = 0
        false_positive = 0

    return existence_in_system, false_negative, true_positive, false_positive

def get_observed_and_timestamps_for_object(df_gt_row, df_obs, max_time, min_time = 0.0):
    id = df_gt_row.id
    time_spawned = max(df_gt_row.spawn_time, min_time)
    time_despawned = max(df_gt_row.deletion_time if pd.notna(df_gt_row.deletion_time) and df_gt_row.deletion_time <= max_time else max_time, min_time)
    time_observed = time_despawn_detected = None
    observed = False

    idx = df_obs["id"].searchsorted(id)

    if idx < len(df_obs) and df_obs.iloc[idx].id == id:
        row_obs = df_obs.iloc[idx]

        time_observed = max(row_obs.spawn_time, min_time)
        time_despawn_detected = max(
            row_obs.deletion_time if pd.notna(row_obs.deletion_time) else max_time,
            min_time
        )

        observed = True

    return observed, time_spawned, time_observed, time_despawned, time_despawn_detected

def get_objects_dict(gt_objects_csv_path: Path, obs_objects_csv_path: Path, max_time: float, min_time: float = 0.0):
    df_gt = pd.read_csv(gt_objects_csv_path)
    df_obs = pd.read_csv(obs_objects_csv_path)
    df_obs_sorted = df_obs.sort_values(by=['id'])

    node_objects = defaultdict(list)

    i = 1
    length = len(df_gt)
    for row_gt in df_gt.itertuples(index=False):
        print(f"Up-to-date nodes: Preparing object {i}/{length}", end='\r')
        i += 1
        parent_node_id = row_gt.parent_node_id
        observed, time_spawned, time_observed, time_despawned, time_despawn_detected = get_observed_and_timestamps_for_object(row_gt, df_obs_sorted, max_time, min_time)
        if (observed and time_despawn_detected <= min_time) or (not observed and time_despawned <= min_time):
            # object only exists in the time before min_time, hence it should be ignored
            continue
        existence_in_system, false_negative, true_positive, false_positive = get_object_existence_fn_tp_fp(observed, time_spawned, time_observed, time_despawned, time_despawn_detected)

        object = {'id': row_gt.id,
                  'observed': observed,
                  'existence_in_system': existence_in_system,
                  'time_spawned': time_spawned,
                  'time_observed': time_observed,
                  'time_despawned': time_despawned,
                  'time_despawn_detected': time_despawn_detected,
                  'false_negative': false_negative,
                  'true_positive': true_positive,
                  'false_positive': false_positive}
        node_objects[parent_node_id].append(object)
    
    return node_objects

def get_up_to_date_nodes_share(gt_objects_csv_path: Path, obs_objects_csv_path: Path, max_time: float, number_of_nodes: int, min_time: float = 0.0):
    '''A node is considered up-to-date if all objects in it are up-to-date.'''
    total_up_to_date_time = 0
    not_up_to_date_intervals = defaultdict(list)

    node_objects = get_objects_dict(gt_objects_csv_path, obs_objects_csv_path, max_time, min_time)
    for node_id, this_node_objects in node_objects.items():
        for obj in this_node_objects:
            if obj['observed']:
                not_up_to_date_intervals[node_id].extend([
                    (obj['time_spawned'], obj['time_observed']),
                    (obj['time_despawned'], obj['time_despawn_detected'])
                ])
            else:
                not_up_to_date_intervals[node_id].append((obj['time_spawned'], obj['time_despawned']))

    for node_intervals in not_up_to_date_intervals.values():
        node_intervals.sort(key=lambda x: x[0])
        merged_intervals = []
        for current in node_intervals:
            if not merged_intervals or merged_intervals[-1][1] < current[0]:
                merged_intervals.append(current)
            else:
                prev_start, prev_end = merged_intervals[-1]
                merged_intervals[-1] = (prev_start, max(prev_end, current[1]))
        downtime = sum(end - start for start, end in merged_intervals)
        node_up_to_date_time = max_time - downtime - min_time
        total_up_to_date_time += node_up_to_date_time

    print(f"number of nodes with objects: {len(node_objects)}")
    total_up_to_date_time += (number_of_nodes - len(node_objects)) * (max_time - min_time)

    return total_up_to_date_time / (number_of_nodes * (max_time - min_time))
