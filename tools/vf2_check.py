#!/usr/bin/env python3
"""Test if embedding counts match NetworkX's VF2++ to check correctness.

Usage: uv run tools/vf2_check.py <counts.csv> <graph.txt> <results.csv> <query.txt>...

Given a results CSV (written by run_plan.py), verify the embedding counts of
finished runs (the `embeddings` column) are the same as the counts on the same
queries found by NetworkX's VF2++ (Juttner and Madarasi, 2018). VF2++ doesn't
share code with the C++ build. Both count the non-induced, label-preserving,
injective matches (subgraph monomorphisms).

VF2++ takes up to around 45 min per query on DBLP, so its counts are kept in
<counts.csv> (created if missing) and reused for any query already there.
Queries with no finished runs in <results.csv> are skipped.

Exits with status 1 if any query disagrees.
"""

import csv
import os
import sys
import time

import networkx as nx


def load(path):
    graph = nx.Graph()
    with open(path) as f:
        for line in f:
            parts = line.split()
            if parts and parts[0] == "v":
                graph.add_node(int(parts[1]), label=int(parts[2]))
            elif parts and parts[0] == "e":
                graph.add_edge(int(parts[1]), int(parts[2]))
    return graph


def key(path):
    """The path below the datasets folder, as the prefix differs between machines."""
    return os.path.abspath(path).split("datasets/")[-1]


counts_path, data_path, results_path, *query_paths = sys.argv[1:]
data_key = key(data_path)

# Counts are keyed by (data graph, query), both as paths below the datasets folder.
cached = {}
if os.path.exists(counts_path):
    with open(counts_path) as f:
        for r in csv.DictReader(f):
            cached[(r["data"], r["query"])] = int(r["embeddings"])
else:
    with open(counts_path, "w", newline="") as f:
        csv.writer(f).writerow(["data", "query", "embeddings", "seconds"])

recorded = {}
with open(results_path) as f:
    for r in csv.DictReader(f):
        if r["embeddings"] and r["overtime"] == "0":
            key = (key(r["data"]), key(r["query"]))
            recorded.setdefault(key, set()).add(int(r["embeddings"]))

data = None

disagreements = 0
for query_path in query_paths:
    tail = key(query_path)
    key = (data_key, tail)

    # Skip queries with nothing to compare against
    found = recorded.get(key, set())
    if not found:
        print(f"{tail}: no recorded runs, skipped", flush=True)
        continue

    if key in cached:
        count = cached[key]
        source = "cached"
    else:
        # Only load data if a count is missing (takes a while for DBLP)
        if data is None:
            data = load(data_path)
        query = load(query_path)

        start = time.time()
        count = 0
        for _ in nx.vf2pp_all_monomorphisms(data, query, node_label="label"):
            count += 1
        seconds = time.time() - start

        cached[key] = count
        with open(counts_path, "a", newline="") as f:
            csv.writer(f).writerow([data_key, tail, count, f"{seconds:.1f}"])
        source = f"{seconds:.1f} s"

    if found == {count}:
        verdict = "AGREE"
    else:
        verdict = "DISAGREE"
        disagreements += 1
    counts = f"VF2++ {count} ({source}), recorded {sorted(found)}"
    print(f"{tail}: {counts}, {verdict}", flush=True)

if disagreements:
    sys.exit(1)
