# Propagandos aptikimas naujienose — komandinis MLOps projektas

TF-IDF + logistinės regresijos modelis naujienų straipsnio sakinį priskiria klasei „propaganda" (1) arba „ne propaganda" (0).
Duomenys — Propaganda Techniques Corpus v2 (SemEval-2020 Task 11, Zenodo; 14 853 sakiniai, 11 882 mokymui, 2 971 testui).

Projektas: DVC pipeline'as `prepare → hpo → train → evaluate → register`, MLflow serveris
lokaliame kind klasteryje (PostgreSQL + artefaktų PVC, registras su `@champion` alias'u),
kokybės vartas (F1 ≥ 0.50), FastAPI inferencijos servisas klasteryje ir Docker vaizdas GHCR.
Dabartinis modelis: F1 0.55, precision 0.49, recall 0.63 (testo aibė).

- Karkasas perimtas iš https://github.com/UPovilas/mlops-u1 (tag `u2-final`); U1/U2 ataskaitos ir matavimai — ten
- Reikalavimai: [docs/requirements.md](docs/requirements.md)

## Ko reikia

- Linux, macOS (arm64) arba Windows su WSL2 (Ubuntu 24.04); Docker (rekomenduojama ≥8 GB RAM Docker'iui)
- Git, Python 3.12, [uv](https://docs.astral.sh/uv/), kind 0.33.0, Trivy, Helm
- GHCR publikavimui — GitHub CLI (`gh`)

kubectl atskirai diegti nereikia: `install-tools.sh` parsisiunčia v1.34.11 į `.state/bin/`
ir patikrina jo SHA256. Visos komandos vykdomos projekto šaknyje.

## Paleidimas nuo nulio

1. Priklausomybės, įrankiai ir duomenys:

   ```bash
   uv sync --frozen
   bash scripts/install-tools.sh
   uv run --frozen python scripts/bootstrap.py
   ```

   `bootstrap.py` sukuria DVC remote `../mlops-u1-dvc-store`. Jei jis tuščias,
   PTC archyvas parsiunčiamas iš Zenodo, patikrinamas pagal `.dvc` MD5 ir įkeliamas į remote.

2. Klasteris ir MLflow:

   ```bash
   bash scripts/cluster.sh up
   ```

   Sukuriamas kind klasteris `propaganda`, namespace `propaganda`, PostgreSQL, MLflow ir metrics-server (HPA).
   Komandą galima kartoti — PVC ir duomenys išlieka.

3. Atskirame terminale paleisti port-forward ir palikti veikti:

   ```bash
   bash scripts/cluster.sh forward
   ```

4. Mokymai (HPO su 10 bandymų → mokymas → įvertinimas → kokybės vartas F1 ≥ 0.50 → registras):

   ```bash
   export MLFLOW_TRACKING_URI=http://127.0.0.1:5002
   uv run --frozen python scripts/wait-mlflow.py
   uv run --frozen dvc repro
   uv run --frozen dvc push
   ```

5. Inferencijos API klasteryje (reikia `@champion` iš 4 žingsnio):

   ```bash
   bash scripts/cluster.sh api
   ```

   Sukuriamas vaizdas `propaganda-api:dev`, įkeliamas į kind, pritaikomi `k8s/api.yaml` ir `k8s/hpa.yaml`.
   Pakeitus `@champion`, tą pačią komandą paleisti iš naujo — Pod'as perkraus modelį. Patikra — skyriuje „API".

6. Stebėsena (Prometheus, Grafana, alert'ai):

   ```bash
   bash scripts/cluster.sh monitoring
   ```

   Įdiegia kube-prometheus-stack į namespace `monitoring`, ServiceMonitor, 4 alert'ų taisykles ir Grafana
   dashboard'ą „Propaganda API". Grafana slaptažodis sugeneruojamas ir laikomas Secret `grafana-admin`
   bei `.state/cluster/grafana.env` (ne Git'e). Prieš tai turi veikti API (5 žingsnis).
   Prieigai atskirame terminale: `bash scripts/cluster.sh forward-monitoring`.

Jei projektas gautas ZIP archyvu (be `.git`), prieš 1 žingsnį paleisti `git init -b main`.

## Kur žiūrėti rezultatus

| Kas | Kur |
|---|---|
| MLflow UI | http://127.0.0.1:5002, eksperimentas `propaganda` |
| HPO bandymai ir geriausi parametrai | MLflow run'as `hpo` (+ `trial-N`), `models/best_params.json` |
| Paskutinio `dvc repro` metrikos ir run'as | `metrics.json`, `models/run.json` |
| Klasterio būsena | `bash scripts/cluster.sh status` |
| Grafana dashboard „Propaganda API" | http://127.0.0.1:3000 (admin, slaptažodis `.state/cluster/grafana.env`) |
| Prometheus targets ir alert'ai | http://127.0.0.1:9090/targets, http://127.0.0.1:9090/alerts |

## Portai ir prisijungimai

| Paslauga | Adresas | Saugykla |
|---|---|---|
| MLflow | `127.0.0.1:5002` → Service `mlflow:5000` | PVC `mlflow-artifacts` (`/mlflow/artifacts`) |
| API | `127.0.0.1:8000` → Service `propaganda-api:80` (port-forward, žr. „API") | — |
| PostgreSQL | `postgres:5432`, tik klasterio viduje | PVC `postgres-data` |
| Kubernetes API | `.state/kubeconfig` | — |
| Grafana | `127.0.0.1:3000` → Service `kps-grafana:80` (namespace `monitoring`) | — |
| Prometheus | `127.0.0.1:9090` → `kps-kube-prometheus-stack-prometheus` | — |

- MLflow be autentifikacijos; port-forward klauso tik `127.0.0.1`.
- PostgreSQL slaptažodis sugeneruojamas per `cluster.sh up` ir laikomas Kubernetes
  Secret `postgres` bei `.state/cluster/postgres.env` (failas ne Git'e). Esamai DB jo nekeisti.
- Ištrynus Pod'ą duomenys išlieka; ištrynus visą kind klasterį — dingsta.

## Pipeline ir parametrai

```bash
uv run --frozen dvc repro
uv run --frozen dvc status
```

`params.yaml` — sakinių filtro, padalijimo, HPO ribų ir kokybės varto parametrai, `dvc.lock` — jų reikšmės ir failų hash'ai.
Git saugo kodą ir `.dvc` pointer'ius, DVC — PTC archyvą, apdorotus CSV ir `model.pkl`, `uv.lock` — Python versijas.

Pakeitus `hpo.n_trials` ar HPO ribas persileidžia `hpo`, `train`, `evaluate`, `register`; `prepare` praleidžiamas.
`C`, `ngram_max`, `max_features` ir `min_df` parenka HPO į `models/best_params.json`, ne `params.yaml`.
Pakeitus tik `MLFLOW_TRACKING_URI`, DVC nieko neperskaičiuoja — tada `dvc repro --force`.

## Istorinio run'o atkūrimas

```bash
uv run --frozen python scripts/reproduce.py RUN_ID
```

Kiekvienas run'as MLflow turi `provenance.json` ir `source.tar.gz` (kodas, parametrai,
duomenys, `uv.lock`). Skriptas patikrina kodo ir duomenų SHA256, laikiname kataloge
paleidžia tą versiją su jos `uv.lock`, palygina keturias metrikas ir išmatuoja laiką.
Esami failai nepakeičiami, rezultatas — `docs/reproduction.json`.
`RUN_ID` paskutiniam run'ui — `models/run.json`.

## Docker vaizdas

`docker/Dockerfile` — inferencijos API (FastAPI + uvicorn, portas 8000), vartotojas `10001`.
Starto metu modelį kraunasi iš MLflow (`MODEL_URI`, numatytai `models:/propaganda-classifier@champion`).
Klasteryje sukuriamas ir paleidžiamas per `bash scripts/cluster.sh api`;
CI (`.github/workflows/ci.yml`) jį sukuria ir įkelia į GHCR kaip `sha-<commit>`.

Offline prognozė su lokaliu modeliu (be MLflow ir Docker):

```bash
uv run --frozen python src/predict.py --input examples/propaganda.json --model models/model.pkl
```

> `scripts/build-image.py` ir `scan-image.py` dar pritaikyti senam CLI vaizdui
> (`build-image.py` laukia, kad konteineris išvestų prognozes ir baigtųsi) — kol nepataisyti, nenaudoti.

## Patikros ir publikavimas

```bash
uv run --frozen python scripts/package.py
uv run --frozen python scripts/verify-fresh-start.py
```

- `verify-fresh-start.py` — pilnas paleidimas švarioje projekto kopijoje su tuščiu DVC remote
- `package.py` — sukuria `dist/propaganda.zip` be aplinkos, cache ir prisijungimų

> `scripts/verify-persistence.py` (perkuria MLflow ir PostgreSQL Pod'us ir lygina run'o duomenis) dar skaito
> U1 `docs/runs.json` ir `bash scripts/publish.sh` kviečia `build-image.py` — kol nepataisyti, nenaudoti.

## Registras, Job, API, CI/CD

Prieš visa tai: klasteris pakeltas (`bash scripts/cluster.sh up`), MLflow pasiekiamas
per `bash scripts/cluster.sh forward` (atskirame terminale) ir
`export MLFLOW_TRACKING_URI=http://127.0.0.1:5002`.

**Pipeline lokaliai:** `uv run dvc repro` — `prepare → hpo → train → evaluate → register`
(`register` = `quality_gate.py && register.py`). Parametrai ir vartų slenkstis — `params.yaml`.

**Mokymas klasteryje (Job):**
```bash
bash scripts/cluster.sh train
```
`params.yaml` patenka per ConfigMap `train-params`, MLflow adresas per ConfigMap
`train-config`, prisijungimai per Secret `mlflow-auth` (reikšmės `.state/`, ne Git'e).
Gyvas keitimas: pakeisti `params.yaml` (pvz. `hpo.n_trials` ar `gate.min_f1`) ir paleisti tą pačią komandą.

**API:**
```bash
bash scripts/cluster.sh api
.state/bin/kubectl --kubeconfig .state/kubeconfig -n propaganda port-forward svc/propaganda-api 8000:80
curl localhost:8000/health
curl -X POST localhost:8000/predict -H "Content-Type: application/json" -d @examples/propaganda.json
```
Modelis: `models:/propaganda-classifier@champion`, kraunamas starto metu.
Įvestis — `{"texts": ["sakinys", ...]}`, atsakymas — kiekvienam sakiniui `label` (0/1) ir `propaganda_probability`.

**Apkrovos testas ir HPA:** `bash scripts/cluster.sh load` (Locust Job klasteryje, 40 vartotojų,
HPA 1–3 Pod'ai). Lokalus variantas per port-forward:
`uv run locust -f scripts/locustfile.py --headless -u 10 -r 10 -t 30s -H http://localhost:8000`.

**CI/CD:** `.github/workflows/ci.yml` (ruff, pytest, GHCR) ir `cd.yml` (self-hosted runner:
`dvc update` iš Zenodo, Job su kokybės vartu, API atnaujinimas). Raudonas paleidimas:
`params.yaml` → `gate.min_f1: 0.99` (F1 ≈ 0.55 < 0.99, `register` nulūžta, `@champion` nesikeičia).

**Raudonas paleidimas (vartai):** `params.yaml` → `gate.min_f1: 0.99` → `bash scripts/cluster.sh train`
→ `gate: fail f1=0.5498 < threshold=0.9900`, Job `Failed`, `register.py` nepaleidžiamas,
`@champion` nesikeičia. Po to grąžinti `gate.min_f1: 0.50`.

**Rollback** (modelis = `@champion` alias'as, ne vaizdas; `rollout undo` modelio negrąžintų).
Antrame terminale `bash scripts/cluster.sh forward`, tada:
```bash
MLFLOW_TRACKING_URI=http://127.0.0.1:5002 uv run python -c "import mlflow; mlflow.MlflowClient().set_registered_model_alias('propaganda-classifier', 'champion', '<versija>')"
.state/bin/kubectl --kubeconfig .state/kubeconfig -n propaganda rollout restart deployment/propaganda-api
.state/bin/kubectl --kubeconfig .state/kubeconfig -n propaganda logs deploy/propaganda-api | grep 'startup complete'
```

**Kur žiūrėti:** MLflow UI http://127.0.0.1:5002 — Experiments `propaganda` (run'ai `hpo` su
`trial-N`, `tfidf-lr-…`), Models → `propaganda-classifier` (`@champion`).

## Stebėsena ir alert'ai

API eksportuoja Prometheus metrikas `/metrics` (`propaganda_api_requests_total`,
`propaganda_api_request_duration_seconds`, `propaganda_predictions_total`, `propaganda_api_batch_size`).
Prometheus jas renka kas 15 s per ServiceMonitor (`k8s/monitoring/servicemonitor.yaml`).

```bash
bash scripts/cluster.sh monitoring           # diegimas (vieną kartą)
bash scripts/cluster.sh forward-monitoring   # Grafana 3000, Prometheus 9090 (atskirame terminale)
bash scripts/cluster.sh load                 # apkrova, kad grafikai judėtų
```

Dashboard'as (`k8s/monitoring/dashboard-configmap.yaml`): pralaidumas, vėlinimas p50/p95/p99, klaidų dalis
(5xx/4xx), propagandos prognozių dalis (online dreifo proxy), Pod'ų skaičius (HPA).

Alert'ai (`k8s/monitoring/prometheus-rules.yaml`, matosi Prometheus UI → Alerts):

| Alert | Sąlyga | Demo |
|---|---|---|
| `PropagandaApiHighLatencyP95` | `/predict` p95 > 50 ms 1 min | Locust su dideliais tekstais + `limits.cpu: 200m` |
| `PropagandaApiHighErrorRate` | 5xx dalis > 1 % 2 min | — |
| `PropagandaApiDown` | nėra veikiančio Pod'o 1 min | `kubectl -n propaganda scale deploy/propaganda-api --replicas=0` |
| `PropagandaPredictionShift` | propagandos prognozių dalis > 80 % 5 min | — |

Įrodymai: `docs/evidence/alert_firing_propaganda_api_down.png`, `docs/evidence/alert_firing_propaganda_api_high_latency_p95.png`.

Ką daryti suveikus alert'ui — [docs/runbook.md](docs/runbook.md).

## Dreifas ir self-healing agentas

```bash
uv run python scripts/drift.py --current dev       # PTC dev straipsniai
uv run python scripts/drift.py --current shifted   # sintetinis dreifas
```

Rezultatai — `docs/drift/` (JSON ir Evidently HTML). Agentas (`agents/`): dreifas → pertreniravimas →
kokybės vartas → žmogaus patvirtinimas → diegimas:

```bash
uv run python -m agents.mlops_agent --incident DR-001 --current shifted
touch approvals/production.flag
uv run python -m agents.mlops_agent --incident DR-001 --current shifted --approve
```

## Dokumentacija

| Dokumentas | Turinys |
|---|---|
| [docs/requirements.md](docs/requirements.md) | FR, NFR, versijų istorija |
| [docs/traceability.md](docs/traceability.md) | Atsekamumo matrica: NFR → testas → būsena |
| [docs/architecture.md](docs/architecture.md) | Architektūros diagrama ir komponentai |
| [docs/model-card.md](docs/model-card.md) | Model card (8 skyriai) |
| [docs/governance.md](docs/governance.md) | EU AI Act rizikos klasifikacija, rizikų mažinimas |
| [docs/runbook.md](docs/runbook.md) | Incidentų runbook |
| [docs/cost-analysis.md](docs/cost-analysis.md) | GCP kaštų analizė |
| [docs/sources.md](docs/sources.md) | Duomenys, licencija, kurso medžiaga |

## Kas demoja ką

| # | Kas | Dalis | Rodo |
|---|---|---|---|
| 1 | **Nojus** | Problema, NFR, atsekamumo matrica | `docs/requirements.md` (problema, stakeholderiai), 2–3 NFR su matavimais (p95 7 ms, F1 vartas 0.50), `docs/traceability.md` |
| 2 | **Povilas** | Architektūra | `docs/architecture.md` diagrama: Zenodo → DVC → MLflow → API → Prometheus/Grafana → agentas |
| 3 | **Povilas** | Duomenys → mokymas → registras → CD | `dvc.yaml`, MLflow UI (`hpo` run'as, `@champion`), GitHub Actions: CD žalias ir **raudonas** (48280207260, `gate: fail`), **rollback** (`@champion` v3 → v2, `/health` rodo v2) |
| 4 | **Deividas** | Inferencija + stebėsena | `curl /predict`, `bash scripts/cluster.sh load`, Grafana dashboard (RPS, p95, HPA 1 → 3 Pod'ai) |
| 5 | **Deividas** | Alert'ai + runbook | `kubectl -n propaganda scale deploy/propaganda-api --replicas=0` → `PropagandaApiDown` Pending → Firing; `docs/runbook.md` §3 |
| 6 | **Nojus** | Saugumas | CI Trivy vartas + artefaktas `security-reports`, `securityContext` (non-root), NetworkPolicy: attacker Pod → timeout |
| 7 | **Nojus** | Dreifas + self-healing agentas | `drift.py --current shifted` → Evidently HTML; agentas `pending_approval` → `touch approvals/production.flag` → `deployed`, `/health` versija pasikeičia |
| 8 | **Povilas** | Governance | `docs/model-card.md` (8 skyriai), EU AI Act klasifikacija (`docs/governance.md`) |
| 9 | **Deividas** | GCP kaštai + išvados | `docs/cost-analysis.md`: Cloud Run 63.81 $ vs VM + kind 112.60 $ vs GKE 116.97 $, šalto starto išlyga |
| | **visi** | Klausimai + live edit | žr. „Svetimas failas" |
## Struktūra

```
src/       prepare, hpo, train, evaluate, quality_gate, register, serve (API), predict
scripts/   klasteris, duomenys (bootstrap), reprodukcija, patikros, vaizdas, publikavimas
docker/    inferencijos API, mokymo ir MLflow Dockerfile'ai
k8s/       kind, namespace, PostgreSQL, MLflow, API + HPA, mokymo ir Locust Job'ai, monitoring/ (Prometheus, Grafana, alert'ai)
tests/     pytest (CI)
agents/    self-healing agentas
.github/   CI ir CD workflow'ai
docs/      reikalavimai, atsekamumas, architektūra, model card, governance, runbook, kaštai, dreifas
```

Naudota kurso medžiaga: [docs/sources.md](docs/sources.md).
