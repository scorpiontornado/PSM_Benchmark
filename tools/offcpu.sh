#!/bin/bash
# Record information to help find out why, at higher thread counts (e.g. 32), the
# pool's threads are inside a task but off the CPU for up to a third of the run.
#
# Performs five 32-thread runs of the pool with calloc on: counting on YouTube,
# DBLP and Human, and storing on DBLP in big and small blocks.
#
# Uses perf to sample context switches - for each one, it logs the thread's
# user-space call stack, whether the thread was preempted or blocked, and the
# times it was switched out and back in. This gives the time off the CPU, split
# by cause (preempted/blocked) and the function the thread was in.
#
# Needs perf_event_paranoid 1 or lower.
#
# Usage: tools/offcpu.sh <datasets_dir> <out_dir>
# Run from the repo root. Per run it writes <name>.txt.gz (perf script's output),
# <name>.log (the driver's log), <name>.err (perf's messages) and <name>.data.

set -euo pipefail
datasets=$1
out=$2
mkdir -p "$out"

pool="-QorCandi C -split linear -schedule busy2idlenostop"
pool+=" -BackMethods DPiso_DPiso_LFTJ -zeroalloc calloc"
count="-mode count -sink globallock"
delivered="-mode match -sink threadlocal -block 524288"
small_blocks="-mode match -sink threadlocal -block 4096"

dblp="-d $datasets/dblp/L15/dblp-15.txt"
dblp+=" -q $datasets/dblp/L15/Q10/bin3/Q10-1.txt"
human="-d $datasets/human/Lnative/human-native.txt"
human+=" -q $datasets/human/Lnative/Q10/bin2/Q10-1.txt"
youtube="-d $datasets/youtube/L15/youtube-15.txt"
youtube+=" -q $datasets/youtube/L15/Q10/bin3/Q10-21.txt"

# record <name> <sample every nth switch> <graph and query> <delivery>
# Every switch is logged either way; the sampling only thins out the stacks.
# perf itself runs on CPUs 14-15, so it doesn't preempt the workers on CPUs 16-47.
record() {
    taskset -c 14-15 perf record -e context-switches -c "$2" \
        --call-graph dwarf,4096 --switch-events -o "$out/$1.data" -- \
        taskset -c 16-47 build/matching/SubgraphMatching.out $3 $pool $4 \
        -threadnums 32 -num MAX -time_limit 30 -OutputFile "$out/$1.log" \
        2> "$out/$1.err"
    perf script -i "$out/$1.data" --show-switch-events 2>> "$out/$1.err" |
        gzip > "$out/$1.txt.gz"
}

record youtube-count 1 "$youtube" "$count"
record dblp-count 1 "$dblp" "$count"
record human-count 1 "$human" "$count"
record dblp-delivered 1 "$dblp" "$delivered"
record dblp-small-blocks 20 "$dblp" "$small_blocks"
ls -l "$out"
