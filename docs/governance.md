# AI Governance — Propaganda API

## Sistemos apžvalga

Inferencijos API, kuris naujienų sakiniams grąžina propagandos tikimybę. Modelis, duomenys ir
ribotumai — `docs/model-card.md`.

## Rizikos klasifikacija (EU AI Act)

| Laukas | Reikšmė |
|---|---|
| **Sistema** | Teksto klasifikavimo API (propaganda / ne propaganda) |
| **Kontekstas** | Turinio moderavimas, faktų tikrinimas |
| **Rizikos lygis** | **Minimali rizika** |
| **Pagrindimas** | Sistema nėra draudžiama praktika ir nepatenka į didelės rizikos sritis (III priedas): ji nepriima sprendimų apie asmenis, tik padeda žmogui atrinkti sakinius peržiūrai. Turinio negeneruoja |

Lygis būtų vertinamas iš naujo, jei sistema imtų automatiškai šalinti turinį ar būtų naudojama
sprendimams apie asmenis.

## Paskirtis

- **Taikoma:** sakinių prioritetizavimas moderatoriui ar faktų tikrintojui.
- **Netaikoma:** automatinis turinio šalinimas be žmogaus; autorių ar leidinių vertinimas.

## Rizikų mažinimas

| Rizika | Mitigacija | Įrodymas |
|---|---|---|
| Klaidingi žymėjimai | Žmogus sprendžia; grąžinama tikimybė | `docs/model-card.md`, `src/serve.py` |
| Teminis šališkumas | Dokumentuoti ribotumai, pjūviai pagal ilgį | `docs/model-card.md` (Factors, Metrics) |
| Dreifas | Evidently ataskaita, alert'as, self-healing agentas | `scripts/drift.py`, `k8s/monitoring/prometheus-rules.yaml`, `agents/` |
| Blogas modelis produkcijoje | CD kokybės vartas, `@champion` tik jei F1 ≥ dabartinio, rollback | `src/quality_gate.py`, `src/register.py`, `docs/runbook.md` |
| Saugumas | Trivy (0 CRITICAL), non-root, NetworkPolicy, Secret'ai ne Git'e | `.github/workflows/ci.yml`, `k8s/api.yaml`, `k8s/network-policy-api.yaml` |

## Žmogaus priežiūra

- API nieko neblokuoja ir neištrina — sprendžia moderatorius.
- Agento inicijuotas diegimas reikalauja `--approve` (`approvals/production.flag`).
- Diegimas per CD tik praėjus kokybės vartui.

## Duomenų valdymas

- Duomenys: PTC v2, CC BY 4.0, MD5 tikrinamas (`docs/sources.md`).
- Duomenų kontraktas: 13 patikrų (`tests/test_data_contract.py`).
- API įvesties tekstų nesaugo.

## Likutinė rizika

- Modelis apmokytas tik anglų kalbos naujienomis; kitur kokybė nežinoma.
- Test rinkinys iš tų pačių straipsnių kaip train — kokybė realiems naujiems tekstams gali būti mažesnė.
- Šališkumas tikrintas tik pagal sakinio ilgį, ne pagal temas.

## Audito grandinė

```
Git commit → CI (ruff, pytest, Trivy) → MLflow run (git_commit, data_sha256) → registro versija
→ K8s vaizdas sha-<commit> → /health (versija, run_id)
```

## Atsakingi

| Rolė | Kas |
|---|---|
| Modelio savininkas | komanda `mlops-team-pnd` |
| Platforma | komanda (kind klasteris, self-hosted runneris) |
| Saugumas | komanda + CI `trivy` job |
