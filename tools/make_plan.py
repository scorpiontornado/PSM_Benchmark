#!/usr/bin/env python3
"""Write the plan CSV for one Thesis C experiment, for run_plan.py.

Usage: python3 tools/make_plan.py <experiment> <datasets_dir> <plan.csv> [max_threads]
       [time_limit]

Run from the repo root. Experiments on the main graphs read the screened.txt files
written by screen_queries.py. max_threads (default 64) drops the processes above it,
for machines where 64 threads aren't allowed. time_limit (default 30 s) applies to
every process whose experiment doesn't set its own.
"""

import csv
import os
import sys

THESIS = "build/matching/SubgraphMatching.out"
REPAIRED = "../PSM_baseline_repaired/build/matching/SubgraphMatching.out"
UPSTREAM = "../PSM_baseline/build/matching/SubgraphMatching.out"

# Enumeration kernels: sequential backtracking methods given as filter_order_enumerate.
KERNELS = {
    "eLFTJ": "DPiso_DPiso_LFTJ",
    "eGQL": "GQL_GQL_GQL",
    "eCFL": "CFL_CFL_EXPLORE",
    "eCECI": "CECI_CECI_CECI",
    "eDPiso": "DPiso_DPiso_DPiso",
    "eCIR": "DPiso_CIRCINUS_CIRCINUS",
}

# The kernels Yu et al. run under QSplit (their Figure 2).
QSPLIT_KERNELS = ["eLFTJ", "eGQL", "eCFL", "eDPiso"]

GSPLIT_SPLITS = {
    "pUO": "upperone",
    "pEC": "linear",
    "pFL": "layer",
    "pWA": "workload",
}

GSPLIT_SCHEDULES = {
    "cBNS": "busy2idlenostop",
    "cBDS": "busy2idledepthstop",
    "cTO": "timeout",
}

# The artifact runs the static schedules only with -split layer.
GSPLIT_STATIC = {
    "pFL-cST": "-split layer -schedule static",
    "pWA-cST": "-split layer -schedule staticworkload",
}

QSPLIT_PATTERNS = {
    "pSW": "STAR",
    "pTW": "TWINTWIG",
    "pCJ": "SEED",
    "pST": "SKETCHTREE",
}

# The oneTBB schedules, each mapped to its splits and the flags that replace -schedule.
# oneTBB needs -queue concurrent for its atomic task counter.
# TODO: add cOTO once it's implemented.
ONETBB = {
    "cOST": (
        ["pFL"],
        "-schedule static -runtime onetbb -queue concurrent -spawn eager",
    ),
    "cOBNS": (
        ["pEC", "pFL"],
        "-schedule busy2idlenostop -runtime onetbb -queue concurrent -spawn eager",
    ),
    "cOBDS": (
        ["pEC", "pFL"],
        "-schedule busy2idledepthstop -runtime onetbb -queue concurrent -spawn eager",
    ),
}

# The oneTBB ablations, each mapped to the flags that replace -schedule.
# They run only with eLFTJ and eCFL: under pEC in the runtime comparison, and
# under more splits in runtime-splits.
ONETBB_ABLATIONS = {
    "cBNS-cq": "-schedule busy2idlenostop -queue concurrent",
    "cOBNS-lazy": (
        "-schedule busy2idlenostop -runtime onetbb -queue concurrent -spawn lazy"
    ),
    "cOBDS-lazy": (
        "-schedule busy2idledepthstop -runtime onetbb -queue concurrent -spawn lazy"
    ),
}

# The schedules in the runtime comparison, besides the ablations.
RUNTIME_SCHEDULES = ["cBNS", "cBDS", "cOBNS", "cOBDS"]

# The schedules that also run at 1 thread with splitting on (-split1thread), which
# measures each runtime's own overhead against the 1-thread NOSPLIT run.
# cBDS and cBNS-cq would repeat cBNS: one thread is never idle, so they never split.
SPLIT_ONE_THREAD = ["cBNS", "cOBNS", "cOBDS"]

# The graph comparison: ranks 1, 11, ..., 51 of HPRD's delivered sweep at 16 threads
# (mean rank over its 4 queries), then Yu et al.'s two recommendations. Rank 11 is
# pEC-cBNS-eCFL, one of the recommendations, so rank 12 takes its place.
GRAPH_COMBOS = [
    "pWA-cBNS-eCFL",
    "pWA-cBDS-eCECI",
    "pWA-cBNS-eCECI",
    "pFL-cBDS-eLFTJ",
    "pUO-cTO-eCFL",
    "pWA-cST-eCECI",
    "pEC-cBNS-eCFL",
    "pEC-cBNS-eCIR",
]

DELIVERY_GRAPHS = [("HPRD", "15"), ("dblp", "15"), ("youtube", "15")]

# The main graphs. 15 random labels is the smallest of Yu et al.'s four label counts
# (their Section 6.1); HPRD and Human also come with native labels.
MAIN = [
    ("HPRD", "15"),
    ("human", "15"),
    ("dblp", "15"),
    ("youtube", "15"),
    ("HPRD", "native"),
    ("human", "native"),
]
LARGE = [("orkut", "15"), ("twitch", "15"), ("ldbc-sf10", "native")]
THREADS = [2, 4, 8, 16, 32, 64]

# Query density bins. Experiments that need a single query take it from bin 2.
BINS = ["1", "2", "3"]

# The extra flags for each delivery column.
# Yu et al.'s setup is what they measured: GSplit counts without storing.
# The two controls don't take delivery flags.
# Thread-local runs always pass -block, so no result depends on the binary's default.
# 524,288 embeddings is 20 MiB per block for a 10-vertex query, so a DBLP query
# storing 290 million embeddings allocates about 550 blocks instead of 71,000 with
# 4096-embedding blocks (which stopped storing scaling past 16 threads on TODS1).
DELIVERY_FLAGS = {
    "delivered": "-mode match -sink threadlocal -block 524288",
    "yu-setup": "-mode count -sink globallock",
    "count": "-mode count -sink globallock",
    "globallock": "-mode match -sink globallock",
    "threadlocal": "-mode match -sink threadlocal -block 524288",
    "delivered-small-blocks": "-mode match -sink threadlocal -block 4096",
    "delivered-hugepages": "-mode match -sink threadlocal -block 524288 -hugepages",
    # 4,194,304 embeddings is 160 MiB per block: 8 times fewer blocks than 20 MiB.
    "delivered-giant-blocks": "-mode match -sink threadlocal -block 4194304",
    "delivered-giant-blocks-hugepages": (
        "-mode match -sink threadlocal -block 4194304 -hugepages"
    ),
    # eCIR only: each group of matches stored compressed (see matching/Materializer.h).
    "delivered-compressed": (
        "-mode match -sink threadlocal -block 524288 -frozengroups compress"
    ),
    "repaired": "",
    "upstream": "",
}
BOTH_COLUMNS = ["yu-setup", "delivered"]

# Yu et al.'s 100 combinations, named as in their paper:
# split-schedule-kernel under GSplit, pattern-kernel under QSplit.
YU_COMBOS = {}
for p, split in GSPLIT_SPLITS.items():
    for c, schedule in GSPLIT_SCHEDULES.items():
        for e, method in KERNELS.items():
            YU_COMBOS[f"{p}-{c}-{e}"] = (
                f"-QorCandi C -split {split} -schedule {schedule} -BackMethods {method}"
            )
for pc, flags in GSPLIT_STATIC.items():
    for e, method in KERNELS.items():
        YU_COMBOS[f"{pc}-{e}"] = f"-QorCandi C {flags} -BackMethods {method}"
for p, pattern in QSPLIT_PATTERNS.items():
    for e in QSPLIT_KERNELS:
        YU_COMBOS[f"{p}-{e}"] = (
            f"-QorCandi Q -Qpattern {pattern} -split linear -schedule busy2idlenostop "
            f"-BackMethods {KERNELS[e]}"
        )

ONETBB_COMBOS = {}
for c, (splits, flags) in ONETBB.items():
    for p in splits:
        for e, method in KERNELS.items():
            ONETBB_COMBOS[f"{p}-{c}-{e}"] = (
                f"-QorCandi C -split {GSPLIT_SPLITS[p]} {flags} -BackMethods {method}"
            )

ABLATION_COMBOS = {}
for p, split in GSPLIT_SPLITS.items():
    for c, flags in ONETBB_ABLATIONS.items():
        for e in ["eLFTJ", "eCFL"]:
            ABLATION_COMBOS[f"{p}-{c}-{e}"] = (
                f"-QorCandi C -split {split} {flags} -BackMethods {KERNELS[e]}"
            )

ALL_COMBOS = YU_COMBOS | ONETBB_COMBOS | ABLATION_COMBOS

# pEC-cBNS with eLFTJ and eCFL, used by the noise, pairing and in-process experiments.
PILOT_COMBOS = {n: YU_COMBOS[n] for n in ["pEC-cBNS-eLFTJ", "pEC-cBNS-eCFL"]}

experiment, datasets, out_path = sys.argv[1:4]
max_threads = 64
if len(sys.argv) > 4:
    max_threads = int(sys.argv[4])
default_time_limit = 30
if len(sys.argv) > 5:
    default_time_limit = int(sys.argv[5])
rows = []
unscreened = []


def graph_path(name, labels):
    return f"{datasets}/{name}/L{labels}/{name}-{labels}.txt"


def screened_queries(name, labels, per_bin, bins=BINS):
    """The first `per_bin` queries that passed screening in each density bin.

    A bin that has not been screened gives no queries and is added to `unscreened`,
    which is printed as a warning with the plan's size.
    """
    queries = []
    for b in bins:
        pool = f"{datasets}/{name}/L{labels}/Q10/bin{b}"
        if not os.path.exists(f"{pool}/screened.txt"):
            unscreened.append(f"{name}/L{labels}/bin{b}")
            continue

        with open(f"{pool}/screened.txt") as f:
            passed = [line.split()[0] for line in f if line.strip()]
        queries += [f"{pool}/{query}" for query in passed[:per_bin]]
    return queries


def slowest_queries(name, labels):
    """The screened query in each density bin that took longest on 1 thread."""
    queries = []
    for b in BINS:
        pool = f"{datasets}/{name}/L{labels}/Q10/bin{b}"
        seconds = {}
        with open(f"{pool}/screened.txt") as f:
            for line in f:
                if line.strip():
                    query, t = line.split()
                    seconds[query] = float(t)
        slowest = max(seconds, key=seconds.get)
        print(f"{pool}/{slowest}: {seconds[slowest]} s on 1 thread in screening")
        queries.append(f"{pool}/{slowest}")
    return queries


def first_queries(name, labels, size=10, bins=BINS, count=1):
    """The first `count` generated queries in each density bin, unscreened.

    A bin can be empty on a dense graph, where random walks rarely give sparse queries.
    """
    paths = []
    for b in bins:
        pool = f"{datasets}/{name}/L{labels}/Q{size}/bin{b}"
        for number in range(1, count + 1):
            paths.append(f"{pool}/Q{size}-{number}.txt")
    return [p for p in paths if os.path.exists(p)]


def pick(combos, names):
    """The named combinations, skipping any oneTBB schedule not implemented yet."""
    return {n: combos[n] for n in names if n in combos}


def make_cells(combos, threads):
    """Every combination at every thread count, as (name, flags, threads)."""
    return [(n, f, t) for n, f in combos.items() for t in threads]


def with_one_thread(combos, threads=THREADS):
    """Every combination at each thread count, plus the distinct 1-thread runs.

    At 1 thread the driver turns GSplit's splitting off, so the GSplit combinations
    become one run per kernel; QSplit stays the same.
    """
    one_thread = {}
    for name, flags in combos.items():
        if "-QorCandi Q" in flags:
            one_thread[name] = flags
        else:
            kernel = name.split("-")[-1]
            one_thread[f"NOSPLIT-{kernel}"] = (
                "-QorCandi C -split linear -schedule busy2idlenostop "
                f"-BackMethods {KERNELS[kernel]}"
            )
    return make_cells(combos, threads) + make_cells(one_thread, [1])


def split_one_thread(combos):
    """1-thread cells with -split1thread, for the combinations in SPLIT_ONE_THREAD."""
    cells = []
    for name, flags in combos.items():
        schedule = "-".join(name.split("-")[1:-1])
        if schedule in SPLIT_ONE_THREAD:
            cells.append((name, f"{flags} -split1thread", 1))
    return cells


def add_processes(
    data,
    queries,
    cells,
    deliveries,
    processes,
    binary=THESIS,
    time_limit=default_time_limit,
    cpus="",
    runs=1,
):
    """Add one plan row per process to rows.

    Each query, cell and delivery column gets `processes` identical processes,
    and each process runs `runs` times with one graph load.
    Kalibera and Jones (ISMM '13) call these two levels executions and iterations.
    """
    for query in queries:
        for name, flags, threads in cells:
            for delivery in deliveries:
                # Storing eCIR's matches needs -inheritfrozen or -frozensplitguard
                # (the binary aborts without), so only cells that add one store eCIR.
                if "-mode match" in DELIVERY_FLAGS[delivery] and name.endswith("-eCIR"):
                    continue

                delivery_flags = DELIVERY_FLAGS[delivery]
                # QSplit cannot count, so Yu et al.'s setup stores it through one lock.
                if delivery == "yu-setup" and "-QorCandi Q" in flags:
                    delivery_flags = DELIVERY_FLAGS["globallock"]

                for _ in range(processes):
                    rows.append(
                        {
                            "experiment": experiment,
                            "combination": name,
                            "delivery": delivery,
                            "data": data,
                            "query": query,
                            "threads": threads,
                            "runs": runs,
                            "cpus": cpus,
                            "binary": binary,
                            "flags": f"{flags} {delivery_flags} -time_limit {time_limit}",
                        }
                    )


def add_graph_processes(data, queries, processes, runs=1):
    """Add the graph comparison's processes for one graph, at 16 threads.

    GRAPH_COMBOS run in both columns, and Yu et al.'s recommended eCIR runs again with
    each of its two miscount fixes (described in GLOBALARGS, matching/Args.h).
    The guard only counts; -inheritfrozen also stores, as rows and as compressed groups.
    """
    cells = make_cells(pick(YU_COMBOS, GRAPH_COMBOS), [16])
    add_processes(data, queries, cells, BOTH_COLUMNS, processes, runs=runs)

    ecir = YU_COMBOS["pEC-cBNS-eCIR"]
    guard = {"pEC-cBNS-eCIR-frozensplitguard": f"{ecir} -frozensplitguard"}
    cells = make_cells(guard, [16])
    add_processes(data, queries, cells, ["yu-setup"], processes, runs=runs)

    inherit = {"pEC-cBNS-eCIR-inheritfrozen": f"{ecir} -inheritfrozen"}
    cells = make_cells(inherit, [16])
    deliveries = ["yu-setup", "delivered", "delivered-compressed"]
    add_processes(data, queries, cells, deliveries, processes, runs=runs)


match experiment:
    # 10 separate processes per cell, so the noise includes variation between processes,
    # not just between runs in one process.
    case "noise":
        queries = screened_queries("HPRD", "15", 1, bins=["2"])
        add_processes(
            graph_path("HPRD", "15"),
            queries,
            make_cells(PILOT_COMBOS, [1, 16, 32]),
            BOTH_COLUMNS,
            processes=10,
        )

    # Alone on socket 0, alone on socket 1, then paired.
    # Run with --pair, which pairs the rows that have no CPU set.
    case "pairing":
        for name, labels in [("HPRD", "15"), ("dblp", "15"), ("youtube", "15")]:
            queries = screened_queries(name, labels, 1, bins=["2"])
            for threads, cpu_sets in [
                (4, ["0-3", "16-19", ""]),
                (16, ["0-15", "16-31", ""]),
            ]:
                for cpus in cpu_sets:
                    add_processes(
                        graph_path(name, labels),
                        queries,
                        make_cells(PILOT_COMBOS, [threads]),
                        BOTH_COLUMNS,
                        processes=5,
                        cpus=cpus,
                    )

    # One process per graph and column, to read the driver's graph load time.
    case "load":
        for name, labels in MAIN + LARGE:
            add_processes(
                graph_path(name, labels),
                first_queries(name, labels, bins=["2"]),
                make_cells(pick(YU_COMBOS, ["pEC-cBNS-eLFTJ"]), [16]),
                BOTH_COLUMNS,
                processes=1,
            )

    # 6 processes of 3 runs against 18 processes of 1, to measure what running the large
    # graphs' repeats inside one process costs.
    case "inprocess":
        for name, labels in [("HPRD", "15"), ("dblp", "15")]:
            queries = screened_queries(name, labels, 1, bins=["2"])
            data = graph_path(name, labels)
            add_processes(
                data,
                queries,
                make_cells(PILOT_COMBOS, [16]),
                ["delivered"],
                processes=6,
                runs=3,
            )
            add_processes(
                data,
                queries,
                make_cells(PILOT_COMBOS, [16]),
                ["delivered"],
                processes=18,
            )

    # Every combination once at 1 and 64 threads, to catch crashes before a long batch.
    case "smoke":
        add_processes(
            graph_path("HPRD", "15"),
            screened_queries("HPRD", "15", 1, bins=["2"]),
            with_one_thread(ALL_COMBOS, [64]),
            BOTH_COLUMNS,
            processes=1,
        )

    # Every oneTBB schedule and ablation implemented so far, next to cBNS, on the
    # 10 shipped HPRD queries, so run_plan.py's count checks catch a schedule that
    # loses or duplicates embeddings before any timed run.
    case "onetbb-check":
        data = "datasets/HPRD/L15/HPRD-15.txt"
        queries = [f"datasets/HPRD/L15/Q10/Q10-{i}.txt" for i in range(1, 11)]
        cbns = pick(YU_COMBOS, ["pEC-cBNS-eLFTJ", "pEC-cBNS-eCFL"])
        combos = cbns | ONETBB_COMBOS | ABLATION_COMBOS
        cells = make_cells(combos, [1, 4, 8]) + split_one_thread(combos)
        add_processes(data, queries, cells, ["count", "delivered"], processes=1)

    # The thesis build in Yu et al.'s setup against the repaired control, and the
    # repaired control against the released artifact, on the HPRD graph and queries
    # they included in their artifact.
    case "validation":
        data = "datasets/HPRD/L15/HPRD-15.txt"
        queries = [f"datasets/HPRD/L15/Q10/Q10-{i}.txt" for i in range(1, 11)]
        cells = with_one_thread(YU_COMBOS, [4, 16, 32])
        add_processes(data, queries, cells, ["yu-setup"], processes=5)
        add_processes(data, queries, cells, ["repaired"], processes=5, binary=REPAIRED)

        # The released artifact aborts on QSplit above 1 thread.
        upstream_cells = [
            (n, f, t) for n, f, t in cells if t == 1 or "-QorCandi C" in f
        ]
        add_processes(
            data, queries, upstream_cells, ["upstream"], processes=5, binary=UPSTREAM
        )

    case "delivery":
        combos = PILOT_COMBOS | pick(YU_COMBOS, ["pST-eLFTJ"])
        for name, labels in DELIVERY_GRAPHS:
            queries = screened_queries(name, labels, 1)
            for sink in ["count", "globallock", "threadlocal"]:
                cells = with_one_thread(combos)
                # QSplit cannot count.
                if sink == "count":
                    cells = [(n, f, t) for n, f, t in cells if "-QorCandi C" in f]
                add_processes(
                    graph_path(name, labels), queries, cells, [sink], processes=5
                )

    case "sweep-hprd":
        data = graph_path("HPRD", "15")
        queries = screened_queries("HPRD", "15", 2)
        add_processes(
            data, queries, with_one_thread(YU_COMBOS), BOTH_COLUMNS, processes=3
        )

        # eCIR counting again with each of its two miscount fixes, -inheritfrozen and
        # -frozensplitguard (described in GLOBALARGS, matching/Args.h).
        fixed = {}
        for name, flags in YU_COMBOS.items():
            if name.endswith("-eCIR"):
                fixed[f"{name}-inheritfrozen"] = f"{flags} -inheritfrozen"
                fixed[f"{name}-frozensplitguard"] = f"{flags} -frozensplitguard"
        add_processes(
            data, queries, make_cells(fixed, THREADS), ["yu-setup"], processes=3
        )

        # eCIR storing its matches, with -inheritfrozen: every match as a row
        # (delivered, comparable with the other kernels), and each group compressed
        # (delivered-compressed, comparable with eCIR counting).
        inherited = {}
        for name, flags in fixed.items():
            if name.endswith("-inheritfrozen"):
                inherited[name] = flags
        one_thread = {
            "NOSPLIT-eCIR-inheritfrozen": (
                "-QorCandi C -split linear -schedule busy2idlenostop "
                f"-BackMethods {KERNELS['eCIR']} -inheritfrozen"
            )
        }
        cells = make_cells(inherited, THREADS) + make_cells(one_thread, [1])
        add_processes(
            data, queries, cells, ["delivered", "delivered-compressed"], processes=3
        )

    case "sweep-dblp":
        add_processes(
            graph_path("dblp", "15"),
            screened_queries("dblp", "15", 2),
            with_one_thread(YU_COMBOS),
            ["delivered"],
            processes=3,
        )

    case "sweep-onetbb":
        for name in ["HPRD", "dblp"]:
            add_processes(
                graph_path(name, "15"),
                screened_queries(name, "15", 2),
                make_cells(ONETBB_COMBOS, THREADS),
                ["delivered"],
                processes=3,
            )

    case "runtime":
        schedules = RUNTIME_SCHEDULES + list(ONETBB_ABLATIONS)
        combos = pick(
            ALL_COMBOS, [f"pEC-{c}-{e}" for c in schedules for e in ["eLFTJ", "eCFL"]]
        )
        for name, labels in MAIN:
            add_processes(
                graph_path(name, labels),
                screened_queries(name, labels, 3),
                with_one_thread(combos) + split_one_thread(combos),
                ["delivered"],
                processes=5,
            )

    # The pool against lazy oneTBB with every split, on the runtime comparison's
    # graphs and queries, in one batch so the splits share a binary and a machine.
    # Eager oneTBB stays pEC-only (the runtime comparison).
    case "runtime-splits":
        names = []
        for p in GSPLIT_SPLITS:
            for c in ["cBNS", "cBNS-cq", "cOBNS-lazy", "cBDS", "cOBDS-lazy"]:
                for e in ["eLFTJ", "eCFL"]:
                    names.append(f"{p}-{c}-{e}")
        combos = pick(ALL_COMBOS, names)
        for name, labels in MAIN:
            add_processes(
                graph_path(name, labels),
                screened_queries(name, labels, 3),
                with_one_thread(combos),
                ["delivered"],
                processes=3,
            )

    # A small runtime comparison for trying out a change to the runtime: on DBLP, the
    # screened query in each bin that took longest on 1 thread, at 16 and 32 threads,
    # plus the 1-thread runs. Not for reported results.
    case "runtime-quick":
        schedules = RUNTIME_SCHEDULES + list(ONETBB_ABLATIONS)
        combos = pick(
            ALL_COMBOS, [f"pEC-{c}-{e}" for c in schedules for e in ["eLFTJ", "eCFL"]]
        )
        add_processes(
            graph_path("dblp", "15"),
            slowest_queries("dblp", "15"),
            with_one_thread(combos, [16, 32]) + split_one_thread(combos),
            ["delivered"],
            processes=10,
        )

    # Compare counting against storing for the pool and lazy oneTBB at 1 to 32
    # threads, in every combination of three changes that make storing cheaper:
    #   - the visited array from calloc instead of a fill
    #   - result blocks of 4096 (small), 524,288 (big) or 4,194,304 (giant) embeddings
    #   - 2 MiB pages for big and giant blocks and the consolidated table (-hugepages)
    # Giant blocks change the memory map 8 times less often than big ones. With huge
    # pages, each change makes the other threads wait longer at 24-32 threads.
    # The 1-thread run (NOSPLIT) has one task, so calloc would change only one
    # visited array (about 1 MB on Youtube); it runs with the fill only.
    #
    # The queries are runtime-quick's on DBLP, plus the Human and Youtube queries
    # that stored embeddings fastest on 1 thread in the runtime comparison.
    # On TODS1, run_plan.py keeps up to 24 threads on one NUMA node; 32 spans both,
    # and 48 is one thread on every physical core.
    case "scaling":
        pool = ALL_COMBOS["pEC-cBNS-eLFTJ"]
        lazy = ALL_COMBOS["pEC-cOBNS-lazy-eLFTJ"]
        combos = {"pEC-cBNS-eLFTJ": pool, "pEC-cOBNS-lazy-eLFTJ": lazy}
        calloc_combos = {
            "pEC-cBNS-eLFTJ-calloc": f"{pool} -zeroalloc calloc",
            "pEC-cOBNS-lazy-eLFTJ-calloc": f"{lazy} -zeroalloc calloc",
        }
        threads = [2, 4, 8, 16, 24, 32, 48]
        cells = with_one_thread(combos, threads)
        cells += make_cells(calloc_combos, threads)
        deliveries = [
            "count",
            "delivered-small-blocks",
            "delivered",
            "delivered-hugepages",
            "delivered-giant-blocks",
            "delivered-giant-blocks-hugepages",
        ]
        add_processes(
            graph_path("dblp", "15"),
            slowest_queries("dblp", "15"),
            cells,
            deliveries,
            processes=5,
        )
        for name, labels, query in [
            ("human", "native", "bin2/Q10-1.txt"),
            ("youtube", "15", "bin3/Q10-21.txt"),
        ]:
            add_processes(
                graph_path(name, labels),
                [f"{datasets}/{name}/L{labels}/Q10/{query}"],
                cells,
                deliveries,
                processes=5,
            )

    # How much of the serial task creation (initTasks) at the start of a run is
    # buffer allocation, on the runtime experiment's queries.
    # Every runtime creates its first tasks the same way, so only run pool.
    case "init-timing":
        cells = make_cells(pick(ALL_COMBOS, ["pEC-cBNS-eLFTJ"]), [16, 32])
        for name, labels in [
            ("HPRD", "15"),
            ("human", "native"),
            ("dblp", "15"),
            ("youtube", "15"),
        ]:
            add_processes(
                graph_path(name, labels),
                screened_queries(name, labels, 3),
                cells,
                ["delivered"],
                processes=3,
            )

    # Ablate the two changes to initTasks (serial task creation at the start of a run):
    #   1. zeroing the visited array through calloc instead of a fill, and
    #   2. a fixed 256 initial tasks instead of 16 per thread.
    # The 1-thread baseline is only run once, as the arms are the same for it.
    case "init-ablation":
        base = ALL_COMBOS["pEC-cBNS-eLFTJ"]
        arms = {
            "pEC-cBNS-eLFTJ": base,
            "pEC-cBNS-eLFTJ-calloc": f"{base} -zeroalloc calloc",
            "pEC-cBNS-eLFTJ-init256": f"{base} -inittasks 256",
            "pEC-cBNS-eLFTJ-calloc-init256": f"{base} -zeroalloc calloc -inittasks 256",
        }
        cells = make_cells({"pEC-cBNS-eLFTJ": base}, [1])
        cells += make_cells(arms, [2, 4, 8, 16, 24, 32])
        for name, labels in [("human", "native"), ("dblp", "15"), ("youtube", "15")]:
            add_processes(
                graph_path(name, labels),
                screened_queries(name, labels, 3),
                cells,
                ["delivered"],
                processes=3,
            )

    # The scaling queries at 24 threads on one socket of TODS1 (CPUs 24-47, where the
    # scaling runs put 24 threads) against 12 cores on each socket (CPUs 12-35).
    # The scaling runs' 32 threads span both sockets, so this tells whether their jump
    # from 24 to 32 threads comes from the thread count or from crossing sockets,
    # for the pool and for lazy oneTBB. A third set, 12 cores of one socket with both
    # hardware threads of each (CPUs 24-35 and their siblings 72-83), measures what
    # sharing a core costs.
    case "placement":
        pool = ALL_COMBOS["pEC-cBNS-eLFTJ"]
        lazy = ALL_COMBOS["pEC-cOBNS-lazy-eLFTJ"]
        combos = {
            "pEC-cBNS-eLFTJ-calloc": f"{pool} -zeroalloc calloc",
            "pEC-cOBNS-lazy-eLFTJ-calloc": f"{lazy} -zeroalloc calloc",
        }
        cells = make_cells(combos, [24])
        deliveries = ["count", "delivered-small-blocks", "delivered"]
        queries = [(graph_path("dblp", "15"), q) for q in slowest_queries("dblp", "15")]
        for name, labels, query in [
            ("human", "native", "bin2/Q10-1.txt"),
            ("youtube", "15", "bin3/Q10-21.txt"),
        ]:
            queries.append(
                (graph_path(name, labels), f"{datasets}/{name}/L{labels}/Q10/{query}")
            )
        for cpus in ["24-47", "12-35", "24-35,72-83"]:
            for data, query in queries:
                add_processes(data, [query], cells, deliveries, processes=5, cpus=cpus)

    # The first 3 queries of every density bin, unscreened - the analysis filters out
    # queries too short to time, and reports those that time out after 30 s separately.
    case "graphs":
        for name, labels in MAIN:
            queries = first_queries(name, labels, count=3)
            add_graph_processes(graph_path(name, labels), queries, processes=3)

    # The first 3 queries of every density bin, like the graph comparison.
    case "labels":
        for name in ["HPRD", "dblp"]:
            for labels in ["1", "5", "15", "30", "45", "60"]:
                queries = first_queries(name, labels, count=3)
                add_graph_processes(graph_path(name, labels), queries, processes=3)

    # The first 3 queries of every density bin. Size 10 at 15 labels comes from the
    # label experiment.
    case "sizes":
        for name in ["HPRD", "dblp"]:
            for size in [20, 30]:
                queries = first_queries(name, "15", size, count=3)
                add_graph_processes(graph_path(name, "15"), queries, processes=3)

    # 30 s against 300 s time limits, to measure how much the 30 s limit biases results.
    # The delivered runs are the pool against lazy oneTBB (cBNS and cOBNS-lazy).
    # At 1 label most runs hit the window, so each cell runs once.
    case "window":
        graph_cells = make_cells(pick(YU_COMBOS, GRAPH_COMBOS), [16])
        pair_cells = make_cells(
            pick(ALL_COMBOS, ["pEC-cBNS-eCFL", "pEC-cOBNS-lazy-eCFL"]), [16]
        )
        for labels, processes in [("15", 3), ("1", 1)]:
            data = graph_path("dblp", labels)
            queries = first_queries("dblp", labels)

            for limit in [30, 300]:
                add_processes(
                    data,
                    queries,
                    graph_cells,
                    ["yu-setup"],
                    processes,
                    time_limit=limit,
                )
                add_processes(
                    data,
                    queries,
                    pair_cells,
                    ["delivered"],
                    processes,
                    time_limit=limit,
                )

    # Repeats run inside one process, because reloading a large graph for every run
    # costs too much.
    case "large":
        schedules = ["cBNS", "cBDS"] + list(ONETBB_ABLATIONS)
        runtime = pick(
            ALL_COMBOS, [f"pEC-{c}-{e}" for c in schedules for e in ["eLFTJ", "eCFL"]]
        )
        for name, labels in LARGE:
            # On LDBC SF10, filtering alone takes the 30 s limit for the queries
            # of bins 2 and 3, so every run of theirs counts 0 embeddings.
            bins = BINS
            if name == "ldbc-sf10":
                bins = ["1"]
            data = graph_path(name, labels)
            queries = first_queries(name, labels, bins=bins)
            add_processes(
                data,
                queries,
                with_one_thread(runtime) + split_one_thread(runtime),
                ["delivered"],
                processes=1,
                runs=3,
            )
            add_graph_processes(data, queries, processes=1, runs=3)

    case _:
        sys.exit(f"unknown experiment {experiment}")

rows = [r for r in rows if int(r["threads"]) <= max_threads]
if not rows:
    sys.exit("no processes: check the datasets directory")

missing = {r["data"] for r in rows if not os.path.exists(r["data"])}
if missing:
    print("warning: missing graphs:", *sorted(missing))
if unscreened:
    print("warning: not screened, so left out:", *unscreened)

os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
with open(out_path, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

total_runs = sum(int(r["runs"]) for r in rows)
print(f"{out_path}: {len(rows)} processes, {total_runs} runs")
