# Viva questions and answers

Learn these ideas, not the exact words. The numbers to remember are in the last section.

## The project in 30 seconds

"Servers record break-in attempts in their logs, but nobody can read 655,000 lines. Our pipeline reads them with Spark, learns the usual level with statistics, detects attacks with rules and machine learning, and the policy says what to do next. The surprise was that our best model missed every new type of attack, so we use several methods together."

## General

**What is a SIEM, and why is yours "lite"?**
SIEM means Security Information and Event Management. It collects logs, finds threats and alerts people. Ours works on saved files in batches. It has no live collection, user accounts or notifications.

**Which data is real?**
The SSH log and the firewall records are real. The DNS log with attack labels comes from a simulated company network, and it is marked as simulated everywhere.

**Why use simulated data at all?**
To measure accuracy we need to know which events are attacks. The real logs do not say. Inventing labels would make the results worthless.

## Big Data

**Is this really big data? It is only about 100 MB.**
The size is small, but the method scales. Spark splits the work into parts and runs them on all cores. The same code could run on a cluster with little change. We did not test a cluster.

**Why Spark and not pandas?**
Pandas needs all the data in memory and mostly uses one core. Spark works in parallel and plans the whole job before running it. At this size pandas would also work, and we do use it for the small summary tables.

**What is lazy evaluation?**
Spark does not run a step like `filter` straight away. It builds a plan and runs it only when a result is needed, such as `count` or `write`. This lets it skip unnecessary work.

**Why Parquet?**
It stores data by column, so a query reads only the columns it needs. It also compresses well: 73.4 MB became 8.1 MB.

**What is a window function, and where do you use one?**
It calculates over nearby rows without removing any. We use it to count how many queries a computer made in the last 60 seconds, and to join nearby alerts into one incident.

**What was the hardest parsing problem?**
Lines that say "message repeated 5 times". Counting lines gives 197,587 failures. The true number is 344,631.

## Testing of Hypothesis

**What is a p-value?**
The chance of seeing data at least this extreme if H0 were true. It is not the chance that H0 is true.

**Why did you not use a t-test?**
Daily totals are very skewed and there are only 12 and 8 days. Mann-Whitney uses ranks, so extreme days do not dominate.

**Why compare days and not hours?**
Neighbouring hours are related, which the Ljung-Box test showed. These tests need independent observations. Days are closer to independent, although not perfectly.

**In T3 you did not reject H0. Does that prove day and night are equal?**
No. It means we did not find enough evidence of a difference. With only 20 days, a small difference could be missed.

**Why Holm's correction?**
With four tests, the chance of at least one false positive is higher than 5%. Holm adjusts the p-values to control that.

**Why is a tiny p-value not enough for the firewall test?**
With 65,532 records almost any difference is significant. Cramér's V of 0.84 shows that the relation is also strong.

**Why the 99th percentile and not mean + 3 SD?**
The "3 SD" rule gets its meaning from the normal curve, and our data are not normal. The percentile makes no such assumption.

**Why do you need two limits?**
The rolling limit catches sudden jumps, but during a long attack it learns the attack as normal. The fixed limit still catches that. No hour was flagged by both, so each one adds something.

**Is your baseline free of attacks?**
No. This server was attacked all the time. The baseline is its usual level of attack, and alarms mean "more than usual".

## AI/ML

**What is the difference between your two models?**
Random Forest is supervised: it learns from labelled examples. Isolation Forest is unsupervised: it looks for points that are easy to separate from the rest.

**How does Random Forest work?**
It builds many decision trees, each on a random sample of rows and features. The average of their votes is more stable than one tree. We use 200 trees.

**How does Isolation Forest work?**
It splits the data at random. Unusual points get separated after few splits, so a short path means a high anomaly score.

**How did you prevent leakage?**
We split by time: train on 21-22 January, set limits on the 23rd, test once on the 24th. Features use only the current second and the 59 before it. The model never gets the address, time or label.

**Precision is 1.000. Is that suspicious?**
We checked. The stolen-data names are about 203 characters long and normal ones about 22, so the attack is easy. The same model found 0 of the 285 new attack queries, so it is far from perfect.

**Then why use ML, if a rule finds the same attack?**
Both found 99.8% of the known attack. The rule raised 1,784 false alarms and Random Forest raised none. In real work, false alarms cost a lot of time.

**Why did the first Isolation Forest do badly?**
It assumes attacks are rare. In training, 24% of queries were attacks and they looked alike, so they seemed normal. Trained on normal traffic only, its F1 rose from 0.642 to 0.931.

**Is that second version still unsupervised?**
Not fully. We used labels to remove attacks from its training data, and labels from the 23rd to set its alert limit.

**Why PR-AUC and not accuracy?**
83% of test queries are normal. A model that never raises an alert would be 83% accurate and useless. Precision and recall look at the attacks.

**Explain precision and recall.**
Precision: of all alerts, how many were right. Recall: of all attacks, how many were found. F1 combines the two.

**Would it work on another network?**
We do not know. We tested one simulated network. The next step is to test another AIT scenario.

## ISM

**Why keep logs for 180 days?**
The CERT-In Directions of April 2022 require logs for a rolling 180 days, kept within Indian jurisdiction. Attacks are also often found months later.

**What must be reported, and how fast?**
Listed types of cyber incident must be reported to CERT-In within 6 hours of noticing them.

**What is the difference between an event, an alert and an incident?**
An event is anything recorded. An alert is an event or pattern that a rule or model flags. An incident is one that a person or a set rule decides needs a response. Our dashboard uses the word for a group of joined alerts.

**Why do you compute SHA-256 fingerprints?**
If even one character of a log changes, the fingerprint changes. This helps show that evidence was not altered. It does not stop someone from altering it.

**Are you ISO 27001 compliant?**
No. We show which controls the project supports. Certification covers a whole organisation and needs an audit. Of our 12 items, 3 are implemented, 3 partial and 6 only documented.

**What are the six functions of NIST CSF 2.0?**
Govern, Identify, Protect, Detect, Respond, Recover. Govern is new in version 2.0.

**Was the server broken into?**
We cannot confirm it. One login followed 5 failures, but the same user logged in from that address at other times. It is probably a typing mistake, and a person should ask the user.

## Website

**How do we know the website numbers are real?**
Every page loads them from the result files through the API. Change a result file and the pages change. You can compare any number with `results/*.json`.

**Why FastAPI?**
It is small, checks input automatically and lets us use the trained Python model directly.

**How does the online version work without Python?**
Netlify's folder upload hosts files only. The pages read the same result files, and the Random Forest is saved as a list of yes/no steps that JavaScript follows in the browser. A test shows both versions give the same score on 304 names. Spark and training still run on our laptop.

## Numbers to remember

| Item | Value |
|---|---|
| Records processed | 996,579 (720,679 real) |
| Failed logins | 344,631 |
| Incidents | 1,249 (1 critical, 84 high) |
| Fixed limit | 1,801 failed logins per hour |
| T2 medians | 2,450 per day before, 28,846 after |
| Random Forest | F1 0.952, 0 false alarms, 0 of 285 new attacks |
| Rule | F1 0.755, 135 of 135 DNS scan queries |
| Retention and reporting | 180 days, 6 hours |

## Show it live (2 minutes)

1. Open the dashboard and point at the grey gap and the orange hours.
2. Click "Critical" and explain why a person must check it.
3. Under AI/ML, click "Name-guessing burst". The model says normal and the rule raises an alert.
