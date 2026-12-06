#!/bin/bash
# Reads the CPU sleep-state counters before and after small- and big-block storing
# runs (pool with calloc, DBLP, 32 threads on CPUs 16-47, three repeats each).
# Usage, from the repo root: tools/cpuidle.sh <datasets_dir> <out_dir>

set -euo pipefail
datasets=$1
out=$2
mkdir -p "$out"
cpus=$(seq 16 47)

pool="-QorCandi C -split linear -schedule busy2idlenostop"
pool+=" -BackMethods DPiso_DPiso_LFTJ -zeroalloc calloc"
dblp="-d $datasets/dblp/L15/dblp-15.txt"
dblp+=" -q $datasets/dblp/L15/Q10/bin3/Q10-1.txt"

# Prints "<state> <entries> <microseconds>" summed over the driver's CPUs.
snapshot() {
    for state in /sys/devices/system/cpu/cpu16/cpuidle/state*; do
        state=$(basename "$state")
        entries=0
        time=0
        for cpu in $cpus; do
            dir=/sys/devices/system/cpu/cpu$cpu/cpuidle/$state
            entries=$((entries + $(cat "$dir/usage")))
            time=$((time + $(cat "$dir/time")))
        done
        echo "$state $entries $time"
    done
}

for state in /sys/devices/system/cpu/cpu16/cpuidle/state*; do
    echo "$(basename "$state") $(cat "$state/name") exit latency $(cat "$state/latency") us"
done | tee "$out/states.txt"

# Warm-up run, not measured.
# TODO: document
taskset -c 16-47 build/matching/SubgraphMatching.out $dblp $pool \
    -mode match -sink threadlocal -block 524288 \
    -threadnums 32 -num MAX -time_limit 30 -OutputFile "$out/warmup.txt"

# The order of the two block sizes alternates, so neither always runs first.
for repeat in 1 2 3; do
    blocks="4096 524288"
    if [ $repeat -eq 2 ]; then
        blocks="524288 4096"
    fi
    for block in $blocks; do
        name="block$block-$repeat"
        # The driver appends to its log, so a rerun must not see an old one.
        rm -f "$out/$name.log"
        snapshot > "$out/$name.before"
        taskset -c 16-47 build/matching/SubgraphMatching.out $dblp $pool \
            -mode match -sink threadlocal -block $block \
            -threadnums 32 -num MAX -time_limit 30 -OutputFile "$out/$name.log"
        snapshot > "$out/$name.after"
    done
done

# Per run: enumerate time, then each state's entries and total seconds during the run
# (the run's whole process, graph loading included, over all 32 CPUs).
cd "$out"
for name in $(ls *.log | sed 's/\.log$//' | sort); do
    enum=$(grep -o "Enumerate time (seconds): [0-9.]*" "$name.log" | awk '{print $4}')
    echo "$name enumerate ${enum}s"
    join "$name.before" "$name.after" |
        awk '{printf "  %s entries %d time %.2fs\n", $1, $4 - $2, ($5 - $3) / 1e6}'
done
