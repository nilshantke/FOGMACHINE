from pathlib import Path
import pandas as pd

def get_average_relative_no_objects_delay(orders_csv_path: Path, min_starting_time: float = 172800, only_positive_delays = True):
    """Difference between estimated and real travel time."""
    df = pd.read_csv(orders_csv_path)
    total_relative_delay = 0
    total_relative_delay_only_positive = 0
    total_orders = 0

    for _, row in df.iterrows():
        if pd.notna(row['no_objects_completion']) and pd.notna(row['time_completed']):
            time_started = float(row['time_started'])
            if time_started < min_starting_time:
                continue
            time_completed = float(row['time_completed'])
            no_objects_completion = float(row['no_objects_completion'])
            order_execution_time = time_completed - time_started
            delay = time_completed - no_objects_completion
            delay_only_positive = max(time_completed - no_objects_completion, 0)
            relative_delay = delay / order_execution_time
            relative_delay_only_positive = delay_only_positive / order_execution_time
            total_relative_delay += relative_delay
            total_relative_delay_only_positive += relative_delay_only_positive
            total_orders += 1

    if only_positive_delays:
        return total_relative_delay_only_positive / total_orders
    else:
        return total_relative_delay / total_orders

def get_average_relative_delay(orders_csv_path: Path, min_starting_time: float = 172800.0, only_positive_delays = True):
    """Difference between estimated and real travel time."""
    df = pd.read_csv(orders_csv_path)
    total_relative_delay = 0
    total_relative_delay_only_positive = 0
    total_orders = 0

    for _, row in df.iterrows():
        if pd.notna(row['expected_completion']) and pd.notna(row['time_completed']):
            time_started = float(row['time_started'])
            if time_started < min_starting_time:
                continue
            time_completed = float(row['time_completed'])
            expected_completion = float(row['expected_completion'])
            order_execution_time = time_completed - time_started
            delay = time_completed - expected_completion
            delay_only_positive = max(time_completed - expected_completion, 0)
            relative_delay = delay / order_execution_time
            relative_delay_only_positive = delay_only_positive / order_execution_time
            total_relative_delay += relative_delay
            total_relative_delay_only_positive += relative_delay_only_positive
            total_orders += 1

    if only_positive_delays:
        return total_relative_delay_only_positive / total_orders
    else:
        return total_relative_delay / total_orders
