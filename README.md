# BLIP: Security Log Analytics using Big Data (SIEM-lite)

One pipeline that collects, stores and analyses server, firewall and DNS logs, flags suspicious events, and shows
the results on a website. It covers four subjects: Big Data, Testing of Hypothesis, AI/ML and ISM.

## Run it (Windows, PowerShell)

You need Python 3.10 and about 1.5 GB of free disk space. Java is set up inside the project folder.

1. Create the environment (first time only):

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

2. Run the whole pipeline. The first run also downloads about 22 MB of AIT logs, 5 MB of other data and 49 MB of Java.

```powershell
.venv\Scripts\python run_pipeline.py
```

Next time, skip the downloads. This takes about 1 minute:

```powershell
.venv\Scripts\python run_pipeline.py --skip-download
```

3. Start the website, then open http://localhost:8000

```powershell
.venv\Scripts\python -m uvicorn backend.main:app --port 8000
```

4. Check that everything is correct:

```powershell
.venv\Scripts\python -m pytest
```

After setup, everything works without internet, including the website.

## Put the website on Netlify

1. Make the upload folder. `run_pipeline.py` also does this at the end.

```powershell
.venv\Scripts\python build_netlify.py
```

2. Log in to Netlify, open https://app.netlify.com/drop and drag the **`netlify_site`** folder onto the page.
   Upload only this folder, not the whole project.

After any change to `website/` or the results, build the folder again and upload it again.
Netlify's folder upload cannot run Python, so there the result files are read directly and the trained
Random Forest runs in the visitor's browser (`website/source.js`). A test checks that it gives the same answers as Python.

## Where each subject is

| Subject | Code | Website page | Output |
|---|---|---|---|
| Big Data | `pipeline/s1_ingest.py`, `pipeline/s2_aggregate.py` | Big Data, Dashboard | `data/parquet/`, `results/ingest.json`, `results/incidents.json` |
| Testing of Hypothesis | `pipeline/s3_statistics.py` | Statistics | `results/statistics.json`, charts |
| AI/ML | `pipeline/s4_ml.py`, `pipeline/features.py` | AI/ML | `results/ml.json`, `models/` |
| ISM | `pipeline/s5_ism.py`, `docs/ISM_POLICY.md` | ISM | `results/ism.json`, `results/evidence_sha256.txt` |

```
raw logs -> s1 parse (Spark) -> Parquet -> s2 aggregate (Spark) -> s3 statistics --+
                                                    |                              +-> results/*.json -> FastAPI -> website
                                                    +-----------> s4 ML -> s5 ISM -+
```

## Data

| Dataset | Kind | Records | Used for |
|---|---|---|---|
| [Loghub OpenSSH](https://zenodo.org/records/8196385) (CC BY 4.0) | Real | 655,147 | Spark, statistics, incidents |
| [UCI Internet Firewall Data, id 542](https://archive.ics.uci.edu/dataset/542/internet+firewall+data) | Real | 65,532 | Firewall analysis only |
| [AIT Log Data Set V2.0](https://zenodo.org/records/5789064), russellmitchell, DNS log (CC BY-NC-SA 4.0) | **Simulated** | 275,900 | Labelled ML evaluation |

The AIT zip is 7.1 GB. `pipeline/remote_zip.py` reads only the files we need from it.

## Common problems

| Problem | Fix |
|---|---|
| `Run first: python pipeline/setup_java.py` | Run that command once |
| `getSubject is not supported` | Spark picked up Java 24. Start scripts through this project, which uses Java 21 |
| Website says results could not be loaded | Run the pipeline, then restart the website |
| Port 8000 is busy | Add `--port 8010` and open http://localhost:8010 |

The documents in `docs/` are also available as Word files. To rebuild those after editing:
`.venv\Scripts\python docs\build_docx.py`
