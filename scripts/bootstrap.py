import hashlib
import subprocess
import sys
import os
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1]
dvc = str(Path(sys.executable).with_name("dvc"))
remote = Path(os.environ.get("DVC_STORE", root.parent / "mlops-u1-dvc-store"))
# remote = root.parent / "mlops-u1-dvc-store"
remote.mkdir(exist_ok=True)
subprocess.run([dvc, "remote", "modify", "--local", "local", "url", str(remote)], cwd=root, check=True)
raw = root / "data/raw/datasets-v2.tgz"
if not raw.exists():
    restored = subprocess.run([dvc, "pull", "data/raw/datasets-v2.tgz.dvc"], cwd=root, capture_output=True, text=True)
    if restored.returncode:
        subprocess.run([dvc, "update", "data/raw/datasets-v2.tgz.dvc"], cwd=root, check=True)  # Zenodo
expected = yaml.safe_load((root / "data/raw/datasets-v2.tgz.dvc").read_text())["outs"][0]["md5"]
if hashlib.md5(raw.read_bytes()).hexdigest() != expected:
    raise SystemExit("PTC archive differs from the versioned DVC pointer.")
subprocess.run([dvc, "push", "data/raw/datasets-v2.tgz.dvc"], cwd=root, check=True)
print(f"Data verified; local DVC remote: {remote}")