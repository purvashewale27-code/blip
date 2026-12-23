"""Stage 1 (BIG DATA): parse raw logs with PySpark and store them as Parquet.

Raw text line  ->  regular expressions  ->  typed columns + category  ->  Parquet

Outputs in data/parquet/:
  ssh_events       one row per OpenSSH line            (REAL)
  firewall_events  one row per firewall record         (REAL)
  dns_events       one row per DNS log line + label    (SIMULATED testbed)
"""
import time

from pyspark.sql import functions as F

from common import AIT, PARQUET, RAW, get_spark, save_json

SSH_LINE = r"^(\w{3})\s+(\d+) (\d\d:\d\d:\d\d) (\S+) sshd\[(\d+)\]: (.*)$"
IP = r"(\d{1,3}(?:\.\d{1,3}){3})"
DNS_LOG = "inet-firewall/logs/dnsmasq.log"

# (category, severity, pattern). The first matching pattern wins.
SSH_CATEGORIES = [
    ("failed_password", "medium", r"Failed password for"),
    ("accepted_login", "info", r"^Accepted "),
    ("invalid_user", "medium", r"^(Invalid user|input_userauth_request: invalid user)"),
    ("too_many_failures", "high", r"Too many authentication failures|^PAM service\(sshd\) ignoring max retries"),
    ("auth_failure_detail", "low", r"authentication failure|check pass;|^Failed none"),
    ("dns_mismatch_warning", "low", r"POSSIBLE BREAK-IN ATTEMPT"),
    ("session", "info", r"pam_unix\(sshd:session\)"),
    ("connection_closed", "info", r"^(Connection closed|Received disconnect|error: Received disconnect)"),
    ("scan_or_protocol_error", "low", r"Did not receive identification|^fatal:|Bad protocol|^error:"),
]


def first_match(column, position):
    """Build CASE WHEN ... from the table above. position 0 = category, 1 = severity."""
    result = None
    for row in SSH_CATEGORIES:
        test = column.rlike(row[2])
        result = F.when(test, row[position]) if result is None else result.when(test, row[position])
    return result.otherwise(["other", "info"][position])


def empty_to_null(column):
    return F.when(column != "", column)


def parse_ssh(spark):
    raw = spark.read.text(str(RAW / "openssh" / "SSH.log"))

    def part(n):
        return F.regexp_extract("value", SSH_LINE, n)

    # The log has no year. December is written as 2016 and January as 2017 only so the
    # rows sort correctly. No result in this project depends on the year or weekday.
    year = F.when(part(1) == "Dec", "2016").otherwise("2017")
    message = F.col("message")
    return (
        raw.select(
            F.to_timestamp(F.concat_ws(" ", year, part(1), part(2), part(3)), "yyyy MMM d HH:mm:ss").alias("ts"),
            part(5).cast("int").alias("pid"),
            part(6).alias("message"),
        )
        .withColumn("category", first_match(message, 0))
        .withColumn("severity", first_match(message, 1))
        .withColumn("src_ip", empty_to_null(
            F.regexp_extract("message", r"(?:from |rhost=|by |\[|Address )" + IP, 1)))
        .withColumn("user", empty_to_null(F.trim(F.regexp_extract(
            "message", r"(?:password for invalid user|password for|Invalid user) (.*?) from ", 1))))
        # syslog squashes repeats: "message repeated 5 times: [ Failed password ...]" means 5 failures
        .withColumn("repeat", F.coalesce(empty_to_null(
            F.regexp_extract("message", r"^message repeated (\d+) times", 1)).cast("int"), F.lit(1)))
        .withColumn("day", F.to_date("ts"))
    )


def parse_firewall(spark):
    df = spark.read.csv(str(RAW / "uci_firewall" / "log2.csv"), header=True, inferSchema=True)
    return df.toDF("src_port", "dst_port", "nat_src_port", "nat_dst_port", "action", "bytes",
                   "bytes_sent", "bytes_received", "packets", "elapsed_sec", "pkts_sent", "pkts_received")


def parse_dns(spark):
    # Labels refer to line numbers, so we need the exact line number of every row.
    lines = (
        spark.read.text(str(AIT / "gather" / DNS_LOG), wholetext=True)
        .select(F.posexplode(F.split("value", "\n")).alias("position", "value"))
        .where("value != ''")
        .select((F.col("position") + 1).alias("line"), "value")
    )
    label = spark.read.json(str(AIT / "labels" / DNS_LOG)).select(
        "line", F.concat_ws(",", "labels").alias("labels"))
    query = r"query\[(\S+)\] (.*) from (\S+)$"
    # Each labelled line has several labels (phase + technique); keep the technique.
    attack = (F.when(F.col("labels").contains("dnsteal"), "dns_exfiltration")
              .when(F.col("labels").contains("dns_scan"), "dns_scan")
              .when(F.col("labels").contains("service_scan"), "service_scan")
              .when(F.col("labels").contains("network_scan"), "network_scan")
              .when(F.col("labels").isNotNull(), "web_attack_or_other")
              .otherwise("benign"))
    clock = F.concat(F.lit("2022 "), F.regexp_replace(F.substring("value", 1, 15), r"\s+", " "))
    return (
        lines.join(F.broadcast(label), "line", "left")
        .withColumn("ts", F.to_timestamp(clock, "yyyy MMM d HH:mm:ss"))
        .withColumn("record_type", F.regexp_extract("value", r"dnsmasq\[\d+\]: ([a-z]+)", 1))
        .withColumn("query_type", empty_to_null(F.regexp_extract("value", query, 1)))
        .withColumn("name", empty_to_null(F.regexp_extract("value", query, 2)))
        .withColumn("client", empty_to_null(F.regexp_extract("value", query, 3)))
        .withColumn("attack", attack)
        .withColumn("is_attack", F.col("labels").isNotNull())
        .drop("value", "labels")
    )


def size_mb(path):
    files = [path] if path.is_file() else [f for f in path.rglob("*") if f.is_file()]
    return round(sum(f.stat().st_size for f in files) / 1e6, 1)


def rows(df):
    return [r.asDict() for r in df.collect()]


def main():
    started = time.time()
    spark = get_spark("siem-ingest")
    parse_ssh(spark).repartition("day").sortWithinPartitions("ts").write.mode("overwrite") \
        .partitionBy("day").parquet(str(PARQUET / "ssh_events"))
    parse_firewall(spark).coalesce(1).write.mode("overwrite").parquet(str(PARQUET / "firewall_events"))
    parse_dns(spark).coalesce(1).write.mode("overwrite").parquet(str(PARQUET / "dns_events"))

    # Read back from Parquet and check that nothing was lost.
    ssh = spark.read.parquet(str(PARQUET / "ssh_events")).cache()
    firewall = spark.read.parquet(str(PARQUET / "firewall_events")).cache()
    dns = spark.read.parquet(str(PARQUET / "dns_events")).cache()
    raw_lines = spark.read.text(str(RAW / "openssh" / "SSH.log")).count()
    unparsed = ssh.where("ts is null").count()
    assert ssh.count() == raw_lines and unparsed == 0, "SSH rows lost or unparsed"
    labelled = spark.read.text(str(AIT / "labels" / DNS_LOG)).count()
    assert dns.where("is_attack").count() == labelled, "DNS labels lost in the join"

    failed = ssh.where("category = 'failed_password'")
    is_query = (F.col("record_type") == "query").cast("int")
    summary = {
        "seconds": round(time.time() - started, 1),
        "sources": [
            {"name": "OpenSSH server log", "origin": "Loghub", "kind": "real", "records": ssh.count(),
             "raw_mb": size_mb(RAW / "openssh"), "parquet_mb": size_mb(PARQUET / "ssh_events")},
            {"name": "Internet firewall log", "origin": "UCI 542", "kind": "real", "records": firewall.count(),
             "raw_mb": size_mb(RAW / "uci_firewall"), "parquet_mb": size_mb(PARQUET / "firewall_events")},
            {"name": "DNS server log", "origin": "AIT-LDSv2 russellmitchell", "kind": "simulated",
             "records": dns.count(), "raw_mb": size_mb(AIT / "gather" / DNS_LOG),
             "parquet_mb": size_mb(PARQUET / "dns_events")},
        ],
        "ssh_unparsed": unparsed,
        "ssh_failed_lines": failed.count(),
        "ssh_failed_attempts": failed.agg(F.sum("repeat")).first()[0],
        "ssh_accepted": ssh.where("category = 'accepted_login'").count(),
        "ssh_source_ips": ssh.agg(F.countDistinct("src_ip")).first()[0],
        "ssh_categories": rows(ssh.groupBy("category", "severity").agg(
            F.count("*").alias("lines"), F.sum("repeat").alias("events")).orderBy(F.desc("lines"))),
        "firewall_actions": rows(firewall.groupBy("action").count().orderBy(F.desc("count"))),
        "firewall_duplicates": firewall.count() - firewall.distinct().count(),
        "dns_attacks": rows(dns.groupBy("attack").agg(
            F.count("*").alias("lines"), F.sum(is_query).alias("queries"),
            F.date_format(F.min("ts"), "yyyy-MM-dd HH:mm").alias("first"),
            F.date_format(F.max("ts"), "yyyy-MM-dd HH:mm").alias("last")).orderBy(F.desc("lines"))),
    }
    save_json("ingest", summary)
    for key, value in summary.items():
        print(f"{key}:", *(["", *value] if isinstance(value, list) else [value]),
              sep="\n  " if isinstance(value, list) else " ")
    spark.stop()


if __name__ == "__main__":
    main()
