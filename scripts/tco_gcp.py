"""GCP cost estimate for this system, three deployment options (no GCP account needed).

Prices: docs/cost/prices.json, copied by hand from the GCP pricing calculator (region + date inside).
Load: our own measurements (Locust p50, HPA replicas, MLflow/DVC storage size) passed as arguments.

uv run python scripts/tco_gcp.py --requests 1000000 --avg-replicas 1.5 --p50-ms 9 --storage-gb 5
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOURS = 730  # hours per month
SECONDS = HOURS * 3600


def load_prices():
    prices = json.loads((ROOT / "docs/cost/prices.json").read_text())
    missing = [key for key, value in prices.items() if value is None]
    if missing:
        raise SystemExit(f"Fill docs/cost/prices.json from the GCP calculator first: {missing}")
    return prices


def vm_kind(p, a):
    """Today's architecture as is: one e2-standard-4 VM running kind (API, MLflow, Postgres, Prometheus)."""
    machine = p["e2_standard_4_hour"] * HOURS * (p["spot_factor"] if a.spot else 1)
    disk = p["pd_balanced_gb_month"] * (50 + a.storage_gb)
    return {"compute": machine, "storage": disk, "managed": 0.0}


def gke(p, a):
    """GKE Standard (zonal): API pods on e2-standard-2 nodes, MLflow backend in Cloud SQL, artifacts in GCS."""
    nodes = max(1.0, a.avg_replicas * a.pod_vcpu / 1.5)  # ~1.5 allocatable vCPU per e2-standard-2 node
    compute = (nodes + 1) * p["e2_standard_2_hour"] * HOURS * (p["spot_factor"] if a.spot else 1)  # +1 node: MLflow, Prometheus
    management = max(0.0, p["gke_cluster_hour"] * HOURS - p["gke_free_tier_month"])
    return {"compute": compute, "storage": p["gcs_standard_gb_month"] * a.storage_gb,
            "managed": management + p["cloudsql_postgres_small_month"]}


def cloud_run(p, a):
    """API on Cloud Run (pay per request, scales to zero); MLflow on a small always-on VM + Cloud SQL + GCS."""
    busy_seconds = a.requests * a.p50_ms / 1000
    api = busy_seconds * (p["cloud_run_vcpu_second"] * 1 + p["cloud_run_gib_second"] * 1) \
        + a.requests / 1e6 * p["cloud_run_million_requests"]
    mlflow_vm = p["e2_standard_2_hour"] * HOURS
    return {"compute": api + mlflow_vm, "storage": p["gcs_standard_gb_month"] * a.storage_gb,
            "managed": p["cloudsql_postgres_small_month"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=float, default=1_000_000, help="/predict calls per month")
    parser.add_argument("--avg-replicas", type=float, default=1.0, help="average API pods (HPA)")
    parser.add_argument("--pod-vcpu", type=float, default=0.1, help="CPU request per API pod (k8s/api.yaml)")
    parser.add_argument("--p50-ms", type=float, default=10.0, help="/predict p50 latency (Locust)")
    parser.add_argument("--storage-gb", type=float, default=5.0, help="MLflow artifacts + DVC cache")
    parser.add_argument("--spot", action="store_true", help="Spot VMs where possible")
    args = parser.parse_args()
    prices = load_prices()

    options = {}
    for name, estimate in [("vm-kind", vm_kind), ("gke", gke), ("cloud-run", cloud_run)]:
        parts = {key: round(value, 2) for key, value in estimate(prices, args).items()}
        total = round(sum(parts.values()), 2)
        options[name] = {**parts, "total_month": total, "per_million_requests": round(total / args.requests * 1e6, 2)}
    report = {"inputs": vars(args), "prices": {k: prices[k] for k in ("region", "currency", "date")}, "options": options,
              "cheapest": min(options, key=lambda name: options[name]["total_month"])}
    out = ROOT / "docs/cost/tco.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
