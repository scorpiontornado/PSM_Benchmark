#!/bin/bash
# Pilot: does turning on huge pages in malloc (glibc 2.35+) cut storing's page faults?
# Usage, from the repo root: tools/hugepages_pilot.sh <datasets_dir> <out_dir>

set -euo pipefail
datasets=$1
out=$2
mkdir -p "$out"
ldd --version | head -1

pool="-QorCandi C -split linear -schedule busy2idlenostop"
pool+=" -BackMethods DPiso_DPiso_LFTJ -zeroalloc calloc"
dblp="-d $datasets/dblp/L15/dblp-15.txt"
dblp+=" -q $datasets/dblp/L15/Q10/bin3/Q10-1.txt"

for repeat in 1 2 3; do
    for threads in 1 32; do
        for block in 4096 524288; do
            for hugetlb in 0 1; do
                name="t$threads-block$block-hugetlb$hugetlb-$repeat"
                GLIBC_TUNABLES=glibc.malloc.hugetlb=$hugetlb taskset -c 16-47 \
                    /usr/bin/time -v -o "$out/$name.time" \
                    build/matching/SubgraphMatching.out $dblp $pool \
                    -mode match -sink threadlocal -block $block \
                    -threadnums $threads -num MAX -time_limit 30 \
                    -OutputFile "$out/$name.log"
            done
        done
    done
done

cd "$out"
for name in $(ls *.log | sed 's/\.log$//' | sort); do
    enum=$(grep -o "Enumerate time (seconds): [0-9.]*" "$name.log" | awk '{print $4}')
    sys=$(grep "System time" "$name.time" | awk '{print $NF}')
    faults=$(grep "Minor" "$name.time" | awk '{print $NF}')
    echo "$name enumerate ${enum}s sys ${sys}s minor_faults $faults"
done
