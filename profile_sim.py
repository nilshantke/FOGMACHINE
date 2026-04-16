from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Tuple
from pyinstrument import Profiler
from tqdm import tqdm
import subprocess
import datetime
import json
import os
import platform
import psutil
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from anytree import Node
import numpy as np

from des4sg.linear_density_penalty_model import LinearDensityPenaltyModel
from des4sg.sim import SimulationManager

class ProfileNode(Node):
    def __init__(self, signature, file_signature, total_time_ms, self_time_ms, is_application_code=False, parent=None):
        # Store all fields as attributes
        super().__init__(signature, parent=parent)
        self.signature = signature
        self.file_signature = file_signature
        self.total_time_ms = total_time_ms
        self.self_time_ms = self_time_ms
        self.is_application_code = is_application_code

    def __repr__(self):
        return (f"{self.signature} | total={self.total_time_ms:.3f}ms "
                f"self={self.self_time_ms:.3f}ms")
        

@dataclass
class ProfileResults:
    # metadata
    branch: str 
    commit_hash: str
    commit_timestamp: str
    profiling_timestamp: str
    number_of_runs: int
    system_info: dict

    # configuration
    config: dict
    
    # profile results
    total_time_ms: float
    total_time_max: float
    total_time_min: float
    total_time_std: float

    function_calls: int
    function_calls_max: int
    function_calls_min: int
    function_calls_std: float

    critical_path: List[str]

def get_git_commit_hash():
    """Get the current git commit hash."""
    try:
        result = subprocess.run(['git', 'rev-parse', 'HEAD'], 
                              capture_output=True, text=True, check=True)
        return result.stdout.strip()[:8]  # Short hash (8 characters)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "no-git"

def get_git_commit_timestamp():
    """Get the timestamp of the current git commit."""
    try:
        result = subprocess.run(['git', 'show', '-s', '--format=%ci', 'HEAD'], 
                              capture_output=True, text=True, check=True)
        # Parse the git timestamp (format: YYYY-MM-DD HH:MM:SS +ZZZZ)
        git_timestamp = result.stdout.strip()
        # Convert to datetime and format consistently
        dt = datetime.datetime.fromisoformat(git_timestamp.replace(' +', '+').replace(' -', '-'))
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
        # Fallback to current time if git command fails
        return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def get_git_branch():
    """Get the current git branch name."""
    try:
        result = subprocess.run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], 
                              capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown-branch"

def sanitize_branch_name(branch_name):
    """Sanitize branch name for safe use in file paths."""
    import re
    # Replace problematic characters with underscores
    sanitized = re.sub(r'[/\\:*?"<>| ]', '_', branch_name)
    # Remove consecutive underscores
    sanitized = re.sub(r'_+', '_', sanitized)
    # Remove leading/trailing underscores
    sanitized = sanitized.strip('_')
    return sanitized if sanitized else "unknown"

def get_system_info():
    """Get system information for the profiling report."""
    try:
        # Basic system info
        system_info = {
            'hostname': platform.node(),
            'os': f"{platform.system()} {platform.release()}",
            'architecture': platform.machine(),
            'processor': platform.processor(),
            'python_version': platform.python_version(),
        }
        
        # CPU info
        try:
            system_info['cpu_count'] = psutil.cpu_count(logical=True)
            system_info['cpu_count_physical'] = psutil.cpu_count(logical=False)
            system_info['cpu_freq'] = f"{psutil.cpu_freq().max:.0f} MHz" if psutil.cpu_freq() else "Unknown"
        except:
            system_info['cpu_count'] = "Unknown"
            system_info['cpu_count_physical'] = "Unknown"
            system_info['cpu_freq'] = "Unknown"
        
        # Memory info
        try:
            memory = psutil.virtual_memory()
            system_info['total_memory'] = f"{memory.total / (1024**3):.1f} GB"
            system_info['available_memory'] = f"{memory.available / (1024**3):.1f} GB"
        except:
            system_info['total_memory'] = "Unknown"
            system_info['available_memory'] = "Unknown"
        
        return system_info
    except Exception as e:
        return {'error': f"Failed to get system info: {e}"}

def build_profile_tree(frame, parent=None):
    total_time_ms = frame.time * 1000
    self_time_ms = frame.total_self_time * 1000
    
    # retrieve components for signature module/class.function
    module = frame.file_path_short.replace('/', '.').replace('.py', '').replace('__init__', '').replace('\\', '.')
    class_name = frame.class_name if frame.class_name else None
    function_name = frame.function
    is_application_code = True if 'des4sg' in module else False

    signature = f"{module}.{class_name}.{function_name}" if class_name else f"{module}.{function_name}"
    file_signature = f"{frame.file_path}:{frame.line_no}"

    node = ProfileNode(
        signature=signature,
        file_signature=file_signature,
        total_time_ms=total_time_ms,
        self_time_ms=self_time_ms,
        is_application_code=is_application_code,
        parent=parent
    )

    for child_frame in frame.children:
        build_profile_tree(child_frame, parent=node)

    return node

def retrieve_contributors(profiler, num_contributors=5) -> pd.DataFrame:
    
    # build tree from profiler session
    session = profiler.last_session
    root = session.root_frame()
    
    frame_tree = build_profile_tree(root)
    
    # delete leaves until done
    leaves = frame_tree.leaves
    # Estimate the number of iterations: at most len(leaves) - num_contributors
    max_iters = max(0, len(leaves) - num_contributors)
    all_contributors = min(num_contributors, len(leaves))
    with tqdm(total=max_iters, desc="Pruning leaves", leave=False) as pbar:
        while all_contributors > num_contributors:
            # remove non-application code leaves
            for leaf in leaves:
                if not leaf.is_application_code:
                    leaf.parent = None

            # remove the lowest contributor
            min_contributing_leaf = min(leaves, key=lambda x: x.total_time_ms)
            min_contributing_leaf.parent = None  # Remove from tree

            # update leaves
            leaves = frame_tree.leaves
            
            # update contributors count (unique leaves with regards to signature)
            all_contributors = len(set(leaf.signature for leaf in leaves))

            pbar.update(1)
        
    # collect contributors
    contributors = []
    for leaf in leaves:
        # calculate contribution percent
        contribution_percent = leaf.total_time_ms / frame_tree.total_time_ms * 100
        
        contributors.append({
            'signature': leaf.signature,
            'contribution_percent': contribution_percent,
            'total_time_ms': leaf.total_time_ms,
            'self_time_ms': leaf.self_time_ms,
            'file_signature': leaf.file_signature
        })
    
    
    # create DataFrame from contributors
    df = pd.DataFrame(contributors).sort_values(by='contribution_percent', ascending=False).reset_index(drop=True)
    
    # group by signature and sum contributions
    df = df.groupby('signature').agg({
        'contribution_percent': 'sum',
        'total_time_ms': 'sum',
        'self_time_ms': 'sum',
        'file_signature': 'first'  # Keep the first file signature for each signature
    })
    df = df.reset_index()
    return df

def aggregate_multiple_runs(run_results: list) -> pd.DataFrame:
    """Aggregate results from multiple profiling runs."""
    if not run_results:
        return pd.DataFrame()
    
    # Combine all dataframes
    all_data = []
    for i, df in enumerate(run_results):
        df_copy = df.copy()
        df_copy['run_id'] = i
        all_data.append(df_copy)
    
    combined_df = pd.concat(all_data, ignore_index=True)
    
    # Group by signature and calculate statistics
    aggregated = combined_df.groupby('signature').agg({
        'contribution_percent': ['mean', 'std', 'min', 'max'],
        'total_time_ms': ['mean', 'std', 'min', 'max'],
        'self_time_ms': ['mean', 'std', 'min', 'max'],
        'file_signature': 'first'
    }).reset_index()
    
    # Flatten column names
    aggregated.columns = ['signature'] + [f'{col[0]}_{col[1]}' if col[1] else col[0] 
                                         for col in aggregated.columns[1:]]
    
    # Rename mean columns to original names for compatibility
    aggregated = aggregated.rename(columns={
        'contribution_percent_mean': 'contribution_percent',
        'total_time_ms_mean': 'total_time_ms',
        'self_time_ms_mean': 'self_time_ms',
        'file_signature_first': 'file_signature'
    })
    
    # Sort by average contribution percentage
    aggregated = aggregated.sort_values('contribution_percent', ascending=False).reset_index(drop=True)
    
    return aggregated

def get_past_profile_data(path: Path) -> pd.DataFrame:
    """Load basic profiling data from csv output."""
    if not path.exists():
        return pd.DataFrame()

    # iterate over all json files that match the pattern
    all_files = list(path.glob('*_summary.json'))

    # load and concatenate all data into a single DataFrame
    df = pd.concat([pd.read_json(f) for f in all_files], ignore_index=True)
    return df

def get_critical_path(profile_tree: ProfileNode) -> List[Tuple[float,str]]:
    """Returns the critical path of the profile tree as a list of tuples (time, signature)."""
    critical_path = []
    current_node = profile_tree

    while current_node:
        # Get the time spent in the current node
        time_spent = current_node.total_time_ms
        signature = current_node.signature

        # Add to the critical path
        critical_path.append({
            'signature': signature,
            'total_time_ms': time_spent,
            'self_time_ms': current_node.self_time_ms,
        })

        # Move to the child with the highest total time
        current_node = max(current_node.children, key=lambda x: x.total_time_ms, default=None)

    return critical_path

def create_visual_report(profiling_summary, past_results_df, viz_path):
    """ Creates a visual dashboard showing the trend of run_time over the past results as well as the KPIs of the current run"""
    
    # Set up the plotting style
    plt.style.use('default')
    sns.set_palette("husl")
    
    # Create figure with subplots
    fig = plt.figure(figsize=(16, 12))
    
    # Add title with more space
    fig.suptitle(f'Performance Profile Analysis - DES4SG Simulation\n'
                 f'Branch: {profiling_summary.branch} | Commit: {profiling_summary.commit_hash} | {profiling_summary.profiling_timestamp}', 
                 fontsize=16, fontweight='bold', y=0.98)
    
    # 1. Performance Trend Over Time (spans all three top columns)
    ax1 = plt.subplot(2, 1, 1)
    # 1. Performance Trend Over Time (spans all three top columns)
    ax1 = plt.subplot(2, 1, 1)
    
    # Prepare current run data
    current_commit_time = pd.to_datetime(profiling_summary.commit_timestamp)
    current_data = {
        'commit_timestamp': profiling_summary.commit_timestamp,
        'branch': profiling_summary.branch,
        'commit_hash': profiling_summary.commit_hash,
        'total_time_ms': profiling_summary.total_time_ms,
        'total_time_std': profiling_summary.total_time_std
    }
    
    # Combine with historical data and handle duplicates
    if not past_results_df.empty:
        # Check if current commit already exists in history
        existing_mask = (past_results_df['commit_hash'] == profiling_summary.commit_hash)
        if existing_mask.any():
            # Update existing entry with current data
            past_results_df.loc[existing_mask, 'total_time_ms'] = profiling_summary.total_time_ms
            past_results_df.loc[existing_mask, 'total_time_std'] = profiling_summary.total_time_std
            past_results_df.loc[existing_mask, 'profiling_timestamp'] = profiling_summary.profiling_timestamp
            trend_df = past_results_df.copy()
        else:
            # Add current data to historical data
            current_df = pd.DataFrame([current_data])
            trend_df = pd.concat([past_results_df, current_df], ignore_index=True)
    else:
        # Only current data available
        trend_df = pd.DataFrame([current_data])
    
    # Convert timestamps to datetime using commit_timestamp
    trend_df['timestamp'] = pd.to_datetime(trend_df['commit_timestamp'], format='%Y-%m-%d %H:%M:%S', errors='coerce')
    
    # Remove rows with invalid timestamps
    trend_df = trend_df.dropna(subset=['timestamp'])
    
    if not trend_df.empty:
        trend_df = trend_df.sort_values(['branch', 'timestamp'])
        
        # Plot trend lines for each branch with error bars
        for branch, grp in trend_df.groupby('branch'):
            grp = grp.sort_values('timestamp')
            
            # Prepare error bar data (use std if available, otherwise 0)
            yerr = grp['total_time_std'].fillna(0) if 'total_time_std' in grp.columns else None
            
            if len(grp) >= 2:  # Line plot with error bars
                ax1.errorbar(grp['timestamp'], grp['total_time_ms'], yerr=yerr,
                           fmt='o-', label=branch, linewidth=2, markersize=6, capsize=5)
            elif len(grp) == 1:  # Single point with error bar
                ax1.errorbar(grp['timestamp'], grp['total_time_ms'], yerr=yerr,
                           fmt='o', label=branch, markersize=8, capsize=5)
        
        # Highlight current run
        is_current = (trend_df['commit_hash'] == profiling_summary.commit_hash)
        if is_current.any():
            current_point = trend_df[is_current].iloc[0]
            ax1.scatter(current_point['timestamp'], current_point['total_time_ms'], 
                       color='red', s=150, marker='*', label='Current Run', zorder=10, edgecolor='black')
        
        ax1.set_xlabel('Commit Time')
        ax1.set_ylabel('Total Time (ms)')
        ax1.set_title('Performance Trend Over Time (with ±1σ error bars)', fontsize=14, pad=20)
        ax1.legend(fontsize=10)
        ax1.grid(True, alpha=0.3)
        
        # Format x-axis for better readability
        fig.autofmt_xdate()
    else:
        ax1.text(0.5, 0.5, 'No valid timestamp data\nfor trend analysis', 
                ha='center', va='center', transform=ax1.transAxes, fontsize=12)
        ax1.set_title('Performance Trend Over Time', fontsize=14, pad=20)
    
    # 2. Current Run Performance Statistics (Bar Chart with Error Bars)
    ax2 = plt.subplot(2, 3, 4)
    
    metrics = ['Total Time (ms)', 'Function Calls']
    means = [profiling_summary.total_time_ms, profiling_summary.function_calls]
    stds = [profiling_summary.total_time_std, profiling_summary.function_calls_std]
    
    bars = ax2.bar(metrics, means, yerr=stds, capsize=5, alpha=0.7, color=['skyblue', 'lightcoral'])
    ax2.set_title('Current Run Performance\n(Mean ± Std)')
    ax2.set_ylabel('Value')
    
    # Add value labels on bars
    for bar, mean, std in zip(bars, means, stds):
        height = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2., height,
                f'{mean:.1f}\n±{std:.1f}',
                ha='center', va='bottom', fontsize=9)
    
    # 3. System Information Summary
    ax3 = plt.subplot(2, 3, 5)
    ax3.axis('off')
    
    system_text = f"""
    System Information
    ==================
    Host: {profiling_summary.system_info.get('hostname', 'Unknown')}
    OS: {profiling_summary.system_info.get('os', 'Unknown')}
    CPU: {profiling_summary.system_info.get('cpu_count', 'Unknown')} cores
    Memory: {profiling_summary.system_info.get('total_memory', 'Unknown')}
    Python: {profiling_summary.system_info.get('python_version', 'Unknown')}
    
    Run Configuration
    =================
    Runs: {profiling_summary.number_of_runs}
    Branch: {profiling_summary.branch}
    Commit: {profiling_summary.commit_hash}
    """
    
    ax3.text(0.05, 0.95, system_text, transform=ax3.transAxes, fontsize=9,
             verticalalignment='top', fontfamily='monospace',
             bbox=dict(boxstyle="round,pad=0.5", facecolor="lightgray", alpha=0.8))
    
    # 4. Performance Variance Analysis
    ax4 = plt.subplot(2, 3, 6)
    
    # Create a radar-like plot showing min, mean, max for current run
    metrics_radar = ['Total Time', 'Function Calls']
    
    # Normalize values for better visualization
    time_range = [profiling_summary.total_time_min, profiling_summary.total_time_ms, profiling_summary.total_time_max]
    calls_range = [profiling_summary.function_calls_min, profiling_summary.function_calls, profiling_summary.function_calls_max]
    
    x_pos = np.arange(len(metrics_radar))
    width = 0.25
    
    ax4.bar(x_pos - width, [profiling_summary.total_time_min, profiling_summary.function_calls_min], 
           width, label='Min', alpha=0.7, color='lightgreen')
    ax4.bar(x_pos, [profiling_summary.total_time_ms, profiling_summary.function_calls], 
           width, label='Mean', alpha=0.7, color='orange')
    ax4.bar(x_pos + width, [profiling_summary.total_time_max, profiling_summary.function_calls_max], 
           width, label='Max', alpha=0.7, color='lightcoral')
    
    ax4.set_xlabel('Metrics')
    ax4.set_ylabel('Value')
    ax4.set_title('Current Run Variance\n(Min/Mean/Max)')
    ax4.set_xticks(x_pos)
    ax4.set_xticklabels(metrics_radar)
    ax4.legend()
    ax4.grid(True, alpha=0.3)
    
    # Adjust layout and save
    plt.tight_layout()
    plt.subplots_adjust(top=0.90)  # More space for title
    
    plt.savefig(viz_path, dpi=300, bbox_inches='tight')
    plt.close()  # Close to free memory
    

if __name__ == "__main__":
    # setup directory
    profiling_dir = Path('profiling')
    profiling_dir.mkdir(exist_ok=True)
    
    profiling_config_dir = profiling_dir / f"config"
    profiling_results_dir = profiling_dir / f"results"
    profiling_config_dir.mkdir(exist_ok=True)
    profiling_results_dir.mkdir(exist_ok=True)
    
    sim_output_dir = profiling_dir / 'simulation_output'
    
    
    # Get git information
    commit_hash = get_git_commit_hash()
    branch_name = get_git_branch()
    commit_timestamp = get_git_commit_timestamp()
    safe_branch_name = sanitize_branch_name(branch_name)
    current_timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Get system information
    system_info = get_system_info()
    
    # Configuration
    number_of_runs = 5  # Number of simulation runs
    
    # create simulation manager
    sim_manager = SimulationManager(str(profiling_config_dir), str(sim_output_dir))
    
    # Run profiler for each simulation run
    print(f"Running {number_of_runs} profiled simulation runs...")
    total_times = []
    function_calls = []
    critical_paths = []

    for i in tqdm(range(number_of_runs), desc="Profiling runs"):
        
        # Create a new profiler for this run
        profiler = Profiler()
        profiler.start()
        
        # Run the simulation
        sim = sim_manager.create_simulation(f'run_{i:02d}', penalty_model_class=LinearDensityPenaltyModel, 
                                            console_output=False, save_scene_graphs=False)
        sim.run()
        
        # Stop profiling and get session
        profiler.stop()
        session = profiler.last_session
        
        # Process this run's results
        profiler_tree = build_profile_tree(session.root_frame())
        critical_path = get_critical_path(profiler_tree)
        
        # store results
        total_times.append(session.duration * 1000)  # Convert to milliseconds
        function_calls.append(profiler_tree.size)
        critical_paths.append(critical_path)
        
    
    # Aggregate results across all runs
    print(f"\nAggregating results from {number_of_runs} runs...")
    
    profiling_summary = ProfileResults(
        branch=branch_name,
        commit_hash=commit_hash,
        commit_timestamp=commit_timestamp,
        profiling_timestamp=current_timestamp,
        number_of_runs=number_of_runs,
        system_info=system_info,
        config=sim_manager.config.to_dict(),
        total_time_ms=np.mean(total_times),
        total_time_max=np.max(total_times),
        total_time_min=np.min(total_times),
        total_time_std=np.std(total_times),
        function_calls=int(np.mean(function_calls)),
        function_calls_max=int(np.max(function_calls)),
        function_calls_min=int(np.min(function_calls)),
        function_calls_std=float(np.std(function_calls)),
        critical_path=critical_paths
    )
    
    # Try to load past results
    past_results = []
    for result in profiling_results_dir.glob('*_summary.json'):
        past_results.append(json.load(result.open()))

    # place past results in df
    past_results_df = pd.DataFrame(past_results)

    # base path for results
    result_base_signature = f"{commit_timestamp.replace(':','-').replace(' ', '-')}_{safe_branch_name}_{commit_hash}"
    result_summary_path = profiling_results_dir / f"{result_base_signature}_summary.json"
    html_report_path = profiling_results_dir / f"{result_base_signature}_report.html"
    visual_report_path = profiling_results_dir / f"{result_base_signature}_visualization.png"

    # Save profiling summary to JSON
    res_dict = asdict(profiling_summary)
    with open(result_summary_path, "w+") as res_file:
        json.dump(res_dict, res_file, indent=2)
    
    # visual report
    create_visual_report(profiling_summary, past_results_df, visual_report_path)
    
    # Save HTML report
    with open(html_report_path, 'w') as f:
        f.write(profiler.output_html())
        