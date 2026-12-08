# Wine MLOps — U1 + U2

Random Forest modelis pagal 13 cheminių požymių priskiria vyną vienai iš trijų klasių.
Duomenys — `sklearn.datasets.load_wine` (178 įrašai, 142 mokymui, 36 testui).

Projektas: DVC pipeline'as `prepare → hpo → train → evaluate → register` (U1: `prepare → train → evaluate`), MLflow serveris lokaliame
kind klasteryje (PostgreSQL + artefaktų PVC) ir inferencijos Docker vaizdas GHCR.

- Karkasas perimtas iš https://github.com/UPovilas/mlops-u1 (tag `u2-final`); U1/U2 ataskaitos ir matavimai — ten
- Reikalavimai: [docs/requirements.md](docs/requirements.md)

## Ko reikia

- macOS (arm64) arba Linux, Docker (rekomenduoju ≥8 GB RAM Docker'iui)
- Git, Python 3.12, [uv](https://docs.astral.sh/uv/), kind 0.33.0, Trivy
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
   CSV sugeneruojamas iš scikit-learn, patikrinamas pagal `.dvc` MD5 ir įkeliamas į remote.

2. Klasteris ir MLflow:

   ```bash
   bash scripts/cluster.sh up
   ```

   Sukuriamas kind klasteris `propaganda`, namespace `propaganda`, PostgreSQL ir MLflow.
   Komandą galima kartoti — PVC ir duomenys išlieka.

3. Atskirame terminale paleisti port-forward ir palikti veikti:

   ```bash
   bash scripts/cluster.sh forward
   ```

4. Mokymai (trys run'ai: 10 medžių / gylis 2, 50 / 4, 100 / neribotas):

   ```bash
   export MLFLOW_TRACKING_URI=http://127.0.0.1:5002
   uv run --frozen python scripts/wait-mlflow.py
   uv run --frozen python scripts/experiments.py
   uv run --frozen dvc push
   ```

Jei projektas gautas ZIP archyvu (be `.git`), prieš 1 žingsnį paleisti `git init -b main`.

## Kur žiūrėti rezultatus

| Kas | Kur |
|---|---|
| MLflow UI | http://127.0.0.1:5002, eksperimentas `propaganda` |
| Run'ų sąrašas su parametrais ir metrikomis | `docs/runs.json` |
| Paskutinio `dvc repro` metrikos | `metrics.json` |
| Klasterio būsena | `bash scripts/cluster.sh status` |

## Portai ir prisijungimai

| Paslauga | Adresas | Saugykla |
|---|---|---|
| MLflow | `127.0.0.1:5002` → Service `mlflow:5000` | PVC `mlflow-artifacts` (`/mlflow/artifacts`) |
| PostgreSQL | `postgres:5432`, tik klasterio viduje | PVC `postgres-data` |
| Kubernetes API | `.state/kubeconfig` | — |

- MLflow be autentifikacijos; port-forward klauso tik `127.0.0.1`.
- PostgreSQL slaptažodis sugeneruojamas per `cluster.sh up` ir laikomas Kubernetes
  Secret `postgres` bei `.state/cluster/postgres.env` (failas ne Git'e). Esamai DB jo nekeisti.
- Ištrynus Pod'ą duomenys išlieka; ištrynus visą kind klasterį — dingsta.

## Pipeline ir parametrai

```bash
uv run --frozen dvc repro
uv run --frozen dvc status
```

`params.yaml` — padalijimo ir modelio parametrai, `dvc.lock` — jų reikšmės ir failų hash'ai.
Git saugo kodą ir `.dvc` pointer'ius, DVC — CSV ir `model.pkl`, `uv.lock` — Python versijas.

Pakeitus `hpo.n_trials` ar HPO ribas persileidžia `hpo`, `train`, `evaluate`, `register`; `prepare` praleidžiamas.
(U2: `n_estimators` ir `max_depth` parenka HPO į `models/best_params.json`, ne `params.yaml`.)
Pakeitus tik `MLFLOW_TRACKING_URI`, DVC nieko neperskaičiuoja — tada `dvc repro --force`.

## Istorinio run'o atkūrimas

```bash
uv run --frozen python scripts/reproduce.py RUN_ID
```

Kiekvienas run'as MLflow turi `provenance.json` ir `source.tar.gz` (kodas, parametrai,
duomenys, `uv.lock`). Skriptas patikrina kodo ir duomenų SHA256, laikiname kataloge
paleidžia tą versiją su jos `uv.lock`, palygina keturias metrikas ir išmatuoja laiką.
Esami failai nepakeičiami, naujas run'as gauna žymą `reproduces`.

## Docker vaizdas

```bash
uv run --frozen python scripts/build-image.py
uv run --frozen python scripts/scan-image.py
```

`docker/Dockerfile` — inferencijos CLI: nuskaito JSON, išveda prognozes ir baigia darbą.
Viduje modelis ir ta pati scikit-learn versija kaip mokant, vartotojas `10001`.
Be argumentų naudoja `examples/propaganda.json`; savo failui:

```bash
docker run --rm --network none -v /absolute/path/input.json:/input.json:ro IMAGE --input /input.json
```

Publikuotas vaizdas ir jo digest — `docs/publication.json`.

## Patikros ir publikavimas

```bash
uv run --frozen python scripts/verify.py
uv run --frozen python scripts/verify-persistence.py
uv run --frozen python scripts/package.py
uv run --frozen python scripts/verify-fresh-start.py
uv run --frozen python scripts/reports.py
```

- `verify.py` — DVC, run'ai klasteryje, modelio parsisiuntimas, reprodukcija, konteineris
- `verify-persistence.py` — perkuria MLflow ir PostgreSQL Pod'us ir lygina run'o duomenis
- `verify-fresh-start.py` — pilnas paleidimas švarioje projekto kopijoje su tuščiu DVC remote
- `reports.py` — atnaujina `docs/` ataskaitas iš patikrų rezultatų

`bash scripts/publish.sh` (tik su švaria Git būsena) pakartoja mokymus, sukuria ir
nuskenuoja `sha-<commit>` vaizdą ir įkelia jį į GHCR. `scripts/package.py` sukuria
`dist/propaganda.zip` be aplinkos, cache ir prisijungimų.

## U2: registras, Job, API, CI/CD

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
Gyvas keitimas: pakeisti `params.yaml` (pvz. `hpo.n_trials` ar `gate.min_accuracy`) ir paleisti tą pačią komandą.

**API:**
```bash
.state/bin/kubectl --kubeconfig .state/kubeconfig -n propaganda port-forward svc/propaganda-api 8000:80
curl localhost:8000/health
curl -X POST localhost:8000/predict -H "Content-Type: application/json" -d @examples/propaganda.json
```
Modelis: `models:/propaganda-classifier@champion`, kraunamas starto metu.

**Apkrovos testas ir HPA:** `bash scripts/cluster.sh load` (Locust Job klasteryje, 40 vartotojų,
HPA 1–3 Pod'ai). Lokalus variantas per port-forward:
`uv run locust -f scripts/locustfile.py --headless -u 10 -r 10 -t 30s -H http://localhost:8000`.

**CI/CD:** `.github/workflows/ci.yml` (ruff, pytest, GHCR) ir `cd.yml` (self-hosted runner:
`dvc update` iš Zenodo, Job su kokybės vartu, API atnaujinimas).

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
`trial-N`, `tfidf-lr-…`), Models → `propaganda-classifier` (`@champion`). U2 matavimai: `mlops-u1` repo, `docs/load/`.

## Struktūra

```
src/       prepare, hpo, train, evaluate, quality_gate, register, serve (API), predict
scripts/   klasteris, eksperimentai, reprodukcija, patikros, publikavimas
docker/    inferencijos ir MLflow Dockerfile'ai
k8s/       kind, namespace, PostgreSQL, MLflow, API + HPA, mokymo ir Locust Job'ai
tests/     pytest (CI)
.github/   CI ir CD workflow'ai
docs/      reikalavimai, ataskaita, matavimai
```

Naudota kurso medžiaga: [docs/sources.md](docs/sources.md).
