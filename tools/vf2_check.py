#!/usr/bin/env python3
"""Test if embedding counts match NetworkX's VF2 to check correctness.

Usage: python3 tools/vf2_check.py <data_graph.txt> <results.csv> <query.txt>...

Given a results CSV (written by run_plan.py), verify the embedding counts of
finished runs (the `embeddings` column) are the same as the counts on the same
queries found by NetworkX's VF2 (Cordella et al., 2004). VF2 doesn't share code
with the C++ build. Both count the non-induced, label-preserving, injective
matches (subgraph monomorphisms).

Exits with status 1 if any query disagrees.
"""

import csv
import os
import sys
import time

import networkx as nx
from networkx.algorithms import isomorphism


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


data_path, results_path, *query_paths = sys.argv[1:]
data = load(data_path)

# Get recorded results, only using the last four path components for portability
recorded = {}
with open(results_path) as f:
    for r in csv.DictReader(f):
        if r["embeddings"] and r["overtime"] == "0":
            tail = "/".join(r["query"].split("/")[-4:])
            recorded.setdefault(tail, set()).add(int(r["embeddings"]))

disagreements = 0
for query_path in query_paths:
    query = load(query_path)
    label_match = isomorphism.categorical_node_match("label", None)
    matcher = isomorphism.GraphMatcher(data, query, node_match=label_match)

    start = time.time()
    count = 0
    for _ in matcher.subgraph_monomorphisms_iter():
        count += 1
    seconds = time.time() - start

    tail = "/".join(os.path.abspath(query_path).split("/")[-4:])
    found = recorded.get(tail, set())
    if not found:
        verdict = "no recorded runs"
    elif found == {count}:
        verdict = "AGREE"
    else:
        verdict = "DISAGREE"
        disagreements += 1
    counts = f"VF2 {count} ({seconds:.1f} s), recorded {sorted(found)}"
    print(f"{tail}: {counts}, {verdict}", flush=True)

if disagreements:
    sys.exit(1)
