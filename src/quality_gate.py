"""Quality gate: stop the pipeline (exit 1) before register.py if the model is not good enough."""
import json
import sys

from common import ROOT, params


def main():
    f1 = json.loads((ROOT / "metrics.json").read_text())["f1"]
    threshold = params()["gate"]["min_f1"]
    if f1 < threshold:
        print(f"gate: fail f1={f1:.4f} < threshold={threshold:.4f}")
        sys.exit(1)
    else:
        print(f"gate: pass f1={f1:.4f} >= threshold={threshold:.4f}")


if __name__ == "__main__":
    main()
