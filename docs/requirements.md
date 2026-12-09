# Reikalavimai — v1.5

Problema: naujienų straipsnio sakinį klasifikuoti į „propaganda" (1) arba „ne propaganda" (0), kad turinio
moderatoriai ir faktų tikrintojai greičiau rastų peržiūrėtinus sakinius (modelis siūlo, sprendžia žmogus).
Duomenys: Propaganda Techniques Corpus v2 (SemEval-2020 Task 11, Zenodo, CC BY 4.0), 371 straipsnis →
14 853 sakiniai (≥ 3 žodžiai), 31 % propaganda. Mokymas CPU, TF-IDF + logistinė regresija.

## Funkciniai reikalavimai

| ID | Reikalavimas | Patikra |
|---|---|---|
| FR-1 | Iš straipsnių ir propagandos fragmentų paruošti sakinių 0/1 rinkinį (stratifikuotas train/test 80/20), apmokyti ir įvertinti modelį. | DVC stage'ai `prepare`, `train`, `evaluate`; `metrics.json`; `tests/test_prepare.py`. |
| FR-2 | Parametrus, metrikas, modelį ir kilmę (Git commit, duomenų ir kodo SHA256, seed'ai) siųsti į komandos klasterio MLflow. | Eksperimentas `propaganda`; run'o žymos `git_commit`, `data_sha256`, `source_sha256`, `seed.*`. |
| FR-3 | Atkurti pasirinktą istorinį run'ą. | `scripts/reproduce.py`: kodo ir duomenų hash'ai, istorinis `uv.lock`, metrikų palyginimas. |
| FR-4 | Pateikti inferencijos Docker vaizdą (API) su fiksuotomis bibliotekų versijomis; netinkama įvestis atmetama. | `docker/Dockerfile`; tuščias sąrašas, tuščias ar per ilgas tekstas → 422 (`tests/test_serve.py`). |
| FR-5 | Hiperparametrų paieška kaip tėvinis MLflow run'as su ≥5 nested bandymais. | `src/hpo.py`, Optuna, 10 bandymų; tikslas — 3-fold stratifikuotas CV F1. |
| FR-6 | Įvertintas modelis registruojamas `propaganda-classifier`; `@champion` perkeliamas tik jei F1 ≥ dabartinio. | `src/register.py`; v1 → `@champion` (`champion_before=None`). |
| FR-7 | Mokymas vyksta K8s Job klasteryje; parametrai per ConfigMap, prisijungimai per Secret (ne Git'e). | `k8s/train-job.yaml`, `bash scripts/cluster.sh train`, Job `Complete`. |
| FR-8 | Inferencijos API klasteryje (`/health`, `/predict`) krauna `models:/propaganda-classifier@champion`; `/health` rodo modelio versiją ir run'ą. | `k8s/api.yaml`, `src/serve.py`, `bash scripts/cluster.sh api`. |
| FR-9 | CI: ruff + pytest + API vaizdo build/push į GHCR. | `.github/workflows/ci.yml`, žalias. |
| FR-10 | CD su kokybės vartu: blogas modelis neregistruojamas ir nediegiamas; rollback per `@champion`. | `.github/workflows/cd.yml`; CD žalias 48277688854 (v3), raudonas 48280207260 (`gate: fail`, nieko neregistruota), žalias 48281356795 (v4). Rollback v2 → v1 + `rollout restart` (README). |
| FR-11 | API eksportuoja Prometheus metrikas: užklausos pagal endpoint'ą ir statusą, vėlinimas, prognozės pagal klasę, paketo dydis. | `GET /metrics` + observe middleware su try/finally (5xx skaičiuojami); `tests/test_serve.py::test_metrics_endpoint`. |
| FR-12 | Prometheus renka API metrikas, Grafana rodo dashboard'ą (RPS, p50/p95 vėlinimas, klaidų dalis, prognozių pasiskirstymas, Pod'ų skaičius). | `k8s/monitoring/servicemonitor.yaml`, `k8s/monitoring/dashboard-configmap.yaml`; Prometheus → Status → Targets: `propaganda-api` UP; Grafana skydelyje yra duomenų. |
| FR-13 | ≥2 Prometheus alert'ai su aiškiomis slenkstinėmis reikšmėmis; abu parodyti būsenoje `firing`. | `k8s/monitoring/prometheus-rules.yaml`: `PropagandaApiHighLatencyP95` (p95 > 50 ms), `PropagandaApiHighErrorRate`, `PropagandaApiDown`, `PropagandaPredictionShift` (> 0.8). Būsena `firing` užfiksuota ekrano nuotraukomis (`Down`, `HighLatencyP95`). |
| FR-14 | Inferencijos GCP kainos analizė su 3 variantais ir pasirinkimo pagrindimu. | `docs/cost-analysis.md`; `scripts/tco_gcp.py`, `scripts/cost_report.py`; `docs/cost/*.json`. |
| FR-15 | Evidently dreifo ataskaita: test rinkinys vs nauji tekstai. | `scripts/drift.py`; `docs/drift/` (`dev` — dreifo nėra, `shifted` — dreifas). |
| FR-16 | Self-healing agentas: dreifas → pertreniravimas → kokybės vartas → žmogaus patvirtinimas → diegimas. | `agents/mlops_agent.py`, `agents/tools.py`, `tests/test_agent.py`. |
| FR-17 | Governance: model card, EU AI Act rizikos klasifikacija, runbook, architektūra. | `docs/model-card.md`, `docs/governance.md`, `docs/runbook.md`, `docs/architecture.md`. |

## Nefunkciniai reikalavimai

| ID | KPI | Išmatuota |
|---|---|---|
| NFR-1 | Istorinio run'o atkūrimas <120 s, kai Python paketai yra vietiniame uv cache. | Dar neišmatuota su PTC. |
| NFR-2 | Visų keturių atkurtų metrikų (F1, precision, recall, accuracy) skirtumas ≤1e-12. | Dar neišmatuota su PTC. |
| NFR-3 | Vienas TF-IDF + LogReg fit CPU <30 s. | 1.47 s (`train_seconds`, run `tfidf-lr-C0.599-ng1`). |
| NFR-4 | Perkūrus MLflow ir PostgreSQL Pod'us išlieka run'o metaduomenys ir artefaktų SHA256. | Dar neišmatuota su PTC. |
| NFR-5 | 100% pateikiamų run'ų turi parametrus, Git bazę, duomenų ir kodo SHA256. | Patikrintas 1 run'as (`b65810e1…`): visos žymos yra. |
| NFR-6 | Python 3.12, priklausomybės iš `uv.lock`, paleidimas atskiroje aplinkoje. | `uv sync --frozen`; „Paleidimas nuo nulio" (README) PASS. |
| NFR-7 | — | Panaikintas: CLI vaizdo nebėra, vaizdo reikalavimas — NFR-12. |
| NFR-8 | Publikavimo metu 0 CRITICAL Trivy radinių. | CI `trivy` job'as žalias (run 48280896623): 0 CRITICAL; ataskaita ir SBOM — CI artefaktas `security-reports`. |
| NFR-9 | `/predict` p95 ≤ 50 ms, 10 vienalaikių vartotojų. | **16 ms** (Locust per port-forward, 30 s, 921 užklausa, 0 klaidų; 2026-12-09). |
| NFR-10 | `/predict` p95 ≤ 50 ms, 40 vienalaikių vartotojų su HPA (1–3 Pod'ai). | **7 ms** (`bash scripts/cluster.sh load`: 120 s, 15 499 užklausos, 0 klaidų, 129 req/s); HPA 1 → 3 Pod'ai, kai CPU 234 % / 50 % (2026-12-09). |
| NFR-11 | Kokybės vartas: test F1 ≥ 0.50, kitaip `register` nulūžta ir CD raudonas. | Žalias: F1 0.5498 (`gate: pass`, CD 48281356795). Raudonas: `gate.min_f1: 0.99` → `gate: fail f1=0.5498 < threshold=0.9900`, Job `Failed`, CD 48280207260 raudonas. |
| NFR-12 | Inferencijos API vaizdas ≤500 MB, vartotojas ne root. | 465 MB rootfs (`du -sx --apparent-size /` konteineryje, `propaganda-api:sha-0df3ea910acd`); Docker `.Size` atskirai — 524 MB; UID 10001:10001. |
| NFR-13 | Metrikų atsiradimas: nuo pirmos užklausos iki duomenų Grafana ≤ 1 min (scrape interval 15 s). | `ServiceMonitor` `interval: 15s`; skydeliai rodo duomenis po Locust paleidimo. |
| NFR-14 | GCP mėnesio kaina dokumentuota trims variantams (vm-kind, gke, cloud-run), 1 mln. užklausų per mėnesį. | Bazė: cloud-run **63.81**, vm-kind **112.60**, gke **116.97** (valiuta pagal `prices.json`); pigiausias — cloud-run. `docs/cost-analysis.md`. |
| NFR-15 | Duomenų kontraktas: ≥ 10 lūkesčių, visi praeina CI. | 13 patikrų, `tests/test_data_contract.py`, CI `test` žalias. |
| NFR-16 | E2E: pipeline'as su tikru MLflow serveriu praeina; blogas modelis neregistruojamas. | `tests/test_pipeline_e2e.py`, CI `test` žalias. |
| NFR-17 | Agentas: ≤ 3 pertreniravimai per dieną; diegimas tik su žmogaus patvirtinimu ir praėjus vartui; 100 % veiksmų audituojami. | `tests/test_agent.py` (6 testai), `docs/agent/audit.log`. |
| NFR-18 | Model card ≥ 8 skyriai; EU AI Act rizikos lygis nurodytas. | `tests/test_governance.py`. |

Patikros: `metrics.json`, `models/run.json`, MLflow eksperimentas `propaganda`, `pytest` (CI), atsekamumo matrica — `docs/traceability.md`.
Naujas įdiegimas gali trukti ilgiau dėl atsisiuntimų;
reprodukcijos KPI neapima pirmo Python paketų parsisiuntimo iš interneto.

## Keitimo istorija

| Versija | Data | Pakeitimas |
|---|---|---|
| 1.0 | 2026-11-29 | Pradinis komandinio repo paruošimas (U2 pipeline'as kaip karkasas). |
| 1.1 | 2026-12-09 | Modelio ir duomenų rinkimo pritaikymas temai: PTC v2 per DVC, sakinių 0/1 rinkinys, TF-IDF + LogReg, F1 vartas, Prometheus `/metrics` (FR-11). |
| 1.2 | 2026-12-09 | Išmatuota: NFR-8 (Trivy), NFR-9/10 (p95, HPA), NFR-11 (žalias ir raudonas CD); FR-10 run ID. |
| 1.3 | 2026-12-09 | Pridėta: FR-12/13 (Prometheus, Grafana, alert'ai), NFR-13 (metrikų atsiradimas). |
| 1.4 | 2026-12-09 | Išmatuota: FR-14 ir NFR-14 (GCP kainos analizė). |
| 1.5 | 2026-12-09 | Pridėta: FR-15–17, NFR-15–18, atsekamumo matrica (`docs/traceability.md`); NFR-12 matuojamas rootfs dydžiu. |