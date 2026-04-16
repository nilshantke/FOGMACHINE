import argparse
from pathlib import Path
from moviepy import VideoClip
import numpy as np
from des4sg.visualizer import Renderer
from des4sg.utils import time_to_seconds, seconds_to_time


def parse_time_input(time_input):
    """Parse time input - accepts either seconds (int) or HH:MM:SS (str).
    
    Args:
        time_input: Either an integer (seconds) or string (HH:MM:SS)
        
    Returns:
        int: Time in seconds
        
    Raises:
        ValueError: If time_input is not in a valid format
    """
    if isinstance(time_input, int):
        return time_input
    elif isinstance(time_input, str):
        # Check if it's a number string (backwards compatibility)
        try:
            return int(time_input)
        except ValueError:
            # Must be HH:MM:SS format
            return time_to_seconds(time_input)
    else:
        raise ValueError(f"Time input must be int (seconds) or str (HH:MM:SS), got {type(time_input)}")


def parse_arguments():
    """Parse command line arguments for the animation tool."""
    parser = argparse.ArgumentParser(
        description="Visualize simulation results at a specific timestamp",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument(
        "--results-path", "-r",
        type=Path,
        default=Path('results/bruchsal/run_00'),
        help="Path to the simulation results directory"
    )
    
    parser.add_argument(
        "--config-path", "-c",
        type=Path,
        default=Path('configs/bruchsal'),
        help="Path to the configuration directory"
    )
    
    parser.add_argument(
        "--start-time", "-s",
        type=str,
        default="00:00:00",
        help="Start time for visualization (in seconds or HH:MM:SS format)"
    )
    
    parser.add_argument(
        "--end-time", "-e",
        type=str,
        default="02:00:00",
        help="End time for visualization (in seconds or HH:MM:SS format)"
    )

    parser.add_argument(
        "--marked-node-id", "-n",
        type=str,
        default="c562c745-7677-4ede-bba2-3ecc06d0eb01",
        help="ID of the node to mark in the visualization"
    )
    
    parser.add_argument(
        "--speedup", "-u", 
        type=float, default=1.0, 
        help="Speedup factor for the animation"
    )
    
    parser.add_argument(
        "--fps", "-p", 
        type=float, default=30, 
        help="Frames per second for the output video"
    )
    
    parser.add_argument(
        "--output", "-o",
        type=Path, default=None,
        help="Output path for the generated video MP4 file"
    )
    
    parser.add_argument(
        "--bbox", "-b",
        type=float, nargs=2, default=None, metavar=('WIDTH', 'HEIGHT'),
        help="Bounding box size (width, height) centered around marked node. If not specified, renders the whole graph."
    )
    
    parser.add_argument(
        "--observed", 
        action="store_true",
        help="Use observed scene graph instead of ground truth (default: False, uses ground truth)"
    )
    
    parser.add_argument(
        "--foggy",
        action="store_true",
        help="Enable foggy visualization mode - shows GT scene graph with fog overlay in unobserved regions (cannot be used with --observed)"
    )
    
    args = parser.parse_args()
    
    # Validate that foggy and observed are not both set
    if args.foggy and args.observed:
        parser.error("--foggy and --observed cannot be used together")
    
    return args


def print_config_table(args, start_time_seconds, end_time_seconds, sim_duration, video_duration, fps):
    """Print a nicely formatted configuration table with all parameters."""
    
    # Table configuration
    table_width = 68
    label_width = 16
    value_width = table_width - label_width - 6  # 6 for borders and spacing
    
    def format_row(icon_label, value):
        """Format a table row with proper truncation."""
        value_str = str(value)
        if len(value_str) > value_width:
            if '/' in value_str:  # Path truncation - keep end
                value_str = f"...{value_str[-(value_width-3):]}"
            else:  # General truncation
                value_str = f"{value_str[:value_width-3]}..."
        return f"│ {icon_label:<{label_width}} │ {value_str:<{value_width}} │"
    
    # Title box
    title_text = "🎬 FOGMACHINE - Animation 🎬"
    print(f"┌{'─' * (table_width)}┐")
    print(f"│{title_text:^{table_width-2}}│")
    print(f"├{'─' * (table_width)}┤")
    
    # Configuration section
    config_header = "📋 Configuration"
    config_padding = table_width - len(config_header) - 4
    print(f"├─ {config_header} {'─' * config_padding}┤")
    print(format_row("📁 Results Path ", args.results_path))
    print(format_row("⚙️  Config Path ", args.config_path))
    print(format_row("🎯 Marked Node", args.marked_node_id))
    
    # Combine bbox info
    bbox_info = f"{args.bbox[0]}m × {args.bbox[1]}m" if args.bbox else "Full graph"
    print(format_row("📐 Render Area", bbox_info))
    
    # Data source info
    data_source = "Observed scene graph" if args.observed else "Ground truth scene graph"
    print(format_row("📊 Data Source", data_source))
    
    # Timing section  
    timing_header = "⏱️  Timing"
    timing_padding = table_width - len(timing_header) - 2
    print(f"├─ {timing_header} {'─' * timing_padding}┤")
    
    # Format time range nicely
    start_time_str = seconds_to_time(start_time_seconds)
    end_time_str = seconds_to_time(end_time_seconds)
    time_range = f"{start_time_str} ➡️  {end_time_str} ({seconds_to_time(sim_duration)} total)"
    print(format_row("⏰ Time Range", time_range))
    
    # Video settings section
    video_header = "🎬 Video Settings"
    video_padding = table_width - len(video_header) - 4
    print(f"├─ {video_header} {'─' * video_padding}┤")
    
    # Combine multiple float values into one row
    video_specs = f"{args.speedup}× speed • {video_duration:.1f}s duration • {fps} FPS"
    print(format_row("📹 Video Specs", video_specs))
    print(format_row("💾 Output File", args.output))
    
    print(f"└{'─' * (table_width)}┘")


if __name__ == "__main__":
    args = parse_arguments()
    
    # Parse time inputs (convert HH:MM:SS to seconds if needed)
    try:
        start_time_seconds = parse_time_input(args.start_time)
        end_time_seconds = parse_time_input(args.end_time)
    except ValueError as e:
        print(f"❌ Error parsing time input: {e}")
        exit(1)
    
    # Validate time range
    if start_time_seconds >= end_time_seconds:
        print(f"❌ Error: Start time ({args.start_time}) must be before end time ({args.end_time})")
        exit(1)
    
    # Handle output path => save to results_path if not specified
    if args.output is None:
        args.output = args.results_path / "animation.mp4"
        
    # calculate simulation and video duration
    sim_duration = end_time_seconds - start_time_seconds
    video_duration = sim_duration / args.speedup
    fps = args.fps

    # Print enhanced configuration table
    print()  # Add some spacing
    print_config_table(args, start_time_seconds, end_time_seconds, sim_duration, video_duration, fps)


    # Initialize Renderer
    print("\n🚀 Initializing Renderer...")
    if args.bbox:
        print(f"🎯 Rendering centered view: {args.bbox[0]}m × {args.bbox[1]}m around node {args.marked_node_id}")
    else:
        print("🗺️  Rendering full graph view")
    
    # Show data source
    data_source = "observed scene graph" if args.observed else "ground truth scene graph"
    if args.foggy:
        data_source += " (with fog overlay)"
    print(f"📊 Using: {data_source}")

    renderer = Renderer(results_path=args.results_path, config_path=args.config_path,
                        focus_node_id=args.marked_node_id, bbox=args.bbox, observed=args.observed, foggy=args.foggy)
    print("✅ Renderer initialized successfully!")

    # Run animation
    print("\n🎪 Starting animation generation...")
    
    def make_frame(t):
        timestamp = start_time_seconds + t * args.speedup
        img = renderer.render_at_timestamp(timestamp)
        return np.array(img)
       
    clip = VideoClip(make_frame, duration=video_duration)
    
    # Create output directory if it doesn't exist
    args.output.parent.mkdir(parents=True, exist_ok=True)
    
    clip.write_videofile(str(args.output), fps=fps, codec="libx264", threads=4)
