"""Shared paths and helpers used by every stage."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PARQUET = ROOT / "data" / "parquet"
RESULTS = ROOT / "results"
LIB = ROOT / "lib"
JAVA = LIB / "java21"  # portable Java, created by setup_java.py
SPARK_FS_JAR = LIB / "hadoop-bare-naked-local-fs-0.1.0.jar"
AIT = RAW / "ait_russellmitchell"


def get_spark(app_name):
    """Start Spark on this laptop: 4 GB memory, all CPU cores.

    Two Windows-specific fixes:
      * Java 21 comes from ./lib (Spark 4 does not run on Java 24).
      * BareLocalFileSystem lets Spark write files without the unofficial winutils.exe.
    """

    from pyspark.sql import SparkSession

    if not JAVA.exists():
        raise SystemExit("Run first: python pipeline/setup_java.py")
    os.environ["JAVA_HOME"] = str(JAVA)
    os.environ["PYSPARK_PYTHON"] = os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
    spark = (
        SparkSession.builder.appName(app_name).master("local[*]")
        .config("spark.driver.memory", "4g")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.extraClassPath", str(SPARK_FS_JAR))
        .config("spark.hadoop.fs.file.impl", "com.globalmentor.apache.hadoop.fs.BareLocalFileSystem")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def save_json(name, data):
    """Write one result file. The website reads only these files."""
    RESULTS.mkdir(exist_ok=True)
    text = json.dumps(data, indent=1, allow_nan=False, default=float)
    (RESULTS / f"{name}.json").write_text(text, encoding="utf-8")


def load_json(name):
    return json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))
