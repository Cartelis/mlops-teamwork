# Atsekamumo matrica

NFR iš `docs/requirements.md` → testas ar skriptas → kur vykdoma → būsena.

| NFR | Reikalavimas (santrauka) | Testas / skriptas | CI job / vieta | Būsena |
|---|---|---|---|---|
| NFR-1 | Istorinio run'o atkūrimas < 120 s | `scripts/reproduce.py` | lokaliai | N/A — neišmatuota su PTC |
| NFR-2 | Atkurtų metrikų skirtumas ≤ 1e-12 | `scripts/reproduce.py` | lokaliai | N/A — neišmatuota su PTC |
| NFR-3 | Vienas fit CPU < 30 s | `train_seconds` (`src/train.py`) | CD Job | Pass (1.47 s) |
| NFR-4 | MLflow/PostgreSQL duomenys išlieka perkūrus Pod'us | — | klasteris | N/A — neišmatuota su PTC |
| NFR-5 | Run'uose yra parametrai, Git bazė, duomenų ir kodo SHA256 | `src/train.py` žymos | CD Job | Pass |
| NFR-6 | Priklausomybės iš `uv.lock` | `uv sync --frozen` | CI `test` | Pass |
| NFR-8 | 0 CRITICAL Trivy radinių | Trivy vartas | CI `trivy` (run 48280896623) | Pass |
| NFR-9 | `/predict` p95 ≤ 50 ms, 10 vart. | Locust | port-forward | Pass (16 ms) |
| NFR-10 | `/predict` p95 ≤ 50 ms, 40 vart., HPA 1–3 | Locust Job (`bash scripts/cluster.sh load`) | klasteris | Pass (7 ms, HPA 1 → 3) |
| NFR-11 | Kokybės vartas F1 ≥ 0.50 | `src/quality_gate.py`, `tests/test_model_quality.py` | CD Job, CI `test` | Pass (žalias 48281356795, raudonas 48280207260) |
| NFR-12 | API vaizdas ≤ 500 MB, ne root | `du -sx --apparent-size /`, `securityContext` | lokaliai, `k8s/api.yaml` | Pass (465 MB, UID 10001) |
| NFR-13 | Metrikos Grafana ≤ 1 min | ServiceMonitor `interval: 15s` | klasteris | Pass |
| NFR-14 | GCP kaina 3 variantams | `scripts/tco_gcp.py`, `scripts/cost_report.py` | lokaliai | Pass |
| NFR-15 | ≥ 10 duomenų lūkesčių | `tests/test_data_contract.py` | CI `test` | Pass |
| NFR-16 | E2E pipeline'as, blogas modelis neregistruojamas | `tests/test_pipeline_e2e.py` | CI `test` | Pass |
| NFR-17 | Agento apribojimai ir auditas | `tests/test_agent.py` | CI `test` | Pass |
| NFR-18 | Model card ≥ 8 skyriai, EU AI Act lygis | `tests/test_governance.py` | CI `test` | Pass |

## Kaip atnaujinti

1. Atsiradus naujam NFR `docs/requirements.md` — pridėti eilutę.
2. Nurodyti testą ar skriptą.
3. Būsena: Pass / Fail / N/A su priežastimi.
4. Prieš gynimą paleisti `uv run pytest`.
