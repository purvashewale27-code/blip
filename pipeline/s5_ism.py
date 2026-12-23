"""Stage 5 (INFORMATION SECURITY MANAGEMENT): retention, evidence and compliance.

  1. Evidence:   SHA-256 fingerprint of every raw log, so later changes can be noticed.
  2. Retention:  which daily partitions are past 180 days (report only, nothing is deleted).
  3. Compliance: which ISO 27001:2022 and NIST CSF 2.0 items the project supports.

"Status" is judged honestly: Implemented = running code in this project,
Partial = works but with a stated gap, Documented = written procedure only.
"""
import hashlib
from datetime import date, timedelta

import pandas as pd

from common import AIT, PARQUET, RAW, ROOT, load_json, save_json

RETENTION_DAYS = 180        # CERT-In Directions of 28 April 2022: rolling 180 days, kept in India
SEARCHABLE_DAYS = 90        # our own choice: fast storage first, then archive
REVIEW_DATE = date(2017, 6, 20)  # worked example: pretend the review happens on this day

RETENTION = [
    {"type": "SSH, firewall and DNS logs", "searchable": "90 days", "total": "180 days", "basis": "CERT-In minimum"},
    {"type": "Alerts and hourly statistics", "searchable": "180 days", "total": "1 year", "basis": "Our policy: compare with last year"},
    {"type": "Incident records and evidence", "searchable": "1 year", "total": "3 years after closing", "basis": "Our policy: audits and legal claims"},
    {"type": "Logs under investigation", "searchable": "Until closed", "total": "Until legal hold ends", "basis": "Deletion is paused"},
]

COMPLIANCE = [
    # need, ISO 27001:2022 Annex A, NIST CSF 2.0, evidence in this project, status
    ("Create and collect logs", "8.15 Logging", "PR.PS-04", "Three log sources parsed into Parquet (s1_ingest.py)", "Implemented"),
    ("Watch for unusual activity", "8.16 Monitoring activities", "DE.CM-01", "Two volume limits and four detectors; runs in batches, not live", "Partial"),
    ("Keep clocks in step", "8.17 Clock synchronization", "", "NTP rule written in the policy; old logs cannot prove it", "Documented"),
    ("Protect stored logs", "5.33 Protection of records", "PR.DS-01", "SHA-256 fingerprints; no encryption or access control yet", "Partial"),
    ("Delete logs on time", "8.10 Information deletion", "", "Report of partitions past 180 days; deletion needs approval", "Partial"),
    ("Know the legal duties", "5.31 Legal, statutory, regulatory and contractual requirements", "GV.OC-03", "CERT-In 180-day and 6-hour rules built into policy and playbook", "Documented"),
    ("Plan for incidents", "5.24 Incident management planning and preparation", "RS.MA-01", "Roles, lifecycle and brute-force playbook", "Documented"),
    ("Decide what is an incident", "5.25 Assessment and decision on events", "DE.AE-02, DE.AE-08, RS.MA-03", "Rule of 5 failures in 10 minutes and four severity levels", "Implemented"),
    ("Respond and contain", "5.26 Response to incidents", "RS.MI-01, RS.MI-02", "Playbook steps; blocking is done by a person", "Documented"),
    ("Collect evidence", "5.28 Collection of evidence", "RS.AN-07", "Raw logs unchanged and fingerprinted; Parquet keeps the original message", "Implemented"),
    ("Learn from incidents", "5.27 Learning from incidents", "ID.IM-03", "Review template with threshold tuning", "Documented"),
    ("Stop password guessing", "8.5 Secure authentication", "PR.AA-03", "Advice only: SSH keys, MFA, no root login", "Documented"),
]

LIFECYCLE = [
    {"step": "Prepare", "csf": "Govern, Identify, Protect", "does": "Collect logs, set limits, assign roles, practise the playbook."},
    {"step": "Detect", "csf": "Detect", "does": "The pipeline raises an alert when a rule, limit or model is triggered."},
    {"step": "Respond", "csf": "Respond", "does": "Check the alert, set severity, block the source, keep evidence, notify."},
    {"step": "Recover", "csf": "Recover", "does": "Reset accounts, restore clean systems, watch closely for 7 days."},
    {"step": "Improve", "csf": "Identify (Improvement)", "does": "Hold a review and tune limits, rules and training data."},
]

PLAYBOOK = [
    {"step": "Confirm", "time": "15 min", "does": "Open the incident. Check source IP, attempts, usernames, and above all whether any login succeeded."},
    {"step": "Classify", "time": "15 min", "does": "Use the severity table. A success after failures is critical until a person proves it harmless."},
    {"step": "Contain", "time": "30 min", "does": "Block the IP at the firewall. If a login succeeded, end the session and lock the account."},
    {"step": "Report", "time": "6 hours", "does": "Report to CERT-In within 6 hours of noticing if the incident type is reportable. Tell the system owner."},
    {"step": "Remove", "time": "Same day", "does": "Reset passwords, look for new users, SSH keys and scheduled jobs, then rebuild if anything is found."},
    {"step": "Learn", "time": "5 days", "does": "Write what happened, what worked, and what changes. Update limits and the block list."},
]


def fingerprints():
    files = {"OpenSSH log": RAW / "openssh" / "SSH.log",
             "UCI firewall log": RAW / "uci_firewall" / "log2.csv",
             "AIT DNS log (simulated)": AIT / "gather/inet-firewall/logs/dnsmasq.log",
             "AIT DNS labels (simulated)": AIT / "labels/inet-firewall/logs/dnsmasq.log"}
    return [{"file": n, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for n, p in files.items()]


def retention_report():
    days = sorted(date.fromisoformat(p.name.split("=")[1]) for p in (PARQUET / "ssh_events").glob("day=*"))
    limit = REVIEW_DATE - timedelta(days=RETENTION_DAYS)
    expired = [d for d in days if d < limit]
    return {"review_date": str(REVIEW_DATE), "oldest_kept": str(limit), "partitions": len(days),
            "expired": len(expired), "kept": len(days) - len(expired),
            "expired_days": [d.strftime("%d %b") for d in expired]}


def main():
    result = {
        "retention_days": RETENTION_DAYS, "searchable_days": SEARCHABLE_DAYS, "retention": RETENTION,
        "retention_check": retention_report(), "evidence": fingerprints(),
        "lifecycle": LIFECYCLE, "playbook": PLAYBOOK,
        "compliance": [dict(zip(("need", "iso", "csf", "evidence", "status"), row)) for row in COMPLIANCE],
    }
    # Two real incidents used as worked examples.
    incidents = load_json("incidents")["incidents"]
    result["example_largest"] = max(incidents, key=lambda i: i["attempts"])
    critical = next(i for i in incidents if i["severity"] == "critical")
    ssh = pd.read_parquet(PARQUET / "ssh_events", columns=["category", "src_ip", "user"])
    same = ssh[(ssh.category == "accepted_login") & (ssh.src_ip == critical["src_ip"]) & (ssh.user == critical["login_user"])]
    result["example_critical"] = {**critical, "logins_same_user_ip": len(same)}
    save_json("ism", result)
    (ROOT / "results" / "evidence_sha256.txt").write_text(
        "\n".join(f"{e['sha256']}  {e['file']}" for e in result["evidence"]) + "\n", encoding="utf-8")

    print("Retention check:", result["retention_check"])
    print(*result["evidence"], sep="\n")
    print("Critical example:", result["example_critical"])
    print(pd.DataFrame(result["compliance"]).status.value_counts().to_dict())


if __name__ == "__main__":
    main()
