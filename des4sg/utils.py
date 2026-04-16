import numpy as np
def seconds_to_time(seconds):
    # Ensure the seconds are within a day
    total_seconds = int(seconds)
    hour = (total_seconds // (60*60))
    minutes = (total_seconds // 60) % 60
    seconds = total_seconds % 60
    # Format the time to hh:mm:ss
    return str(f'{hour:02d}:{minutes:02d}:{seconds:02d}')

def time_to_seconds(time_str):
    """Convert HH:MM:SS time string to seconds.
    
    Args:
        time_str (str): Time string in format HH:MM:SS
        
    Returns:
        int: Total seconds
        
    Raises:
        ValueError: If time_str is not in valid HH:MM:SS format
    """
    try:
        parts = time_str.split(':')
        if len(parts) != 3:
            raise ValueError("Time string must be in HH:MM:SS format")
        
        hours, minutes, seconds = map(int, parts)
        
        # Validate ranges
        if not (0 <= minutes <= 59):
            raise ValueError("Minutes must be between 00 and 59")
        if not (0 <= seconds <= 59):
            raise ValueError("Seconds must be between 00 and 59")
            
        return hours * 3600 + minutes * 60 + seconds
    except ValueError as e:
        if "invalid literal for int()" in str(e):
            raise ValueError("Time string must contain only numbers in HH:MM:SS format")
        raise

def seconds_to_hour(seconds):
    # Ensure the seconds are within a day
    total_seconds = int(seconds)
    hour = (total_seconds // (60*60))
    return hour

def get_unique_filename(base_path):
    """Return a unique filename by appending _01, _02, etc. if needed."""
    counter = 1
    new_path = base_path
    while new_path.exists():
        new_path = base_path.with_name(f"{base_path.stem}_{counter:02d}{base_path.suffix}")
        counter += 1
    return new_path

def get_pull_distribution_for_objects(config, normalized = True):
    """returns the normalized (mean = 1) hourly pull distribution of other pois on objects for each poi in a dict, This is based on the arrival_time distribution and the number of 
    buildings for each typ of poi in germany defined in the config"""
    pull_distribution = {}
    for poi in config.pois_for_semi_static_objects:
        pull_distribution[poi.name] = {}
        for poi_object in poi.arriving_objects:
            pull_distribution[poi.name][poi_object.type] = np.zeros(24)
            for other_poi in config.pois_for_semi_static_objects:
                if other_poi.name != poi.name:
                    for other_poi_object in other_poi.arriving_objects:
                        if other_poi_object.type == poi_object.type:
                            pull_factor = other_poi.num_of_buildings / poi.num_of_buildings #ratio of buildings in germany from each building category
                            pull_vector = np.array(other_poi_object.hourly_arrival_rate) * pull_factor #if objects arrive at other pois they have to vanish elsewhere
                            pull_distribution[poi.name][poi_object.type] += pull_vector
            if normalized:
                pull_distribution[poi.name][poi_object.type]= pull_distribution[poi.name][poi_object.type] / np.mean(pull_distribution[poi.name][poi_object.type]) #normalized
    return pull_distribution
 
def get_node_id_in_right_format(scene_graph, node_id):
    """Returns node_id in str or int format, whichever is present in the graph. Returns None if not found."""
    # Try as string first
    if str(node_id) in scene_graph.nodes:
        return str(node_id)
    # Then as int (if possible)
    try:
        int_id = int(node_id)
        if int_id in scene_graph.nodes:
            return int_id
    except (ValueError, TypeError):
        pass
    print(f"Node {node_id} not found in scene_graph_gt.nodes!")
    return None
