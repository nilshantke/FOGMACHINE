import subprocess
from multiprocessing import Pool

CONFIG = "configs/karlsruhe_large"
TOTAL_RUNS = 40
PARALLEL_PROCESSES = 40 #number of cores to use for parallel execution
FLUSH_TO_DISK = True   # stream records to disk to reduce peak RAM
OUTPUT_FORMAT = "csv"  # 'csv' or 'parquet'

def run_single(i):
    cmd = [
        "python", "run_sim.py",
        "--config", CONFIG,
        "--runs", str(1),
        "--start-run-index", str(i),
    ]
    if FLUSH_TO_DISK:
        cmd.append("--flush-to-disk")
    if OUTPUT_FORMAT == "parquet":
        cmd += ["--output-format", "parquet"]
    subprocess.run(cmd, check=True)

if __name__ == "__main__":
    with Pool(PARALLEL_PROCESSES):  # number of parallel processes
        Pool(PARALLEL_PROCESSES).map(run_single, range(TOTAL_RUNS))