"""Serving layer data access: batch views (Parquet in the S3 store) + speed view (Redis), merged.

D1 merge     one row per station and parameter: the newer of the speed view's newest hour and the batch
             hourly view's newest hour (a replay of old data must not hide newer batch values); batch only
             when Redis does not answer (degraded mode, S9)
D2 freshness each row says where its value comes from (`speed` | `batch`) and how old it is
D4 units     stations report NO2, O3, CO and SO2 in different units, so every value is shown with its own: the unit
             of the station's newest batch hour. Checked on the live messages of 2026-12-29: the same unit for every
             station and pollutant, except CO, NO2 and SO2 in India, which the page does not show (ui.PM25_ONLY)
D3 no Redis  any Redis error -> degraded, never an exception on the page; the traceback goes to the log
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
        s = s[["station_id", "hour", "value_1h", "mean_24h", "source"]]
        rows = pd.concat([s, b], ignore_index=True)
        # newest hour wins; on a tie the speed row (it carries mean_24h)
        rows = (rows.assign(_rank=(rows.source == "speed").astype(int))
                    .sort_values(["station_id", "hour", "_rank"]).groupby("station_id").tail(1).drop(columns="_rank"))
    else:
        rows = b.assign(mean_24h=float("nan"))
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
