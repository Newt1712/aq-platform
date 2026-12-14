"""S11, second half: extrapolation on paper from measured numbers (plan section 8). Nothing here is measured at scale.

Every input is either MEASURED (source named) or an ASSUMPTION (flagged). The method is the plan's:
  nodes   = ceil(load / capacity per node / utilisation) + 1 spare node (N+1)
  storage = events x bytes per event x copies kept
  cost    = nodes x assumed unit price (a parameter, stated as an estimate), plus R2 at its published price
Because the measured capacities are lower bounds (S2: the replayer, not the speed layer, saturated; S11: a one-month
job pays Spark's fixed start-up cost), the node counts are UPPER bounds on what is needed.
Writes reports/platform/s11_extrapolation.csv (scenario, quantity, low, high, unit, basis) and prints the same table.

Usage: python platform/scenarios/s11_extrapolate.py
"""
import csv
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "reports" / "platform" / "s11_extrapolation.csv"

# ---- MEASURED -------------------------------------------------------------------------------------------------
N1_FILES, N1_LANDING_B, N1_ROWS = 505_614, 462_637_407, 40_766_382          # s13_rerun.csv, normalize stats
N1_CURATED_B, N1_VIEWS_B = 193_544_885, 168_908_466                        # R2 listing 2026-12-08 (314 / 374 objects), same in r2_usage.csv
ASIA_FILES, ASIA_GZ_B = 5_326_296, 5.19e9                                  # full S3 LIST 2026-11-25 (openaq_inventory.py)
LIVE_DELIVERED_PER_CYCLE = 142.8                                            # 88 steady poller cycles on the VPS, 2026-12-07/08
CYCLES_PER_DAY = 96                                                         # one cycle per 15 minutes
ROWS_PER_CYCLE_ALL, ROWS_PER_CYCLE_N1 = 77_322, 2_252                       # POLL_STATS rows / in_scope
SPEED_EVS_PER_NODE = 3_564                                                  # S2, unthrottled level, 4 vCPU node (lower bound)
NORM_ROWS_S_LOW = N1_ROWS / 9_454                                          # VPS 4 vCPU, whole N1, 16 threads, 4 GB driver: 9,454 s (batch_run_times.csv, attempt 3)
NORM_ROWS_S_HIGH = N1_ROWS / 4_796                                          # laptop, whole N1: 4,796 s (batch_run_times.csv; cores not recorded)
VIEWS_ROWS_S_HIGH = N1_ROWS / 423                                           # laptop, all N1 views: 423 s (batch_run_times.csv)
VIEWS_ROWS_S_LOW = 1_025_421 / 97.1                                         # S11, VPS, one month (includes fixed start-up)
R2_PER_GB_MONTH, R2_CLASS_A_PER_M, R2_CLASS_B_PER_M = 0.015, 4.50, 0.36   # Cloudflare R2 Standard, checked 2026-12-08
R2_FREE_GB, R2_FREE_A_M, R2_FREE_B_M = 10, 1, 10                            # monthly free tier

NN_BYTES_PER_OBJECT = 150                                                   # HDFS NameNode heap per namespace object (file inode or block), Cloudera HDFS docs, checked 2026-12-08
N1_CURATED_OBJECTS, N1_VIEWS_OBJECTS = 314, 374                             # R2 listing 2026-12-08

# ---- ASSUMPTIONS (change here, the table follows) ---------------------------------------------------------------
UTILISATION = 0.6            # plan: do not plan to run nodes hotter than this
SPARE = 1                    # N+1
NODE_USD_MONTH = 220_000 / 25_300   # a 4 vCPU / 8 GB VPS at 220,000 VND/month (a reference plan, not what is paid), 25,300 VND/USD
REPROCESS_HOURS = 4          # target time to rebuild batch layers
BYTES_PER_EVENT_LANDING = N1_LANDING_B / N1_ROWS
BYTES_PER_EVENT_CURATED = N1_CURATED_B / N1_ROWS
BYTES_PER_EVENT_VIEWS = N1_VIEWS_B / N1_ROWS

rows = []


def add(scenario, quantity, low, high, unit, basis):
    rows.append({"scenario": scenario, "quantity": quantity, "low": round(low, 3), "high": round(high, 3),
                 "unit": unit, "basis": basis})


def nodes(load, per_node):
    return math.ceil(load / per_node / UTILISATION) + SPARE


# ---- (a) the whole Asia-20 archive -----------------------------------------------------------------------------
A = "A: whole Asia-20 archive"
asia_rows = N1_ROWS * ASIA_GZ_B / N1_LANDING_B   # ASSUMPTION: rows scale with gzip bytes, as in N1
add(A, "rows", asia_rows, asia_rows, "rows", "N1 rows x (Asia gz bytes / N1 gz bytes); ASSUMPTION same bytes per row")
for name, rate in (("normalize", (NORM_ROWS_S_LOW, NORM_ROWS_S_HIGH)), ("views", (VIEWS_ROWS_S_LOW, VIEWS_ROWS_S_HIGH))):
    hours = tuple(asia_rows / r / 3600 for r in rate)
    add(A, f"{name} time on ONE 4 vCPU node", hours[1], hours[0], "hours", f"{name} rows/s: low=VPS full N1 (4 vCPU), high=laptop full N1")
    add(A, f"{name} nodes for {REPROCESS_HOURS} h rebuild", nodes(asia_rows, rate[1] * REPROCESS_HOURS * 3600),
        nodes(asia_rows, rate[0] * REPROCESS_HOURS * 3600), "nodes", f"ceil(load/capacity/{UTILISATION}) + {SPARE}")
gb_land, gb_cur, gb_views = (asia_rows * b / 1e9 for b in (BYTES_PER_EVENT_LANDING, BYTES_PER_EVENT_CURATED, BYTES_PER_EVENT_VIEWS))
add(A, "storage landing+curated+views, one copy", gb_land + gb_cur + gb_views, 1.5 * (gb_land + gb_cur + gb_views), "GB",
    "bytes per row from N1 (landing 11.3, curated 4.7, views 4.1); high = compression 1.5x worse")
add(A, "storage with RF 3 on self-hosted object storage", 3 * (gb_land + gb_cur + gb_views), 3 * 1.5 * (gb_land + gb_cur + gb_views),
    "GB", "R2 itself needs no RF; this is the self-hosted case (replication 3)")
base_gb = gb_land + gb_cur + gb_views
add(A, "R2 storage cost per month", max(0, base_gb - R2_FREE_GB) * R2_PER_GB_MONTH,
    max(0, 1.5 * base_gb - R2_FREE_GB) * R2_PER_GB_MONTH, "USD/month", "Standard $0.015/GB-month, first 10 GB free")
puts_m, gets_m = ASIA_FILES / 1e6, ASIA_FILES / 1e6
add(A, "R2 request cost, one full ingest (PUT) + one full read (GET)",
    max(0, puts_m - R2_FREE_A_M) * R2_CLASS_A_PER_M + max(0, gets_m - R2_FREE_B_M) * R2_CLASS_B_PER_M,
    max(0, puts_m - R2_FREE_A_M) * R2_CLASS_A_PER_M + max(0, 3 * gets_m - R2_FREE_B_M) * R2_CLASS_B_PER_M, "USD",
    "Class A $4.50/M, Class B $0.36/M, free 1M / 10M a month; high = three full reads in a month")

# ---- (b) real-time, whole world ----------------------------------------------------------------------------------
B = "B: real-time, whole world"
world_factor = ROWS_PER_CYCLE_ALL / ROWS_PER_CYCLE_N1   # ASSUMPTION: the in-scope sensors update as often as the rest
n1_events_day = LIVE_DELIVERED_PER_CYCLE * CYCLES_PER_DAY
world_events_day = n1_events_day * world_factor
add(B, "events per day, N1 measured", n1_events_day, n1_events_day, "events/day", "mean new records per 15-minute cycle x 96 (includes a 2 h API outage)")
add(B, "events per day, whole world", world_events_day, 2 * world_events_day, "events/day", "x (all rows / in-scope rows in a cycle); high = load x2")
add(B, "mean events per second", world_events_day / 86400, 2 * world_events_day / 86400, "events/s", "")
add(B, "speed-layer nodes", nodes(2 * world_events_day / 86400 * 10, SPEED_EVS_PER_NODE), nodes(2 * world_events_day / 86400 * 10, SPEED_EVS_PER_NODE),
    "nodes", "peak = 10x mean, load x2; the one node of the current design is enough, N+1 adds the spare")
add(B, "landing growth", world_events_day * BYTES_PER_EVENT_LANDING / 1e9 * 30, 2 * world_events_day * BYTES_PER_EVENT_LANDING / 1e9 * 30,
    "GB/month", "raw sink bytes per event taken from N1 landing; low = measured load, high = load x2")
add(B, "polling API requests per cycle", 84, 84, "requests", "the poller already reads all rows (77k) and filters on the client; cost does not grow with scope")
add(B, "shortest possible poll cycle at 50 requests/minute", 84 / 50, 84 / 50, "minutes", "the API rate limit, not compute, bounds freshness")

# ---- (c) dense low-cost network, pushed to Kafka ---------------------------------------------------------------------
C = "C: 1 million sensors, one reading per minute"
sensors, per_min = 1_000_000, 1
eps = sensors * per_min / 60
add(C, "events per second", eps, eps, "events/s", "1,000,000 sensors / 60 s; needs a push ingest, the API cannot deliver this")
add(C, "speed-layer nodes", nodes(eps, SPEED_EVS_PER_NODE), nodes(eps, SPEED_EVS_PER_NODE), "nodes",
    "capacity 3,564 events/s per node is a lower bound, so this is an upper bound; Kafka brokers extra (see report)")
add(C, "events per day", eps * 86400, eps * 86400, "events/day", "")
day_gb = eps * 86400 * (BYTES_PER_EVENT_LANDING + BYTES_PER_EVENT_CURATED) / 1e9
add(C, "landing + curated per day", day_gb, 1.5 * day_gb, "GB/day", "bytes per event from N1; high = compression 1.5x worse")
add(C, "R2 storage cost after one year of retention", day_gb * 365 * R2_PER_GB_MONTH, 1.5 * day_gb * 365 * R2_PER_GB_MONTH,
    "USD/month", "storage only; excludes request cost")

# ---- (H) what HDFS would hold in NameNode memory for the same files (paper comparison, answers "why not HDFS") ------
H = "H: HDFS NameNode heap (paper)"
for label, files in (("N1 landing, 505,614 small files", N1_FILES), ("Asia-20 landing, 5.33 M small files", ASIA_FILES)):
    obj = 2 * files   # a file smaller than one block = 1 inode + 1 block
    add(H, f"NameNode heap, {label}", obj * NN_BYTES_PER_OBJECT / 1e6, obj * NN_BYTES_PER_OBJECT / 1e6, "MB",
        f"2 objects per file x {NN_BYTES_PER_OBJECT} B; ASSUMES each file is smaller than one 128 MB block")
cur = 2 * (N1_CURATED_OBJECTS + N1_VIEWS_OBJECTS)
add(H, "NameNode heap, N1 curated + views after compaction (688 files)", cur * NN_BYTES_PER_OBJECT / 1e6,
    cur * NN_BYTES_PER_OBJECT / 1e6, "MB", "same rule; every file smaller than one block")
add(H, "raw bytes on disk for N1 landing with HDFS replication 3", 3 * N1_LANDING_B / 1e6, 3 * N1_LANDING_B / 1e6, "MB",
    "replication 3 (slide 3.3); R2 does not charge or expose copies")

# ---- cost of the nodes and sensitivity ---------------------------------------------------------------------------------
for sc, n in ((B, 1 + SPARE), (C, nodes(eps, SPEED_EVS_PER_NODE))):
    add(sc, "node cost per month at the assumed price", n * NODE_USD_MONTH, n * NODE_USD_MONTH, "USD/month",
        f"{n} nodes x ${NODE_USD_MONTH:.2f} ASSUMED; price +-50 % gives {0.5*n*NODE_USD_MONTH:.1f} to {1.5*n*NODE_USD_MONTH:.1f}")

if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['scenario'][:2]} {r['quantity']:<62} {r['low']:>16,.2f} .. {r['high']:>16,.2f} {r['unit']}")
