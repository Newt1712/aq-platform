"""Batch layer, step 1: landing (raw OpenAQ csv.gz, immutable) -> curated (clean Parquet).

Reads   <landing>/locationid=*/year=*/month=*/*.csv.gz   OpenAQ archive layout, one file per location and
                                                           local day; year/month come from the path
        <catalog>   OpenAQ v3 /locations JSON, {country code: [location, ...]}
Writes  <curated>/country=*/year=*/month=*/part-*.parquet  one row = sensor x timestamp

Rules (row counts per rule are printed as one JSON line starting with NORMALIZE_STATS)
  N1 timestamp   `datetime` (local time with offset) -> ts_utc; rows without sensor or time are dropped
  N2 units       one spelling per unit: the archive writes µg/m³ with broken bytes (U+FFFD)
  N3 country     from the catalog by station_id = the folder's locationid (the id the files were fetched
                 by); a folder not in the catalog -> "unknown" (kept, counted). Not by the CSV's own
                 location_id: in N1, 16 TH folders hold 78 other location_ids (87,393 rows, 2021-2023,
                 names ending "-36xxxx"), none of them in the catalog
  N6 station     station_id is kept as a column: the station a row belongs to. location_id stays as the
                 archive wrote it; rows where the two differ are counted
  N4 duplicates  one row per (sensors_id, ts_utc): the archive and the live API both repeat records.
                 The kept row is chosen by a total order, so a rerun keeps the same row
  N5 qc_flag     missing / sentinel (value <= -50, e.g. -999, or exactly 9999: the Korean network's error code
                 for every pollutant, ppm included) / negative / ok. Nothing else is dropped: deeper QC belongs
                 to the consumers of curated

Idempotent: partitions follow the landing files, and only the partitions present in this run are replaced.
On S3 this is the S3A "partitioned" staging committer with conflict-mode=replace: files are uploaded as
multipart uploads completed at job commit, no rename (a rename on S3 is copy + delete). Spark's own dynamic
partition overwrite cannot be used there: the default S3A committer (magic, Hadoop 3.5) rejects it.
Rerunning on the same landing gives the same rows; --verify prints a checksum per partition.

--countries reads only the folders of the stations the catalog places in those countries, so one country can be
normalized (or redone) without listing or touching the others. Folders outside the catalog ("unknown") are only
seen by a run without --countries. N4 works within one run: a record repeated in two months is kept twice if the
months are normalized in separate runs.

Usage: spark-submit normalize.py [--landing URI] [--catalog URI] [--curated URI] [--countries IN,KR] [--months 2024-01,...] [--verify]
Storage is an S3 API through S3A (the platform uses Cloudflare R2); S3_ENDPOINT (required), S3_REGION,
LANDING_BUCKET, CURATED_BUCKET, AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY set it. --landing and --curated
take any Hadoop URI.
"""
import argparse
import json
import os

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, LongType, StringType, StructField, StructType

LANDING_BUCKET = os.environ.get("LANDING_BUCKET") or "landing"
CURATED_BUCKET = os.environ.get("CURATED_BUCKET") or "curated"
LANDING = f"s3a://{LANDING_BUCKET}/openaq/"
CATALOG = f"s3a://{LANDING_BUCKET}/openaq_meta/locations_asia.json"
CURATED = f"s3a://{CURATED_BUCKET}/openaq/"

SENTINEL_MAX = -50.0
SENTINEL_CODES = (9999.0,)
PARTITIONS = ["country", "year", "month"]
KEY = ["sensors_id", "ts_utc"]
CSV_SCHEMA = StructType([
    StructField("location_id", LongType()), StructField("sensors_id", LongType()),
    StructField("location", StringType()), StructField("datetime", StringType()),
    StructField("lat", DoubleType()), StructField("lon", DoubleType()),
    StructField("parameter", StringType()), StructField("units", StringType()),
    StructField("value", DoubleType()),
])
COLUMNS = ["station_id", "location_id", "sensors_id", "location", "lat", "lon", "parameter", "units", "value",
           "ts_utc", "datetime_local", "qc_flag", "country", "year", "month"]


def s3a_settings(env) -> dict[str, str]:
    """Where the S3 store is. TLS follows the endpoint's scheme. A stalled request fails and is retried
    within minutes (Hadoop defaults: 200 s socket timeout, 5 attempts). Input stream "classic": with the
    default here ("analytics", Hadoop 3.5) every opened file leaves its statistics on the heap (3,675 of
    3,675 after one read of KH; 505,614 files filled a 6 GB driver), "classic" leaves 0.
    AQP_CLUSTER=1 (several machines): the staging committer hands each task's commit data to the driver through
    the cluster file system; with the local default each executor wrote it to its own disk, the driver found
    "No pending uploads to commit" and the job ended without error and without a single file in curated
    (found 2026-12-07 on the container cluster). Setting the default file system to the bucket shares it."""
    endpoint = env.get("S3_ENDPOINT")
    if not endpoint:
        raise SystemExit("S3_ENDPOINT not set: run with --env-file .env.r2")
    shared = ({"spark.hadoop.fs.defaultFS": f"s3a://{CURATED_BUCKET}"} if env.get("AQP_CLUSTER") else {})
    return {**shared, "spark.hadoop.fs.s3a.endpoint": endpoint,
            "spark.hadoop.fs.s3a.connection.ssl.enabled": str(endpoint.startswith("https://")).lower(),
            "spark.hadoop.fs.s3a.endpoint.region": env.get("S3_REGION") or "us-east-1",
            "spark.hadoop.fs.s3a.connection.timeout": "60s",
            "spark.hadoop.fs.s3a.connection.request.timeout": "120s",
            "spark.hadoop.fs.s3a.attempts.maximum": "3",
            "spark.hadoop.fs.s3a.input.stream.type": "classic"}


def session(app: str) -> SparkSession:
    builder = SparkSession.builder.appName(app)
    for name, value in s3a_settings(os.environ).items():
        builder = builder.config(name, value)
    return (builder
            .config("spark.hadoop.fs.s3a.path.style.access", "true")
            .config("spark.hadoop.fs.s3a.aws.credentials.provider",
                    "software.amazon.awssdk.auth.credentials.EnvironmentVariableCredentialsProvider")
            .config("spark.hadoop.fs.s3a.committer.name", "partitioned")
            .config("spark.hadoop.fs.s3a.committer.staging.conflict-mode", "replace")
            .config("spark.sql.sources.commitProtocolClass",
                    "org.apache.spark.internal.io.cloud.PathOutputCommitProtocol")
            .config("spark.sql.parquet.output.committer.class",
                    "org.apache.spark.internal.io.cloud.BindingParquetOutputCommitter")
            .config("spark.sql.sources.partitionOverwriteMode", "dynamic")  # non-S3 targets (tests)
            .config("spark.sql.session.timeZone", "UTC")
            .config("spark.sql.shuffle.partitions", "16")
            .getOrCreate())


def station_folders(spark: SparkSession, landing: str, catalog: DataFrame, countries: list[str]) -> list[str]:
    """The landing folders locationid=<id> of the stations in `countries` (a catalog station may have no folder)."""
    ids = {r.station_id for r in catalog.where(F.col("country").isin(countries)).collect()}
    path = spark.sparkContext._jvm.org.apache.hadoop.fs.Path(landing)
    entries = path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration()).listStatus(path)
    names = [e.getPath().getName() for e in entries]
    found = [n for n in names if n.startswith("locationid=") and int(n.split("=")[1]) in ids]
    if not found:
        raise SystemExit(f"no landing folder for countries {countries}")
    return [f"{landing.rstrip('/')}/{n}/" for n in sorted(found)]


def read_landing(spark: SparkSession, landing: str, months: list[str] | None = None,
                 folders: list[str] | None = None) -> DataFrame:
    """Raw rows + station_id/year/month of the file they came from (partition discovery on the path).
    folders: read only these station folders (default: all of landing)."""
    raw = (spark.read.option("header", "true").option("basePath", landing).schema(CSV_SCHEMA)
           .csv(folders or landing))
    return (only_months(raw, months)
            .withColumn("station_id", F.col("locationid").cast("long")).drop("locationid"))


def only_months(df: DataFrame, months: list[str] | None) -> DataFrame:
    """Keep partitions year/month in `months` ("YYYY-MM"); None keeps everything."""
    if not months:
        return df
    cond = F.lit(False)
    for m in months:
        y, mm = (int(x) for x in m.split("-"))
        cond = cond | ((F.col("year") == y) & (F.col("month") == mm))
    return df.where(cond)


def read_catalog(spark: SparkSession, path: str) -> DataFrame:
    """station_id (an API location id) -> country from the API's /locations dump (small: parsed on the
    driver)."""
    text = spark.sparkContext.wholeTextFiles(path).first()[1]
    rows = [(int(loc["id"]), (loc.get("country") or {}).get("code") or code)
            for code, locs in json.loads(text).items() for loc in locs]
    return spark.createDataFrame(rows, "station_id long, country string").dropDuplicates(["station_id"])


def parse(raw: DataFrame, catalog: DataFrame) -> DataFrame:
    """N1-N3 and N5. Rows dropped by N1 are those that cannot be keyed."""
    return label(raw, catalog).where("_keyed").drop("_keyed")


def label(raw: DataFrame, catalog: DataFrame) -> DataFrame:
    """Every raw row with the N1-N3, N5 columns; `_keyed` = passes N1 (so counts need one read only)."""
    units = (F.when(F.col("units").rlike("^\\W?g/m\\W?$"), F.lit("µg/m³"))
              .otherwise(F.lower(F.trim("units"))))
    value = F.col("value")
    qc = (F.when(value.isNull(), "missing").when((value <= SENTINEL_MAX) | value.isin(*SENTINEL_CODES), "sentinel")
           .when(value < 0, "negative").otherwise("ok"))
    return (raw.withColumn("ts_utc", F.try_to_timestamp("datetime"))  # ANSI: a bad value must not kill the job
               .withColumn("_keyed", F.col("sensors_id").isNotNull() & F.col("ts_utc").isNotNull())
               .withColumnRenamed("datetime", "datetime_local")
               .withColumn("units", units)
               .withColumn("parameter", F.lower(F.trim("parameter")))
               .withColumn("qc_flag", qc)
               .join(F.broadcast(catalog), "station_id", "left")
               .withColumn("country", F.coalesce("country", F.lit("unknown"))))


def dedupe(df: DataFrame) -> DataFrame:
    """N4: keep one row per key. Total order (valid value first, then every column) -> deterministic."""
    order = [F.col("value").desc_nulls_last(), *(F.col(c).asc_nulls_last() for c in
             ("station_id", "location_id", "location", "lat", "lon", "parameter", "units", "datetime_local", "year", "month"))]
    w = Window.partitionBy(*KEY).orderBy(*order)
    return df.withColumn("_rn", F.row_number().over(w)).where("_rn = 1").drop("_rn")


def normalize(raw: DataFrame, catalog: DataFrame) -> DataFrame:
    return dedupe(parse(raw, catalog)).select(COLUMNS)


def write(df: DataFrame, curated: str) -> None:
    """One file per partition, rows sorted. Replaces only the partitions in `df` (see module docstring:
    on s3a the committer replaces them, so the mode is append; elsewhere Spark's dynamic overwrite)."""
    w = (df.repartition(*PARTITIONS).sortWithinPartitions(*PARTITIONS, "station_id", "sensors_id", "ts_utc")
           .write.partitionBy(*PARTITIONS))
    w.mode("append" if curated.startswith("s3a://") else "overwrite").parquet(curated)


def checksums(df: DataFrame) -> dict[str, dict]:
    """Per partition: rows, distinct keys, order-independent checksum of every column."""
    h = F.xxhash64(*[F.col(c) for c in COLUMNS if c not in PARTITIONS])
    g = (df.groupBy(*PARTITIONS)
           .agg(F.count("*").alias("rows"), F.count_distinct(*KEY).alias("keys"),
                F.sum(h.cast("decimal(38,0)")).cast("string").alias("checksum"))
           .orderBy(*PARTITIONS).collect())
    return {f"{r.country}/{r.year}-{r.month:02d}": {"rows": r.rows, "keys": r.keys, "checksum": r.checksum}
            for r in g}


def run(spark: SparkSession, landing: str, catalog_path: str, curated: str,
        months: list[str] | None, verify: bool, countries: list[str] | None = None) -> dict:
    catalog = read_catalog(spark, catalog_path)
    folders = station_folders(spark, landing, catalog, countries) if countries else None
    labelled = label(read_landing(spark, landing, months, folders), catalog).persist()
    keyed = F.col("_keyed")
    flags = ("missing", "sentinel", "negative", "ok")
    c = labelled.groupBy().agg(  # one pass over landing; the rest reads the cache
        F.count("*").alias("rows_in"), F.sum(keyed.cast("int")).alias("keyed"),
        F.count_distinct(F.when(keyed, F.struct(*KEY))).alias("keys"),
        F.sum((keyed & (F.col("country") == "unknown")).cast("int")).alias("unknown"),
        F.sum((keyed & ~F.col("location_id").eqNullSafe(F.col("station_id"))).cast("int")).alias("moved"),
        *[F.sum((keyed & (F.col("qc_flag") == q)).cast("int")).alias(q) for q in flags],
    ).first()
    keyed_n = c["keyed"] or 0
    stats = {"rows_in": c["rows_in"], "N1_unkeyed": c["rows_in"] - keyed_n,
             "N3_unknown_country": c["unknown"] or 0, "N4_duplicates": keyed_n - c["keys"],
             "rows_out": c["keys"], "N6_location_id_not_station": c["moved"] or 0,
             "N5_qc_flag_before_dedupe": {q: c[q] or 0 for q in flags}}
    write(dedupe(labelled.where("_keyed").drop("_keyed")).select(COLUMNS), curated)
    labelled.unpersist()
    if verify:
        back = only_months(spark.read.parquet(curated), months)
        parts = checksums(back.where(F.col("country").isin(countries)) if countries else back)
        stats["partitions"] = parts
        rows = sum(p["rows"] for p in parts.values())
        assert rows == stats["rows_out"], f"curated has {rows} rows, expected {stats['rows_out']}"
        dup = {k: p for k, p in parts.items() if p["rows"] != p["keys"]}
        assert not dup, f"duplicate keys in {sorted(dup)}"
    return stats


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--landing", default=LANDING)
    p.add_argument("--catalog", default=CATALOG)
    p.add_argument("--curated", default=CURATED)
    p.add_argument("--months", help="only these landing months, e.g. 2024-01,2024-02 (default: all)")
    p.add_argument("--countries", help="only stations of these countries, e.g. IN,KR (default: all of landing)")
    p.add_argument("--verify", action="store_true", help="read back: row count, no duplicate keys, checksums")
    a = p.parse_args()
    spark = session("aq-normalize")
    spark.sparkContext.setLogLevel("WARN")
    stats = run(spark, a.landing, a.catalog, a.curated, a.months.split(",") if a.months else None, a.verify,
                a.countries.split(",") if a.countries else None)
    print("NORMALIZE_STATS " + json.dumps(stats, ensure_ascii=False))
    spark.stop()


if __name__ == "__main__":
    main()
