---
title: "Propagandos aptikimo tekstuose MLOps sistema"
subtitle: "Komandinis projektas, VU MIF MLOps, 2026"
author: "Komanda mlops-team-pnd: Deividas Šapalas, Nojus Sandovas, Povilas Uckus"
date: "2026-12-09"
lang: lt
---

# 1. Problema ir reikalavimai

Turinio moderatoriai ir faktų tikrintojai rankiniu būdu peržiūri daug naujienų teksto. Sistema
kiekvienam sakiniui grąžina propagandos tikimybę, kad žmogus pirmiausia peržiūrėtų tikėtinus atvejus.
Modelis tik siūlo — sprendžia žmogus.

**Stakeholderiai:** moderatoriai ir faktų tikrintojai (naudotojai), komanda kaip platformos operatorius,
duomenų autoriai (PTC, licencija CC BY 4.0).

Reikalavimai — `docs/requirements.md` (v1.5: 17 FR, 17 NFR), atsekamumo matrica —
`docs/traceability.md`. Svarbiausi NFR: kokybės vartas F1 ≥ 0.50 (NFR-11), `/predict` p95 ≤ 50 ms
su 40 vartotojų ir HPA (NFR-10), 0 CRITICAL pažeidžiamumų (NFR-8), duomenų kontraktas ≥ 10 lūkesčių
(NFR-15), agentas diegia tik su žmogaus patvirtinimu (NFR-17).

# 2. Metodologija

**Duomenys.** Propaganda Techniques Corpus v2 (SemEval-2020 Task 11), gaunamas `dvc import-url` iš
Zenodo su MD5 patikra. 371 straipsnis su pažymėtais propagandos fragmentais (14 technikų). Sakinys =
straipsnio eilutė; label 1, jei sakinys persidengia su bent vienu fragmentu; ≥ 3 žodžiai, dublikatai
sujungti. Rezultatas — 14 853 sakiniai (31.0 % propaganda), stratifikuotas 80/20 padalijimas
(11 882 / 2 971).

**Modelis.** sklearn `Pipeline`: TF-IDF → logistinė regresija su `class_weight="balanced"`. Pasirinkta,
nes mokosi per kelias sekundes CPU, inferencija trumpa ir koeficientus galima paaiškinti. Metrika —
F1 propagandos klasei, nes klasės nesubalansuotos (modelis „visada ne“ turėtų 69 % accuracy).
Hiperparametrai — Optuna (10 bandymų), tikslas — 3-fold stratifikuotas CV F1 tik train dalyje; test
rinkinys naudojamas tik galutiniam įvertinimui.

**Pipeline'as ir registras.** DVC stage'ai `prepare → hpo → train → evaluate`. Visi run'ai siunčiami į
komandos MLflow (PostgreSQL + PVC klasteryje) su žymomis `git_commit`, `data_sha256`, `source_sha256`.
`quality_gate.py` stabdo modelį, jei F1 < `gate.min_f1`; `register.py` perkelia alias'ą `@champion`
tik jei naujo modelio F1 ≥ dabartinio.

**CI/CD.** CI (GitHub Actions): ruff, pytest (duomenų kontraktas, modelio kokybė, E2E su tikru MLflow
serveriu, API, agentas, governance), Trivy vartas ir SBOM, vaizdo `sha-<commit>` publikavimas į GHCR.
CD (self-hosted runneris): `dvc update` → mokymo Job'as klasteryje su kokybės vartu → API vaizdas →
`kubectl set image` → `rollout status`. Rollback — `@champion` į ankstesnę versiją ir `rollout restart`.

**Stebėsena ir dreifas.** API eksportuoja Prometheus metrikas (užklausos, vėlinimas, prognozės pagal
klasę, paketo dydis); Grafana dashboard'as; 4 alert'ai (p95, 5xx dalis, API neveikia, prognozių
poslinkis) su nuorodomis į `docs/runbook.md`. Dreifas — Evidently + PSI pagal teksto požymius ir
modelio tikimybes (slenkstis 0.25).

**Mastelis ir saugumas.** HPA 1–3 Pod'ai pagal CPU (50 %), apkrova — Locust Job klasteryje. API
konteineris ne root (UID 10001), read-only failų sistema, NetworkPolicy, Secret'ai generuojami ne Git'e.

**Išplėstinė dalis.** Self-healing agentas (LangGraph): dreifas → pertreniravimas → kokybės vartas →
žmogaus patvirtinimas → diegimas, ≤ 3 pertreniravimai per dieną, visi veiksmai audituojami. GCP kaštų
analizė trims variantams.

# 3. Architektūra

![Sistemos architektūra (`docs/architecture.md`)](architecture.png){width=100%}

Viskas veikia viename kind klasteryje: namespace `propaganda` (MLflow, PostgreSQL, mokymo Job, API su
HPA, Locust) ir `monitoring` (Prometheus, Grafana). CI vyksta GitHub debesyje, CD — self-hosted
runneryje, kuris pasiekia klasterį.

# 4. Rezultatai

| Modelio metrika (test, 2 971 sakinys) | Reikšmė |
|---|---|
| F1 (propaganda) | **0.550** (vartas ≥ 0.50) |
| Precision / Recall | 0.489 / 0.627 |
| Accuracy | 0.682 |
| F1, jei visi „propaganda“ | 0.473 |
| F1 pagal sakinio ilgį: 3–10 / 11–25 / > 25 žodžių | 0.383 / 0.496 / 0.652 |

| Operacijos | Rezultatas |
|---|---|
| Kokybės vartas | Žalias CD (48281356795, …); raudonas su `gate.min_f1: 0.99` (48280207260) — modelis neregistruotas |
| Rollback | `@champion` v2 → v1 + `rollout restart`, patikrinta klasteryje |
| Vėlinimas | p95 16 ms (10 vart.), 7 ms (40 vart., 15 499 užklausos, 0 klaidų) |
| HPA | 1 → 3 Pod'ai apkrovos metu |
| Saugumas | 0 CRITICAL (Trivy); API vaizdas 465 MB, UID 10001 |
| Testai CI | 47 testai praeina |
| Alert'ai | `PropagandaApiDown` ir `PropagandaApiHighLatencyP95` užfiksuoti būsenoje `firing` |
| Dreifas | PTC dev straipsniai: dreifo nėra (max PSI 0.03); sintetinis poslinkis: PSI > 20 (`upper_ratio`, `exclam_count`) |
| GCP kaštai (1 mln. užkl./mėn.) | Cloud Run 63.81 USD, VM + kind 112.60 USD, GKE 116.97 USD |

Atsekamumo matricoje 14 iš 17 NFR turi būseną Pass; 3 (NFR-1, 2, 4 — atkūrimas ir duomenų
išlikimas) su PTC dar neišmatuoti.

# 5. Išvados ir apribojimai

Sukurta viena veikianti sistema nuo duomenų iki stebėsenos: duomenys versijuojami DVC, modeliai
sekami ir registruojami MLflow, diegimas vyksta tik praėjus kokybės vartui, o blogą modelį galima
grąžinti per `@champion`. Stebėsena, dreifo ataskaita ir runbook leidžia reaguoti į incidentus.

**Apribojimai.**

- Modelio kokybė vidutinė (F1 0.55): pažymėtų sakinių maždaug pusė nėra propaganda, trumpuose
  sakiniuose kokybė prasta. Dėl to sistema tinka tik kaip pagalba žmogui.
- Train ir test sakiniai iš tų pačių straipsnių, todėl kokybė naujiems šaltiniams gali būti mažesnė.
- Tarp stipriausių požymių yra temų žodžiai (pvz. `jews`, `jihad`) — galimas teminis šališkumas
  (`docs/model-card.md`).
- Kiekvienas push'as į `main` paleidžia pilną pertreniravimą runnerio kompiuteryje; tai užima laiką ir
  disko vietą.

**EU AI Act.** Vertiname kaip minimalios rizikos sistemą: ji nepriima sprendimų apie asmenis ir
nešalina turinio. Rizikos ir jų mažinimas — `docs/governance.md`.
