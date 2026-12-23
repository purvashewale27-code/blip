"""Stage 2 (BIG DATA): turn parsed events into the tables the other subjects need.

  ssh_hourly      one row per hour           -> Testing of Hypothesis
  incidents       brute-force incidents      -> ISM and dashboard
  ssh_ip_hour     one row per IP per hour    -> Isolation Forest on real data
  dns_features    one row per DNS query      -> labelled ML evaluation
"""
from pyspark.sql import Window
from pyspark.sql import functions as F

from common import PARQUET, get_spark, save_json

# Rule R1: 5 failed logins from one IP inside 10 minutes. These are the default
# values of fail2ban (maxretry = 5, findtime = 10m), a widely used SSH blocker.
MAX_RETRY, WINDOW = 5, "10 minutes"
HIGH_RATE = 100         # attempts in one 10-minute window: clearly automated
JOIN_GAP_SEC = 3600     # quiet for more than 1 hour -> a new incident


def hourly_counts(ssh):
    failed = F.when(F.col("category") == "failed_password", F.col("repeat"))
    return ssh.groupBy(F.date_trunc("hour", "ts").alias("hour")).agg(
        F.count("*").alias("lines"),
        F.coalesce(F.sum(failed), F.lit(0)).alias("failed"),
        F.sum((F.col("category") == "accepted_login").cast("int")).alias("accepted"),
        F.countDistinct("src_ip").alias("source_ips"),
    ).orderBy("hour")


def find_incidents(ssh):
    failed = ssh.where("category = 'failed_password'")
    windows = (
        failed.groupBy("src_ip", F.window("ts", WINDOW).alias("w"))
        .agg(F.sum("repeat").alias("attempts"), F.collect_set("user").alias("users"),
             F.min("ts").alias("first"), F.max("ts").alias("last"))
        .where(F.col("attempts") >= MAX_RETRY)
    )
    # Join neighbouring suspicious windows of the same IP into one incident.
    by_ip = Window.partitionBy("src_ip").orderBy("first")
    gap = F.col("first").cast("long") - F.lag("last").over(by_ip).cast("long")
    incidents = (
        windows.withColumn("is_new", F.when(gap.isNull() | (gap > JOIN_GAP_SEC), 1).otherwise(0))
        .withColumn("number", F.sum("is_new").over(by_ip))
        .groupBy("src_ip", "number")
        .agg(F.min("first").alias("start"), F.max("last").alias("end"),
             F.sum("attempts").alias("attempts"), F.max("attempts").alias("peak_10min"),
             F.size(F.array_distinct(F.flatten(F.collect_list("users")))).alias("usernames"))
    )
    # Rule R2: a successful login from the same IP during the incident or up to 1 hour later.
    logins = ssh.where("category = 'accepted_login'").select(
        F.col("src_ip").alias("ok_ip"), F.col("ts").alias("ok_ts"), F.col("user").alias("ok_user"))
    return (
        incidents.join(logins, (F.col("src_ip") == F.col("ok_ip")) & (F.col("ok_ts") >= F.col("start"))
                       & (F.col("ok_ts") <= F.col("end") + F.expr("INTERVAL 1 HOUR")), "left")
        .groupBy("src_ip", "start", "end", "attempts", "peak_10min", "usernames")
        .agg(F.count("ok_ts").alias("logins_after"), F.first("ok_user", ignorenulls=True).alias("login_user"))
        .withColumn("severity", F.when(F.col("logins_after") > 0, "critical")
                    .when(F.col("peak_10min") >= HIGH_RATE, "high")
                    .when((F.col("attempts") >= 20) | (F.col("usernames") >= 10), "medium")
                    .otherwise("low"))
    )


def ip_hour_features(ssh):
    failed = F.when(F.col("category") == "failed_password", F.col("repeat")).otherwise(0)
    return (
        ssh.where("src_ip is not null")
        .groupBy("src_ip", F.date_trunc("hour", "ts").alias("hour"))
        .agg(F.sum(failed).alias("failed"),
             F.sum((F.col("category") == "invalid_user").cast("int")).alias("invalid_user"),
             F.countDistinct("user").alias("usernames"),
             F.countDistinct("pid").alias("connections"),
             F.sum((F.col("category") == "accepted_login").cast("int")).alias("accepted"))
        .where("connections > 0")
    )


def dns_features(dns):
    """Describe each DNS query by its own name and by what that client did in the last 60 s.

    The window is the current second and the 59 before it (rangeBetween(-59, 0)). Log times
    have no fractions, so a live system would wait up to 1 second. Client address, time and labels are NOT model features.
    """
    last_minute = Window.partitionBy("client").orderBy(F.col("ts").cast("long")).rangeBetween(-59, 0)
    name = F.col("name")
    return (
        dns.where("record_type = 'query'")
        .withColumn("name_length", F.length(name))
        .withColumn("name_parts", F.size(F.split(name, r"\.")))
        .withColumn("distinct_chars", F.size(F.array_distinct(F.split(name, ""))))
        .withColumn("digit_ratio", F.length(F.regexp_replace(name, "[^0-9]", "")) / F.length(name))
        .withColumn("is_reverse_lookup", (F.col("query_type") == "PTR").cast("int"))
        .withColumn("queries_60s", F.count("*").over(last_minute))
        .withColumn("unique_names_60s", F.size(F.collect_set("name").over(last_minute)))
        .drop("record_type")
    )


def main():
    spark = get_spark("siem-aggregate")
    ssh = spark.read.parquet(str(PARQUET / "ssh_events")).cache()
    dns = spark.read.parquet(str(PARQUET / "dns_events"))

    tables = {"ssh_hourly": hourly_counts(ssh), "incidents": find_incidents(ssh),
              "ssh_ip_hour": ip_hour_features(ssh), "dns_features": dns_features(dns)}
    for name, df in tables.items():
        df.coalesce(1).write.mode("overwrite").parquet(str(PARQUET / name))
        print(f"{name}: {spark.read.parquet(str(PARQUET / name)).count()} rows")

    incidents = spark.read.parquet(str(PARQUET / "incidents"))
    order = F.expr("array_position(array('critical','high','medium','low'), severity)")
    top = (incidents.orderBy(order, F.desc("attempts"))
           .withColumn("start", F.date_format("start", "MMM d HH:mm"))
           .withColumn("end", F.date_format("end", "MMM d HH:mm")))
    failed = ssh.where("category = 'failed_password'")
    result = {
        "rule": {"max_retry": MAX_RETRY, "window": WINDOW, "high_rate": HIGH_RATE},
        "total": incidents.count(),
        "by_severity": {r["severity"]: r["count"] for r in incidents.groupBy("severity").count().collect()},
        "attempts_covered": incidents.agg(F.sum("attempts")).first()[0],
        "attempts_total": failed.agg(F.sum("repeat")).first()[0],
        "incidents": [r.asDict() for r in top.collect()],
        "top_ips": [r.asDict() for r in failed.groupBy("src_ip").agg(F.sum("repeat").alias("attempts"))
                    .orderBy(F.desc("attempts")).limit(10).collect()],
        "top_users": [r.asDict() for r in failed.where("user is not null").groupBy("user")
                      .agg(F.sum("repeat").alias("attempts")).orderBy(F.desc("attempts")).limit(10).collect()],
    }
    save_json("incidents", result)
    print({k: v for k, v in result.items() if k not in ("incidents", "top_ips")})
    print(*result["incidents"][:14], sep="\n")
    spark.stop()


if __name__ == "__main__":
    main()
