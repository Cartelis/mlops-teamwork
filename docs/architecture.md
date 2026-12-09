# Architektūra

Viena sistema lokaliame kind klasteryje `propaganda`: duomenys → mokymas → registras → inferencija →
stebėsena.

```mermaid
flowchart LR
  ZEN[Zenodo: PTC v2] -->|dvc import-url, MD5| DVC[DVC: prepare → hpo → train → evaluate]

  subgraph GitHub
    CI[CI: ruff, pytest, Trivy] -->|propaganda-api:sha| GHCR[(GHCR)]
  end
  CI -->|sėkmė| CD[CD: self-hosted runneris]

  subgraph kind["kind klasteris"]
    subgraph propaganda["namespace propaganda"]
      JOB[Mokymo Job: HPO, train, evaluate, vartas, register]
      MLF[MLflow] --- PG[(PostgreSQL, PVC)]
      MLF --- ART[(Artefaktai, PVC)]
      API[propaganda-api + HPA 1–3]
      LOC[Locust Job]
    end
    subgraph monitoring["namespace monitoring"]
      PROM[Prometheus] --> GRAF[Grafana]
      PROM --> ALR[4 alert'ai]
    end
  end

  CD -->|train vaizdas, Job| JOB
  JOB -->|params, metrikos, modelis| MLF
  MLF -->|models:/propaganda-classifier@champion| API
  CD -->|set image| API
  USER[Naudotojas] -->|POST /predict| API
  LOC --> API
  API -->|/metrics| PROM
  DRIFT[scripts/drift.py: Evidently, PSI] --> AGENT[agents/: LangGraph agentas]
  AGENT -->|po žmogaus patvirtinimo: register, rollout restart| API
```

## Komponentai

| Komponentas | Vieta | Prieiga | Failai |
|---|---|---|---|
| Duomenys | Zenodo → `data/raw/` | `uv run dvc update data/raw/datasets-v2.tgz.dvc` | `data/raw/datasets-v2.tgz.dvc` |
| Pipeline'as | lokaliai arba Job'e | `uv run dvc repro` | `dvc.yaml`, `params.yaml`, `src/` |
| MLflow + registras | `propaganda` | `127.0.0.1:5002` | `k8s/mlflow.yaml`, `k8s/postgres.yaml` |
| Mokymo Job | `propaganda` | `bash scripts/cluster.sh train` | `k8s/train-job.yaml`, `docker/Dockerfile.train` |
| Inferencijos API | `propaganda` | `127.0.0.1:8000` (port-forward į Service :80) | `src/serve.py`, `k8s/api.yaml`, `k8s/hpa.yaml` |
| Prometheus | `monitoring` | `127.0.0.1:9090` | `k8s/monitoring/` |
| Grafana | `monitoring` | `127.0.0.1:3000` | `k8s/monitoring/dashboard-configmap.yaml` |
| Apkrova | `propaganda` | `bash scripts/cluster.sh load` | `k8s/locust-job.yaml` |
| Dreifas | lokaliai | `uv run python scripts/drift.py` | `docs/drift/` |
| Agentas | lokaliai | `uv run python -m agents.mlops_agent` | `agents/` |
| CI / CD | GitHub Actions | — | `.github/workflows/ci.yml`, `cd.yml` |

## Srautai

1. **CD:** push į `main` → CI → CD: `dvc update` → train vaizdas → `kind load` → Job su kokybės vartu
   (F1 ≥ `gate.min_f1`) → `register` → API vaizdas `sha-<commit>` → `set image` → `rollout status`.
2. **Inferencija:** API starto metu įkelia `@champion` iš MLflow; `/predict`, `/health`, `/metrics`.
3. **Stebėsena:** ServiceMonitor renka `/metrics` kas 15 s → Grafana, alert'ai → `docs/runbook.md`.
4. **Dreifas:** `drift.py` → agentas → pertreniravimas → vartas → žmogaus patvirtinimas → diegimas.
5. **Rollback:** `@champion` → ankstesnė versija + `rollout restart`.

## Saugumas

- API: ne root (UID 10001), read-only failų sistema, resursų limitai.
- NetworkPolicy: į API tik iš `propaganda` ir `monitoring` namespace'ų; iš API — tik į MLflow ir DNS.
- Slaptažodžiai — K8s Secret'ai, generuojami į `.state/` (ne Git'e).
- CI: Trivy vartas (0 CRITICAL), SBOM.
