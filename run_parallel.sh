#!/bin/bash

TOTAL_RUNS=40
MAX_PARALLEL=40

for ((i=0; i<$TOTAL_RUNS; i++))
do
  echo "Running simulation $i"

  python run_sim.py \
    --config configs/karlsruhe_large \
    --results results \
    --runs 1 \
    --start-run-index $i &

  # limit parallel jobs
  if (( $(jobs -r | wc -l) >= MAX_PARALLEL ))
  then
    wait -n
  fi

done

wait
echo "All simulations finished"