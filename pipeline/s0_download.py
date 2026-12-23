"""Stage 0: fetch the three datasets (about 25 MB of traffic in total).

  1. Loghub OpenSSH   - real lab server log (Zenodo 8196385)
  2. UCI 542          - real firewall records
  3. AIT-LDSv2.0      - SIMULATED testbed with attack labels (Zenodo 5789064)

The AIT "russellmitchell" zip is 7.1 GB, mostly packet captures. We read only the
log and label files we use straight out of the remote zip (see remote_zip.py).
"""
import hashlib
import io
import re
import tarfile
import urllib.request
import zipfile
from pathlib import Path

from remote_zip import HttpFile

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

SSH_URL = "https://zenodo.org/records/8196385/files/SSH.tar.gz"
SSH_MD5 = "a44e40b4348697dabf2bba56885e0a38"  # published on the Zenodo record
UCI_URL = "https://archive.ics.uci.edu/static/public/542/internet+firewall+data.zip"
AIT_URL = "https://zenodo.org/records/5789064/files/russellmitchell.zip"

# Which files to take from the AIT zip: all labels, the attacker's own timeline,
# and the logs that the labels refer to (plus the other days of the same logs).
AIT_WANTED = re.compile(
    r"^(labels/.+"
    r"|dataset\.yaml|rules/.+"
    r"|gather/attacker_0/logs/attacks\.log"
    r"|gather/[^/]+/logs/auth\.log(\.\d+)?"
    r"|gather/intranet_server/logs/apache2/.+"
    r"|gather/webserver/logs/apache2/.+"
    r"|gather/(intranet_server|internal_share)/logs/audit/audit\.log"
    r"|gather/vpn/logs/openvpn\.log"
    r"|gather/inet-firewall/logs/dnsmasq\.log)$"
)


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "siem-lite-student-project"})
    with urllib.request.urlopen(request, timeout=120) as r:
        return r.read()


def main():
    ssh_dir, uci_dir, ait_dir = RAW / "openssh", RAW / "uci_firewall", RAW / "ait_russellmitchell"

    if not (ssh_dir / "SSH.log").exists():
        blob = fetch(SSH_URL)
        assert hashlib.md5(blob).hexdigest() == SSH_MD5, "SSH download is corrupted"
        ssh_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
            member = next(m for m in tar.getmembers() if m.name.endswith(".log"))
            (ssh_dir / "SSH.log").write_bytes(tar.extractfile(member).read())
    print("OpenSSH ready:", (ssh_dir / "SSH.log").stat().st_size, "bytes")

    if not (uci_dir / "log2.csv").exists():
        uci_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(fetch(UCI_URL))) as z:
            name = next(n for n in z.namelist() if n.endswith(".csv"))
            (uci_dir / "log2.csv").write_bytes(z.read(name))
    print("UCI firewall ready:", (uci_dir / "log2.csv").stat().st_size, "bytes")

    remote = HttpFile(AIT_URL)
    with zipfile.ZipFile(io.BufferedReader(remote)) as z:
        wanted = [i for i in z.infolist() if AIT_WANTED.match(i.filename) and i.file_size]
        for info in wanted:
            target = (ait_dir / info.filename).resolve()
            assert target.is_relative_to(ait_dir.resolve()), "unsafe path in zip"
            if target.exists() and target.stat().st_size == info.file_size:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(info))  # zipfile also verifies the CRC checksum
    print(f"AIT ready: {len(wanted)} files, {sum(i.file_size for i in wanted)/1e6:.1f} MB unpacked, "
          f"{remote.downloaded/1e6:.1f} MB of {remote.size/1e6:.0f} MB downloaded")


if __name__ == "__main__":
    main()
