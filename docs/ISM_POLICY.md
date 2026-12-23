# Log Management and Incident Response Policy

Subject: Information Security Management. Project: Security Log Analytics using Big Data (SIEM-lite).

This policy is written for a small college lab that runs the project's pipeline. Parts that are running code and parts that are only written procedure are marked in section 5.

## 1. Log management

**Scope.** SSH server logs, firewall logs, DNS logs, and the alerts and reports made from them.

| Rule | Detail |
|---|---|
| Collect | Every server, firewall and DNS server sends its logs to the central store. |
| Time | All machines use NTP servers traceable to NIC or NPL, as CERT-In requires. |
| Protect | Raw logs are never edited. A SHA-256 fingerprint is recorded for each file. |
| Access | Only the log administrator and the incident lead can read raw logs. They contain IP addresses and usernames, which can identify people. |
| Review | Critical and high alerts are checked the same day. Others are checked weekly. |
| Missing logs | No log lines for 1 hour from an active server is itself an alert. |

The last rule comes from our own data. The OpenSSH log holds only 9 lines between 23 and 29 December, and nobody would know whether attacks happened in that time.

## 2. Retention

| Records | Searchable | Kept for | Reason |
|---|---|---|---|
| SSH, firewall and DNS logs | 90 days | 180 days | Minimum set by the CERT-In Directions of 28 April 2022 (rolling 180 days, kept in Indian jurisdiction) |
| Alerts and hourly statistics | 180 days | 1 year | Our choice: allows comparison with last year |
| Incident records and evidence | 1 year | 3 years after closing | Our choice: audits and legal claims |
| Logs under investigation | Until closed | Until the legal hold ends | Deletion is paused |

**Deletion.** Parquet files are stored in one folder per day, so old days can be removed without touching new ones. `s5_ism.py` lists the folders older than 180 days. It never deletes. The log administrator approves each deletion and records the date, folders and reason.

**Worked example.** At a review on 20 June, 12 of the 25 daily folders are past 180 days (10 to 21 December).

## 3. Incident lifecycle

NIST SP 800-61 Revision 3 (April 2025) replaced the older four-phase model and follows the six functions of NIST CSF 2.0. We use the same idea in five steps.

| Step | CSF 2.0 function | What we do |
|---|---|---|
| Prepare | Govern, Identify, Protect | Collect logs, set limits, assign roles, practise the playbook |
| Detect | Detect | The pipeline raises an alert from a rule, a limit or a model |
| Respond | Respond | Check, set severity, contain, keep evidence, notify |
| Recover | Recover | Reset accounts, restore clean systems, watch for 7 days |
| Improve | Identify (Improvement) | Review the incident and tune limits, rules and training data |

**Severity levels**

| Level | Condition in the code | First response |
|---|---|---|
| Critical | A login succeeded from the attacking address during the incident or within 1 hour after it | 15 minutes |
| High | 100 or more failed logins in 10 minutes | 1 hour |
| Medium | 20 or more failed logins, or 10 or more usernames | Same day |
| Low | 5 or more failed logins in 10 minutes | Weekly review |

**Roles**

| Role | Duty |
|---|---|
| Analyst | Checks alerts, sets severity, starts the playbook |
| Incident lead | Decides on containment and on reporting to CERT-In |
| System administrator | Blocks addresses, resets accounts, rebuilds systems |
| Log administrator | Protects logs, runs retention checks, preserves evidence |

## 4. Playbook: SSH brute force

**Starts when** one address has 5 or more failed logins in 10 minutes. These are the default settings of the tool fail2ban.

1. **Confirm (15 minutes).** Open the incident on the dashboard. Note the address, number of attempts and usernames. Check whether any login succeeded.
2. **Classify (15 minutes).** Use the severity table. A success after failures stays critical until a person proves it harmless.
3. **Contain (30 minutes).** Block the address at the firewall. If a login succeeded, end the session and lock the account.
4. **Report (6 hours).** If the incident type is reportable, report it to CERT-In within 6 hours of noticing it. Tell the system owner.
5. **Remove (same day).** Reset passwords. Look for new users, SSH keys and scheduled jobs. Rebuild the server if anything is found.
6. **Learn (5 days).** Write what happened, what worked and what will change. Update limits and the block list.

**Evidence to keep:** the raw log file and its SHA-256 fingerprint, the list of matching lines, screenshots, and a record of who did what and when.

**Prevention:** SSH keys instead of passwords, no direct root login, multi-factor login, and automatic blocking. In our data, 323,827 of 344,631 failed logins (94%) tried the username root, so turning off root login alone would make most of them useless.

**Worked example 1, high.** Address 59.63.188.30 made 86,294 failed attempts on the username root from 3 January 10:07 to 5 January 12:22. No login from it succeeded. Action: block, record, close.

**Worked example 2, critical.** Address 123.255.103.142 failed 5 times on 20 December at 17:24 and then logged in as `curi`. The same user logged in from this address 5 times in the whole log, so a mistyped password is the likely cause. Action: ask the user through another channel. Close as a false alarm only after they confirm.

## 5. Compliance table

Implemented = running code. Partial = works, with the gap stated. Documented = written procedure only. This table shows which controls the project supports. It is not a certification.

| Need | ISO 27001:2022 Annex A | NIST CSF 2.0 | In this project | Status |
|---|---|---|---|---|
| Create and collect logs | 8.15 Logging | PR.PS-04 | Three log sources parsed into Parquet | Implemented |
| Watch for unusual activity | 8.16 Monitoring activities | DE.CM-01 | Two volume limits and four detectors; runs in batches, not live | Partial |
| Keep clocks in step | 8.17 Clock synchronization | No direct match | NTP rule in this policy; old logs cannot prove it | Documented |
| Protect stored logs | 5.33 Protection of records | PR.DS-01 | SHA-256 fingerprints; no encryption or access control yet | Partial |
| Delete logs on time | 8.10 Information deletion | No direct match | Report of folders past 180 days; deletion needs approval | Partial |
| Know the legal duties | 5.31 Legal, statutory, regulatory and contractual requirements | GV.OC-03 | CERT-In 180-day and 6-hour rules included | Documented |
| Plan for incidents | 5.24 Incident management planning and preparation | RS.MA-01 | Roles, lifecycle and playbook | Documented |
| Decide what is an incident | 5.25 Assessment and decision on events | DE.AE-02, DE.AE-08, RS.MA-03 | 5 failures in 10 minutes, four severity levels | Implemented |
| Respond and contain | 5.26 Response to incidents | RS.MI-01, RS.MI-02 | Playbook; a person does the blocking | Documented |
| Collect evidence | 5.28 Collection of evidence | RS.AN-07 | Raw logs unchanged and fingerprinted | Implemented |
| Learn from incidents | 5.27 Learning from incidents | ID.IM-03 | Review step in the playbook | Documented |
| Stop password guessing | 8.5 Secure authentication | PR.AA-03 | Advice only | Documented |

Some ISO control titles are shortened here.

## Sources

- CERT-In Directions of 28 April 2022, as summarised by the [Internet Society](https://www.internetsociety.org/resources/doc/2022/internet-impact-brief-india-cert-in-cybersecurity-directions-2022/) and [Linklaters](https://www.linklaters.com/en/insights/blogs/digilinks/2022/may/india-new-and-onerous-cyber-security-framework-and-breach-reporting-obligations)
- [NIST SP 800-61 Revision 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final)
- [NIST CSF 2.0 subcategories, CSF Tools](https://csf.tools/reference/nist-cybersecurity-framework/v2-0/)
- [ISO/IEC 27001:2022 controls, Open Security Architecture](https://opensecurityarchitecture.org/frameworks/iso-27001-2022) and [ISMS.online](https://www.isms.online/iso-27001/annex-a-2022/8-15-logging-2022/)
