"""Run every stage in order:  .venv\\Scripts\\python run_pipeline.py

Use --skip-download when data/raw is already filled.
"""
import subprocess
import sys
import time
from pathlib import Path

STAGES = ["setup_java.py", "s0_download.py", "s1_ingest.py", "s2_aggregate.py",
          "s3_statistics.py", "s4_ml.py", "s5_ism.py"]

if "--skip-download" in sys.argv:
    STAGES = STAGES[2:]

for stage in STAGES:
    print(f"\n===== {stage} =====", flush=True)
    started = time.time()
    script = Path(__file__).parent / "pipeline" / stage
    subprocess.run([sys.executable, "-X", "utf8", str(script)], check=True)
    print(f"----- {stage} finished in {time.time() - started:.0f} s", flush=True)

# Keep the Netlify folder in step with the new results
subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).parent / "build_netlify.py")], check=True)
