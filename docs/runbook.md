# Incidentų runbook — Propaganda API

Kiekvienam alert'ui (`k8s/monitoring/prometheus-rules.yaml`) ir kitiems incidentams: simptomas →
diagnostika → sprendimas → eskalacija. Alert'ų anotacija `runbook` rodo į atitinkamą skyrių.

Komandos — iš repo šaknies. Trumpinys:

```bash
k() { .state/bin/kubectl --kubeconfig .state/kubeconfig -n propaganda "$@"; }
```

Prieigos: `bash scripts/cluster.sh forward` (MLflow 5002), `bash scripts/cluster.sh forward-monitoring`
(Grafana 3000, Prometheus 9090), API: `k port-forward svc/propaganda-api 8000:80`.

---

## 1. PropagandaApiHighLatencyP95

**Simptomas:** `/predict` p95 > 50 ms ilgiau nei 1 min (NFR-9/10). Grafana vėlinimo panelis kyla.

**Diagnostika:**

```promql
histogram_quantile(0.95, sum(rate(propaganda_api_request_duration_seconds_bucket{endpoint="/predict"}[2m])) by (le))
```

```bash
k top pods                    # CPU prie limito (1 CPU)?
k get hpa propaganda-api      # replikos 3/3 (maksimumas)?
```

Grafana: palyginti pralaidumą ir paketo dydį (`propaganda_api_batch_size`) — dideli paketai lėtesni.

**Sprendimas:**
1. HPA < 3 ir CPU aukštas — palaukti, kol HPA pridės Pod'ų.
2. HPA 3/3 — padidinti `maxReplicas` `k8s/hpa.yaml`, `k apply -f k8s/hpa.yaml`.
3. Sumažintas `limits.cpu` — grąžinti `1` `k8s/api.yaml`, `k apply -f k8s/api.yaml`.
4. Vėlinimas atsirado po naujo modelio — rollback (7).

**Eskalacija:** p95 lieka > 50 ms po 2–4 žingsnių.

---

## 2. PropagandaApiHighErrorRate

**Simptomas:** 5xx dalis `/predict` > 1 % ilgiau nei 2 min.

**Diagnostika:**

```promql
sum(rate(propaganda_api_requests_total{endpoint="/predict",status=~"5.."}[5m]))
  / sum(rate(propaganda_api_requests_total{endpoint="/predict"}[5m]))
```

```bash
k logs deploy/propaganda-api --tail=100 | grep -iE "error|traceback"
curl -s 127.0.0.1:8000/health          # versija ir run_id
```

422 (tuščias tekstas, > 64 tekstų, > 2000 simbolių) — kliento klaida, į alert'ą neįeina.

**Sprendimas:**
1. Klaidos po naujo modelio ar vaizdo — rollback (7).
2. MLflow nepasiekiamas — `k get pods`, `k rollout restart deployment/mlflow`.
3. Patikrinti `/health` po pataisymo.

**Eskalacija:** klaidų dalis > 1 % po rollback.

---

## 3. PropagandaApiDown

**Simptomas:** nėra nė vieno gyvo `propaganda-api` target'o 1 min.

**Diagnostika:**

```bash
k get pods -l app=propaganda-api
k describe pod -l app=propaganda-api | tail -30   # Events
k get deploy propaganda-api                        # replicas: 0?
```

Prometheus → Status → Targets: ar `propaganda-api` target'as `DOWN`.

**Sprendimas:**
1. `replicas: 0` → `k scale deploy/propaganda-api --replicas=1`.
2. `ImagePullBackOff` — vaizdas neįkeltas į kind: `bash scripts/cluster.sh api`.
3. Pod'as kyla, bet nepraeina `readinessProbe` (`/health`) → 5.

**Eskalacija:** API nepasiekiamas po 1–3 žingsnių.

---

## 4. Dreifas

**Simptomas:** `PropagandaPredictionShift` — propagandos prognozių dalis > 80 % ilgiau nei 5 min
(test rinkinyje 31 %), arba `scripts/drift.py` rodo PSI > 0.25.

**Diagnostika:**

```promql
sum(rate(propaganda_predictions_total{label="1"}[15m])) / sum(rate(propaganda_predictions_total[15m]))
```

```bash
uv run python scripts/drift.py --current dev        # PTC dev straipsniai
uv run python scripts/drift.py --current shifted    # sintetinis dreifas
cat docs/drift/drift-dev.json                       # drift_detected, drifted_features, psi
```

Evidently ataskaita: `docs/drift/drift-report-<dev|shifted>.html`.

**Sprendimas:**
1. Įsitikinti, kad dreifas tikras, o ne apkrovos testas (Locust siunčia `examples/propaganda.json`).
2. Self-healing agentas (pertreniravimas, diegimas tik su žmogaus patvirtinimu):
   ```bash
   uv run python -m agents.mlops_agent --incident DR-<data> --current dev
   touch approvals/production.flag
   uv run python -m agents.mlops_agent --incident DR-<data> --current dev --approve
   ```
3. Po diegimo: F1 MLflow'e, `/health` versija, vėlinimas Grafana.

**Eskalacija:** agentas `blocked` (ne daugiau 3 pertreniravimų per dieną) arba `gate_failed`.
Auditas: `docs/agent/audit.log`.

---

## 5. Pod'as nulūžta

**Simptomas:** `CrashLoopBackOff`, `Error` arba `OOMKilled`.

**Diagnostika:**

```bash
k logs <pod> --previous | tail -40
k describe pod <pod> | grep -A5 "Last State"
```

Dažnos priežastys: MLflow nepasiekiamas starto metu (modelis kraunamas iš `MODEL_URI`); nėra
`@champion`; `OOMKilled` (limitas 768Mi); trūksta failo vaizde (`docker/Dockerfile`).

**Sprendimas:**
1. MLflow: `k rollout restart deployment/mlflow`, tada `k rollout restart deployment/propaganda-api`.
2. Nėra `@champion`: `bash scripts/cluster.sh train`.
3. OOM: padidinti `limits.memory` `k8s/api.yaml`.
4. Trūksta failo: pataisyti `docker/Dockerfile`, `bash scripts/cluster.sh api`.

**Eskalacija:** Pod'as nepasikelia → rollback (7).

---

## 6. Nukrito modelio kokybė / CD raudonas

**Simptomas:** CD workflow raudonas.

**Diagnostika:**

```bash
gh run list -w cd -L 5
gh run view <run-id> --log-failed | tail -40
```

| Log'e | Reiškia | Ką daryti |
|---|---|---|
| `gate: fail f1=… < threshold=…` | Naujo modelio F1 < `gate.min_f1` | Nieko diegti nereikia: `register` nevykdomas, `@champion` ir API nepasikeitė. Palyginti run'us MLflow |
| `failed to load image`, `input/output error`, `No space left` | Runnerio kompiuterio diskas pilnas | `docker system df`, `docker image prune -f`, `docker builder prune -af`, `docker exec propaganda-control-plane crictl rmi --prune`; Docker volume'ų neliesti. Tada Actions → `cd` → Re-run |
| Job'as laukia, runneris `offline` | Self-hosted runneris neveikia | `cd ~/actions-runner-team && ./run.sh` |

**Eskalacija:** CD raudonas ne dėl vartų.

---

## 7. Rollback

Modelis — `@champion` alias'as MLflow registre, ne Docker vaizdas, todėl `rollout undo` modelio
negrąžina. Rollback = alias'as atgal + Pod'ų perkrovimas (modelis kraunamas starto metu).

```bash
bash scripts/cluster.sh forward        # atskirame terminale
MLFLOW_TRACKING_URI=http://127.0.0.1:5002 uv run python -c "import mlflow; mlflow.MlflowClient().set_registered_model_alias('propaganda-classifier', 'champion', '<versija>')"
k rollout restart deployment/propaganda-api
k logs deploy/propaganda-api | grep 'startup complete'
```

Patikra: `/health` rodo grąžintos versijos `run_id`. Jei problema vaizde, ne modelyje:
`k rollout undo deployment/propaganda-api`.
