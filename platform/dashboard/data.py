"""Serving layer data access: batch views (Parquet in the S3 store) + speed view (Redis), merged.

D1 merge     one row per station and parameter: the newer of the speed view's newest hour and the batch
             hourly view's newest hour (a replay of old data must not hide newer batch values); batch only
             when Redis does not answer (degraded mode, S9)
D2 freshness each row says where its value comes from (`speed` | `batch`) and how old it is
D4 units     stations report NO2, O3, CO and SO2 in different units, so every value is shown with its own: the unit
             of the station's newest batch hour. Checked on the live messages of 2026-12-29: the same unit for every
             station and pollutant, except CO, NO2 and SO2 in India, which the page does not show (ui.PM25_ONLY)
D3 no Redis  any Redis error -> degraded, never an exception on the page; the traceback goes to the log
D5 24 hours  min, max, count and the hourly series cover the 24 h ending with a station's newest hour and come
             from the same source as the value shown (the speed view keeps its hours for 48 h only). Batch values:
             only for stations whose newest hour is in the batch's last two months, and only when the copy of the
             views has the hourly view
"""
import logging
import os
from datetime import datetime, timezone

import pandas as pd

log = logging.getLogger(__name__)
CURATED_BUCKET = os.environ.get("CURATED_BUCKET") or "curated"
REDIS_URL = os.environ.get("REDIS_URL") or "redis://redis:6379/0"


def s3():
    from pyarrow import fs
    endpoint = os.environ.get("S3_ENDPOINT")
    if not endpoint:
        raise RuntimeError("S3_ENDPOINT not set: run with --env-file .env.r2")
    return fs.S3FileSystem(access_key=os.environ.get("S3_ACCESS_KEY"), secret_key=os.environ.get("S3_SECRET_KEY"),
                           endpoint_override=endpoint.split("://", 1)[1], scheme=endpoint.split("://", 1)[0],
                           region=os.environ.get("S3_REGION") or "us-east-1")


def read_view(name: str, columns=None, filter=None) -> pd.DataFrame:
    import pyarrow.dataset as ds
    d = ds.dataset(f"{CURATED_BUCKET}/views/{name}", filesystem=s3(), format="parquet", partitioning="hive")
    return d.to_table(columns=columns, filter=filter).to_pandas()


def speed_latest(client, parameter: str) -> pd.DataFrame:
    """aq:latest:<station>:<parameter> -> rows; raises on a Redis error (caller decides: D3)."""
    keys = [k for k in client.smembers("aq:stations") if k.endswith(f":{parameter}")]
    p = client.pipeline(transaction=False)
    for k in keys:
        p.hgetall(f"aq:latest:{k}")
    rows = []
    for k, f in zip(keys, p.execute()):
        if f:
            rows.append({"station_id": int(k.split(":")[0]), "hour": int(f["hour"]), "value_1h": float(f["value_1h"]),
                         "mean_24h": float(f["mean_24h"]), "hours_24h": int(f["hours_24h"])})
    return pd.DataFrame(rows, columns=["station_id", "hour", "value_1h", "mean_24h", "hours_24h"])


def speed_hours(client, station_ids, parameter: str) -> pd.DataFrame:
    """aq:hours:* and aq:h:* -> station_id, hour (UTC), value = mean of the sensors' means (as speed.py K5)."""
    keys = [f"{s}:{parameter}" for s in station_ids]
    p = client.pipeline(transaction=False)
    for k in keys:
        p.zrange(f"aq:hours:{k}", -24, -1)
    wanted = [(k, int(h)) for k, hours in zip(keys, p.execute()) for h in hours]
    q = client.pipeline(transaction=False)
    for k, h in wanted:
        q.hgetall(f"aq:h:{k}:{h}")
    rows = []
    for (k, h), fields in zip(wanted, q.execute()):
        means = [float(total) / int(n) for total, n, _ in (v.split(",") for v in fields.values()) if int(n) > 0]
        if means:  # an expired hour has no fields
            rows.append((int(k.split(":")[0]), h, sum(means) / len(means)))
    out = pd.DataFrame(rows, columns=["station_id", "hour", "value"])
    out["hour"] = pd.to_datetime(out["hour"], unit="s", utc=True)
    return out


def batch_hours(last: pd.DataFrame, scope) -> pd.DataFrame:
    """D5 for batch values. last: station_id, units, hour_start = newest batch row per station; scope: the dataset
    filter of the parameter. -> station_id, hour, value of the 24 h ending with that row. Stations that stopped
    before the batch's last two months are left out: reaching them means reading years of the hourly view (V12).
    No rows when the copy of the views has no hourly view."""
    import pyarrow.compute as pc
    empty = pd.DataFrame(columns=["station_id", "hour", "value"])
    if last.empty:
        return empty
    since = last.hour_start.max().replace(day=1, hour=0) - pd.offsets.MonthBegin(1)
    recent = last[last.hour_start >= since].set_index("station_id")
    start = recent.hour_start - pd.Timedelta(hours=23)
    months = None
    for y, m in sorted({(t.year, t.month) for t in [*start, *recent.hour_start]}):
        c = (pc.field("year") == y) & (pc.field("month") == m)
        months = c if months is None else months | c
    try:
        h = read_view("hourly", ["station_id", "units", "hour_start", "value"],
                      months & scope & pc.field("station_id").isin(recent.index.tolist()))
    except Exception:
        log.warning("hourly view unavailable: no 24 h figures for batch values", exc_info=True)
        return empty
    h = h[(h.hour_start >= h.station_id.map(start)) & (h.hour_start <= h.station_id.map(recent.hour_start))
          & (h.units == h.station_id.map(recent.units))]
    h = h.drop_duplicates(["station_id", "hour_start"]).rename(columns={"hour_start": "hour"})
    return h[["station_id", "hour", "value"]]


def last_24h(hours: pd.DataFrame) -> pd.DataFrame:
    """D5. station_id, hour, value -> one row per station."""
    if hours.empty:
        return pd.DataFrame(columns=["station_id", "mean_24h", "min_24h", "max_24h", "hours_24h", "last_24h"])
    h = hours.sort_values(["station_id", "hour"])
    h = h[h["hour"] > h.groupby("station_id")["hour"].transform("max") - pd.Timedelta(hours=24)]
    return h.groupby("station_id", as_index=False).agg(
        mean_24h=("value", "mean"), min_24h=("value", "min"), max_24h=("value", "max"), hours_24h=("value", "size"),
        last_24h=("value", list))


def add_24h(table: pd.DataFrame, speed: pd.DataFrame, batch: pd.DataFrame) -> pd.DataFrame:
    """D5. table: merge(); speed, batch: last_24h() of each source. The speed view's own mean and count stay."""
    window = pd.concat([speed.assign(source="speed"), batch.assign(source="batch")], ignore_index=True)
    out = table.merge(window, on=["station_id", "source"], how="left", suffixes=("", "_window"))
    for c in ("mean_24h", "hours_24h"):
        out[c] = out[c].astype(float).fillna(out.pop(f"{c}_window").astype(float))
    return out


def merge(stations: pd.DataFrame, speed: pd.DataFrame | None, batch_last: pd.DataFrame,
          now: datetime | None = None) -> pd.DataFrame:
    """D1, D2. stations: station_id, name, lat, lon, country. speed: speed_latest() or None (degraded).
    batch_last: station_id, hour_start (UTC), value, units = newest batch hour per station."""
    now = now or datetime.now(timezone.utc)
    b = batch_last.rename(columns={"value": "value_1h"}).assign(source="batch")
    b["hour"] = pd.to_datetime(b["hour_start"], utc=True)
    b = b[["station_id", "hour", "value_1h", "source"]]
    if speed is not None and len(speed):
        s = speed.assign(source="speed", hour=pd.to_datetime(speed["hour"], unit="s", utc=True))
        s = s[["station_id", "hour", "value_1h", "mean_24h", "hours_24h", "source"]]
        rows = pd.concat([s, b], ignore_index=True)
        # newest hour wins; on a tie the speed row (it carries mean_24h)
        rows = (rows.assign(_rank=(rows.source == "speed").astype(int))
                    .sort_values(["station_id", "hour", "_rank"]).groupby("station_id").tail(1).drop(columns="_rank"))
    else:
        rows = b.assign(mean_24h=float("nan"), hours_24h=float("nan"))
    out = stations.merge(rows, on="station_id", how="inner")
    out["units"] = out.station_id.map(batch_last.set_index("station_id")["units"]).astype(object).fillna("")  # D4
    out["age_h"] = ((now - out["hour"]).dt.total_seconds() / 3600).round(1)
    return out.sort_values(["source", "value_1h"], ascending=[False, False]).reset_index(drop=True)


def redis_client():
    import redis
    return redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)


def try_speed(parameter: str) -> tuple[pd.DataFrame | None, str | None]:
    """D3: (rows, None) or (None, reason)."""
    try:
        return speed_latest(redis_client(), parameter), None
    except Exception as e:  # any Redis or network error means degraded mode
        log.warning("speed view unavailable", exc_info=True)
        return None, type(e).__name__


def try_speed_hours(station_ids, parameter: str) -> pd.DataFrame:
    """D3 again: no rows when Redis does not answer."""
    try:
        return speed_hours(redis_client(), station_ids, parameter)
    except Exception:
        return pd.DataFrame(columns=["station_id", "hour", "value"])


def hanoi_alerts(client, prefix: str = "aq", limit: int = 20) -> pd.DataFrame:
    """Hanoi pollution-episode alerts raised by the speed layer (S8), newest first; raises on a Redis error."""
    import json
    rows = []
    for line in client.lrange(f"{prefix}:alerts", 0, limit - 1):
        a = json.loads(line)
        rows.append({"episode_start_utc": pd.to_datetime(a["start"], unit="s", utc=True),
                     "raised_at_hour_utc": pd.to_datetime(a["hour"], unit="s", utc=True),
                     "mean_24h": a["mean_24h"], "threshold": a["threshold"]})
    return pd.DataFrame(rows, columns=["episode_start_utc", "raised_at_hour_utc", "mean_24h", "threshold"])


def try_alerts() -> tuple[pd.DataFrame | None, str | None]:
    """D3 again: (rows, None) or (None, reason)."""
    try:
        return hanoi_alerts(redis_client()), None
    except Exception as e:
        log.warning("alerts unavailable", exc_info=True)
        return None, type(e).__name__
