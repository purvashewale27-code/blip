# Security Log Analytics using Big Data (SIEM-lite)

Mini project report

Submitted by:

| Name | Roll number |
|---|---|
| Purva Shewale | 25315A0069 |
| Anvesha More | 25315A0073 |
| Ritu Naidu | 24316A0067 |
| Kavya Yadav | 25315A0034 |
| Aastha Tiwari | 25315A0036 |

Guide: Daniel Pereira

Class: [class]. College: [college name].

## 1. Summary

Servers and firewalls write a line in a log for almost everything that happens. Attacks are recorded there too, but they are hidden among hundreds of thousands of ordinary lines. This project builds one pipeline that reads such logs, learns what is usual, flags what is not, and shows the result on a website.

The pipeline processed **996,579 records** from three sources in about 20 seconds on a laptop. The main findings are:

- The real SSH server log holds 344,631 failed logins, which the pipeline groups into 1,249 incidents.
- Attacks come in bursts, and their level rose sharply after a gap in the log. One fixed alarm limit is therefore not enough.
- On labelled test data, Random Forest had the best overall score (F1 = 0.952) but found none of the attack types it had not seen in training. A simple rule found one of those types completely.

The conclusion is that rules, statistics and machine learning should be used together.

## 2. Objectives

| Subject | Objective |
|---|---|
| Big Data | Parse, categorise and store large logs with PySpark and Parquet |
| Testing of Hypothesis | Build a baseline, choose alarm limits and test claims about the logs |
| AI/ML | Detect attacks with Isolation Forest and Random Forest, and compare them with simple methods |
| ISM | Define log retention, incident response and a mapping to ISO 27001:2022 and NIST CSF 2.0 |

## 3. Data

| Dataset | Kind | Records | Use |
|---|---|---|---|
| Loghub OpenSSH | Real server, no attack labels | 655,147 | Spark, statistics, incidents |
| UCI Internet Firewall Data (id 542) | Real, no times or addresses | 65,532 | Firewall analysis |
| AIT Log Data Set V2.0, russellmitchell, DNS log | **Simulated** company network with attack labels | 275,900 | ML evaluation |

The college rule asks for at least 50,000 records. The real data alone has 720,679.

We checked each dataset before using it and found four things that matter:

- **Repeated lines.** 36,443 SSH lines say "message repeated 5 times". Counting lines gives 197,587 failed logins; counting repeats gives the true 344,631.
- **Missing logs.** Only 9 lines exist between 23 December 11:00 and 29 December 17:00. We treat this as missing data, not as zero attacks.
- **No year.** The SSH log does not state its year. The code adds one only for sorting. No result depends on it.
- **Duplicates.** The firewall data has 8,362 exact duplicate rows. Without times we cannot tell whether they are errors, so we kept them and checked that the result does not change without them.

## 4. Design

Raw logs, then Spark parsing, then Parquet, then Spark aggregation. The statistics, ML and ISM stages read those tables and write JSON result files. A small FastAPI backend serves the files to the website. A second version for Netlify needs no backend: it reads the same files directly and runs the trained Random Forest in the browser. The website holds no typed-in results.

Each stage is one Python file, `s0` to `s5`, and `run_pipeline.py` runs them in order in about one minute.

## 5. Big Data

**Parsing.** Spark reads each SSH line and splits it with regular expressions into time, process number, category, severity, source address, username and repeat count. All 655,147 lines were parsed and none were lost.

| Category | Lines | Severity |
|---|---|---|
| Authentication failure detail | 213,659 | Low |
| Failed password | 197,587 | Medium |
| Connection closed | 117,663 | Info |
| Too many failures | 75,261 | High |
| Invalid user | 29,188 | Medium |
| DNS mismatch warning | 19,406 | Low |
| Scan or protocol error | 1,827 | Low |
| Session | 364 | Info |
| Accepted login | 182 | Info |
| Other | 10 | Info |

**Storage.** Parquet stores data by column and compresses it. The SSH log went from 73.4 MB to 8.1 MB. Files are split into one folder per day, which also makes retention simple.

**Incidents.** An alert is raised when one address has 5 or more failed logins in 10 minutes. Alerts from the same address less than an hour apart are joined. The 1,249 incidents contain 99% of all failed logins.

| Severity | Incidents |
|---|---|
| Critical | 1 |
| High | 84 |
| Medium | 243 |
| Low | 921 |

The largest incident is 86,294 attempts from one address over 50 hours. The username root was used in 94% of all failed logins.

## 6. Testing of Hypothesis

**Baseline.** The first 317 hours (10 to 23 December) have a mean of 232 failed logins per hour, a median of 36 and a standard deviation of 482. The mean is far above the median, so the data are very skewed. This baseline is the usual level of attacks on this server. It is not a period without attacks.

**Checks.** The Shapiro-Wilk test shows the counts are not normal (p < 0.0001). The Ljung-Box test shows that neighbouring hours are related (p < 0.0001). For this reason tests T2 and T3 compare whole days instead of hours.

**Tests.** The significance level is 0.05. Holm's correction is applied because four tests are run.

| Test | H0 | Method | Result | Adjusted p | Decision |
|---|---|---|---|---|---|
| T1 | Hourly failures follow a Poisson distribution | Chi-square dispersion test | Variance is 999 times the mean | < 0.0001 | Reject H0 |
| T2 | Daily failures are distributed the same before and after the gap | Mann-Whitney U, exact, 12 and 8 days | U = 11, medians 2,450 and 28,846 | 0.0060 | Reject H0 |
| T3 | Night and day have the same volume | Wilcoxon signed-rank, exact, 20 days | W = 77, night/day ratio 1.07 | 0.312 | Do not reject H0 |
| T4 | Firewall decision does not depend on the port | Chi-square independence, 4 df | χ² = 46,723, Cramér's V = 0.84 | < 0.0001 | Reject H0 |

**In plain words**

- **T1:** Attacks come in bursts, so a limit based on steady random arrivals would raise far too many alarms.
- **T2:** The attack level was much higher after the gap. A baseline goes out of date and must be renewed.
- **T3:** We found no reliable day/night difference, so monitoring is needed at all hours. This does not prove that they are equal.
- **T4:** The decision depends strongly on the port. All 12,891 records for port 445 were blocked, while web and DNS were almost always allowed. This describes firewall policy, not attacks.

**Limits of the tests.** Some attacks last 2 to 3 days, so days are not fully independent and the p-value of T2 is approximate. Firewall records from one host may also be related, so for T4 the effect size matters more than the p-value. Without duplicate rows it is still 0.85.

**Choosing the alarm limit**

| Method | Limit per hour | Alarms in baseline | Alarms after the gap |
|---|---|---|---|
| Poisson: mean + 3√mean | 278 | 52 of 317 | 124 of 217 |
| Normal: mean + 3 SD | 1,678 | 14 of 317 | 64 of 217 |
| **99th percentile (chosen)** | **1,801** | **4 of 317** | **59 of 217** |
| Median + 3 MAD on log scale | 908 | 32 of 317 | 108 of 217 |

The 99th percentile needs no assumption about the shape of the data and flags about 1 hour in 100 in the baseline. We add a rolling limit learned from the previous 72 hours, which catches sudden jumps. It has a weakness: during a long attack it slowly accepts the attack as normal. That is why both are used. Together they flagged 84 of 534 hours: 63 by the fixed limit, 21 by the rolling limit, and none by both.

![Failed logins per hour with both limits. Real data.](../results/chart_failed_logins.png)

![Share of firewall records blocked for each port. Real data.](../results/chart_firewall_ports.png)

## 7. AI/ML

All scores in this section come from **simulated** data, because the real logs have no attack labels.

**Task.** Decide for each DNS query whether it belongs to an attack. The main attack is data theft over DNS: stolen files are cut into pieces and hidden inside long DNS names.

**Features.** Name length, number of parts, number of different characters, share of digits, whether it is a reverse lookup, and the number of queries and different names from the same computer in the last 60 seconds. Computer address, time and label are never given to the model.

**Avoiding leakage.** The data are split by time.

| Part | Days | Queries | Attacks | Of a new type |
|---|---|---|---|---|
| Train | 21-22 January | 41,535 | 9,910 | 0 |
| Validation (to set alert limits) | 23 January | 20,841 | 4,929 | 0 |
| Test (scored once) | 24 January | 18,901 | 3,139 | 285 |

A random split would put nearly identical queries from the same minute into both training and test data, and the score would be too good.

**Results on the test day**

| Detector | Precision | Recall | F1 | PR-AUC | False alarms | Missed |
|---|---|---|---|---|---|---|
| Rule-based | 0.626 | 0.950 | 0.755 | 0.942 | 1,784 | 156 |
| Statistical threshold | 0.555 | 0.955 | 0.702 | 0.957 | 2,401 | 140 |
| Isolation Forest, all data | 0.489 | 0.935 | 0.642 | 0.473 | 3,062 | 205 |
| Isolation Forest, normal data only | 0.946 | 0.917 | 0.931 | 0.870 | 165 | 261 |
| Random Forest | 1.000 | 0.908 | **0.952** | 0.927 | 0 | 290 |

![Confusion matrices on the test day. Simulated data.](../results/chart_confusion.png)

**Known and new attacks**

| Detector | Known attack found | New attacks found (285) |
|---|---|---|
| Rule-based | 99.8% | 47.4% (all 135 DNS scan queries, nothing else) |
| Statistical threshold | 99.8% | 52.6% |
| Isolation Forest, all data | 94.9% | 78.9%, but with 3,062 false alarms |
| Isolation Forest, normal data only | 98.2% | 26.0% |
| Random Forest | 99.8% | 0% |

**What this means**

- Random Forest is best for attacks it was trained on. It is blind to new ones.
- Isolation Forest expects attacks to be rare. In training, 24% of queries were attacks, so the plain version treated them as normal. Training on normal traffic only fixed most of this, but it needs labels to know what is normal.
- The data-theft attack is easy: its names have about 203 characters, against about 22 for normal names. The simple rule finds it as well as Random Forest does. The gain from Random Forest is that it raises no false alarms.
- Without the name features, Random Forest still reaches F1 = 0.940, so it does not depend on name length alone.

**On the real server.** An Isolation Forest trained on the December SSH log scored 1,268 address-hours from after the gap. The top results are addresses that tried many usernames, for example 1,523 failures with 36 usernames in one hour. There are no labels, so we claim no accuracy.

## 8. Information Security Management

The full policy is in `ISM_POLICY`. In short:

- **Retention:** logs are kept for 180 days, the minimum in the CERT-In Directions of 2022. The first 90 days stay searchable.
- **Lifecycle:** prepare, detect, respond, recover, improve. This follows NIST SP 800-61 Revision 3.
- **Playbook:** six steps for SSH brute force, including the 6-hour CERT-In reporting rule.
- **Compliance:** 12 needs mapped to ISO 27001:2022 and NIST CSF 2.0. Three are implemented, three are partial and six are documented only.

**Why a person is still needed.** The only critical incident is a user who failed 5 times and then logged in. The same user logged in from that address 5 times in the log, so a mistyped password is likely, but the log alone cannot prove it.

## 9. Website

The website follows the look of getspot.live (black background, large rounded headings, pill buttons) with our own name, logo, text and graphics. It is split into short pages (home, how it works, Big Data, dashboard, statistics, AI/ML, ISM and FAQ) that share one menu, and the longer pages use tabs. It shows the dashboard, tests, model results and policy, and lets a visitor test a DNS name against the trained model. It was checked at desktop and mobile widths. Simulated data is marked wherever it appears.

## 10. Checks

Thirteen automated tests pass. They recount the failed logins without Spark, compare the Spark features with the website's features on 2,000 queries, check the confusion matrices, check that every website page and link opens, check that the browser and Python versions of the model agree on 304 test names, and confirm that the model receives no address, time or label.

## 11. Limitations

- The pipeline works on saved files. It does not collect logs live.
- It runs on one laptop. Spark uses all its cores, but we did not test a cluster.
- ML scores come from one simulated network and one main attack. They may not hold on a real network.
- Log times have whole seconds only. The 60-second counts include every query in the current second, so a live system would answer up to one second late.
- Nearby queries are related, so 18,901 test rows contain less information than that many separate events.
- The SSH log covers one server and 29 calendar days, with 6 days nearly empty.
- Severity levels and some retention periods are our own choices.

## 12. Future work

- Read logs live with Spark Structured Streaming.
- Test the models on other AIT scenarios to see whether they work on another network.
- Add login, access control and encryption to the website and log store.

## References

- Zhu, J. et al. Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics. https://zenodo.org/records/8196385
- Internet Firewall Data. UCI Machine Learning Repository, id 542. https://archive.ics.uci.edu/dataset/542/internet+firewall+data
- AIT Log Data Set V2.0. https://zenodo.org/records/5789064
- NIST SP 800-61 Revision 3, April 2025. https://csrc.nist.gov/pubs/sp/800/61/r3/final
- NIST Cybersecurity Framework 2.0. https://www.nist.gov/cyberframework
- ISO/IEC 27001:2022, Annex A
- CERT-In Directions under section 70B(6) of the IT Act, 28 April 2022
