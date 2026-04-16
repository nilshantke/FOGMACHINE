from tqdm import tqdm
from pathlib import Path
import argparse
import shutil

from des4sg.sim import SimulationManager
from des4sg.linear_density_penalty_model import LinearDensityPenaltyModel
import experiment_documentation.reporter as reporter

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Run simulation with configurable parameters')
    parser.add_argument('--config', type=str, default='configs/example',
                        help='Path to configuration directory (default: ./configs/example)')
    parser.add_argument('--results', type=str, default='results',
                        help='Path to results directory (default: ./results)')
    parser.add_argument('--runs', type=int, default=5,
                        help='Number of simulation runs (default: 5)')
    parser.add_argument('--console-output', action='store_true', default=False,
                        help='Enable console output during simulation (default: False)')
    parser.add_argument('--save-scene-graphs', action='store_true', default=False,
                        help='Save scene graphs during simulation (default: False)')
    parser.add_argument('--skip-existing', action='store_true', default=False,
                        help='Skip existing simulation runs (default: False)')
    parser.add_argument('--save-no-adr-states', action='store_true', default=False,
                        help='Do not save ADR states during simulation (default: False)')
    parser.add_argument('--enable-logging', action='store_true', default=False,
                        help='Enable logging during simulation (default: False)')
    parser.add_argument('--start-run-index', type=int, default=0,
                        help='Starting index for simulation runs (default: 0)')
    parser.add_argument('--flush-to-disk', action='store_true', default=False,
                        help='Stream records to disk incrementally instead of accumulating in RAM (default: False)')
    parser.add_argument('--output-format', type=str, default='csv', choices=['csv', 'parquet'],
                        help='Output file format: csv or parquet (default: csv)')

    args = parser.parse_args()
    
    config_directory = Path(args.config)
    sim_manager = SimulationManager(args.config, args.results)

    # Write experiment reports
    repository_path = Path(".").resolve()
    output_directory = sim_manager.output_directory
    output_directory.mkdir(parents=True, exist_ok=True)
    reporter.write_git_report(repository_path, output_directory / "git_report_des4sg.txt")
    reporter.write_args_report(vars(args), output_directory / "args_report.txt")
    
    # determine the missing simulation runs that are not yet completed
    runs_to_execute = []
    if args.skip_existing:
        # find all runs that are not yet completed
        runs_to_execute = [(i, name) for i in range(args.start_run_index, args.start_run_index + args.runs) for name in [f'run_{i:02d}'] if not sim_manager.simulation_completed(name, save_adr_state = not(args.save_no_adr_states), enable_logging=args.enable_logging)]

        if len(runs_to_execute) == 0:
            print(f'No new runs to execute. Configured runs: {args.runs}. You may increase the number of runs or disable --skip-existing.')
            exit(0)

        print(f'Skipping existing runs. Will continue from run {runs_to_execute[0][1]}.')
    else:
        # If not skipping existing, we run from 0 to args.runs
        runs_to_execute = [(i, f'run_{i:02d}') for i in range(args.start_run_index, args.start_run_index + args.runs)]

    print(f'Running {len(runs_to_execute)} simulations starting from {runs_to_execute[0][1]} with config: {args.config}')
    for i, name in tqdm(runs_to_execute):
        sim = sim_manager.create_simulation(name,
                                            penalty_model_class=LinearDensityPenaltyModel,
                                            console_output=False,
                                            save_scene_graphs=False,
                                            save_adr_states= not(args.save_no_adr_states),
                                            random_seed_offset=i,  # Use run index as random seed for reproducibility
                                            enable_logging=args.enable_logging,
                                            flush_to_disk=args.flush_to_disk,
                                            output_format=args.output_format
                                            )
        sim.run()