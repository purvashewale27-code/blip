"""One-time setup: put a portable Java 21 and one Spark helper jar in ./lib.

Spark 4 supports Java 17 and 21. Newer Java versions (24+) removed a security call
that Spark still uses. The system Java is not touched.
"""
import hashlib
import io
import json
import urllib.request
import zipfile

from common import JAVA, LIB, SPARK_FS_JAR

TEMURIN = ("https://api.adoptium.net/v3/assets/latest/21/hotspot"
           "?architecture=x64&image_type=jre&os=windows&vendor=eclipse")
JAR_URL = ("https://repo1.maven.org/maven2/com/globalmentor/hadoop-bare-naked-local-fs/0.1.0/"
           "hadoop-bare-naked-local-fs-0.1.0.jar")


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "siem-lite-student-project"})
    return urllib.request.urlopen(request, timeout=120).read()


def main():
    LIB.mkdir(exist_ok=True)
    if not SPARK_FS_JAR.exists():
        jar = get(JAR_URL)
        assert hashlib.sha1(jar).hexdigest() == get(JAR_URL + ".sha1").decode().strip(), "bad jar"
        SPARK_FS_JAR.write_bytes(jar)
    if not JAVA.exists():
        package = json.loads(get(TEMURIN))[0]["binary"]["package"]
        print(f"Downloading {package['name']} ({package['size']/1e6:.0f} MB)")
        blob = get(package["link"])
        assert hashlib.sha256(blob).hexdigest() == package["checksum"], "bad Java download"
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            top = z.namelist()[0].split("/")[0]
            z.extractall(LIB)
        (LIB / top).rename(JAVA)
    print("Java and Spark helper ready in", LIB)


if __name__ == "__main__":
    main()
