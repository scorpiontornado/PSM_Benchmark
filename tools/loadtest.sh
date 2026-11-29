#!/bin/bash
# Checks whether small-block storing at 32 threads actually gets faster when
# other processes compete for the same CPUs, as in some earlier experiments:
# on an idle machine these runs were 2-4x slower than on a busy one (with many
# processes from other users running), while big-block runs were not.
#
# Runs the pool with calloc on DBLP, storing in small (160 KiB) and big (20 MiB)
# blocks, with 0, 16 and 32 busy-loop processes on the driver's CPUs (16-47).
# Three repeats of each (as the outer loop, to mitigate short load spikes).
#
# Usage: tools/loadtest.sh <datasets_dir> <out_dir>
# Run from the repo root. Writes one driver log per run and prints the times.

set -euo pipefail
datasets=$1
out=$2
mkdir -p "$out"

pool="-QorCandi C -split linear -schedule busy2idlenostop"
pool+=" -BackMethods DPiso_DPiso_LFTJ -zeroalloc calloc"
dblp="-d $datasets/dblp/L15/dblp-15.txt"
dblp+=" -q $datasets/dblp/L15/Q10/bin3/Q10-1.txt"

for repeat in 1 2 3; do
    for busy in 0 16 32; do
        for block in 4096 524288; do
            pids=()
            for i in $(seq 1 $busy); do
                taskset -c 16-47 bash -c 'while :; do :; done' &
                pids+=($!)
            done

            name="busy$busy-block$block-$repeat"
            taskset -c 16-47 build/matching/SubgraphMatching.out $dblp $pool \
                -mode match -sink threadlocal -block $block \
                -threadnums 32 -num MAX -time_limit 30 -OutputFile "$out/$name.log"

            if [ $busy -gt 0 ]; then
                kill "${pids[@]}"
                wait "${pids[@]}" 2> /dev/null || true
            fi
        done
    done
done

grep "Enumerate time" "$out"/*.log | sort
