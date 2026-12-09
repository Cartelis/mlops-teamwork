# Model Card — Propaganda Classifier

Skaičiai — iš `metrics.json`, `models/best_params.json` ir `data/processed/test.csv` (2026-12-09).

## Model Details

- **Pavadinimas:** `propaganda-classifier` (MLflow Model Registry), produkcijoje — alias'as `@champion`.
- **Architektūra:** scikit-learn `Pipeline`: `TfidfVectorizer` → `LogisticRegression`
  (`class_weight="balanced"`), `src/model.py`.
- **Hiperparametrai:** Optuna (`src/hpo.py`, 10 bandymų, 3-fold stratifikuotas CV F1 train dalyje):
  `C=0.599`, `ngram_max=1`, `max_features=35000`, `min_df=1`. Žodynas — 17 181 žodis.
- **Kilmė:** MLflow run'o žymos `git_commit`, `data_sha256`, `source_sha256`, `seed.*`.
- **Savininkas:** komanda `mlops-team-pnd`.

## Intended Use

- **Paskirtis:** pažymėti naujienų sakinius, kuriuose tikėtina propaganda, kad turinio moderatorius ar
  faktų tikrintojas juos peržiūrėtų pirmiausia. Sprendimą priima žmogus.
- **Sąsaja:** `POST /predict` su `{"texts": [...]}` (1–64 tekstai, kiekvienas 1–2000 simbolių) →
  `label` (0/1) ir `propaganda_probability`.
- **Out of scope:** automatinis turinio šalinimas ar blokavimas be žmogaus; autorių ar leidinių
  vertinimas; kitos kalbos nei anglų; ne naujienų tekstai.

## Factors

- **Kalba ir žanras:** tik anglų kalbos naujienų straipsniai (PTC v2).
- **Sakinio ilgis:** trumpuose sakiniuose kokybė gerokai prastesnė (žr. Metrics).
- **Žodynas:** modelis remiasi tik žodžiais (unigramomis); kontekstas už sakinio ribų, ironija ir
  sarkazmas nematomi.
- **Temos:** tarp didžiausių teigiamų koeficientų yra temų žodžiai (`hitler`, `jihad`, `jews`,
  `homosexual`, `death`) — sakiniai šiomis temomis gali būti žymimi dažniau.

## Metrics

Pagrindinė metrika — F1 propagandos klasei (klasės nesubalansuotos: 31 % / 69 %). Slenkstis 0.5.

| Metrika (test, 2 971 sakinys) | Reikšmė | Tikslas (NFR) |
|---|---|---|
| F1 | 0.550 | ≥ 0.50 (NFR-11, kokybės vartas) |
| Precision | 0.489 | — |
| Recall | 0.627 | — |
| Accuracy | 0.682 | — |
| F1, jei visi sakiniai „propaganda“ | 0.473 | modelis turi būti geresnis (`tests/test_model_quality.py`) |

Pjūviai pagal sakinio ilgį (žodžiais):

| Ilgis | Sakinių | Propagandos dalis | F1 | Precision | Recall |
|---|---|---|---|---|---|
| 3–10 | 613 | 21 % | 0.383 | 0.361 | 0.408 |
| 11–25 | 1 365 | 29 % | 0.496 | 0.438 | 0.571 |
| > 25 | 993 | 40 % | 0.652 | 0.575 | 0.753 |

## Training Data

- **Šaltinis:** Propaganda Techniques Corpus v2 (SemEval-2020 Task 11), Zenodo, CC BY 4.0;
  `dvc import-url` su MD5 patikra (`docs/sources.md`).
- **Turinys:** 371 `train-articles` straipsnis su pažymėtais propagandos fragmentais (14 technikų).
- **Paruošimas (`src/prepare.py`):** sakinys = straipsnio eilutė; label 1, jei sakinys persidengia su
  propagandos fragmentu; ≥ 3 žodžiai; dublikatai sujungti → 14 853 sakiniai, 31.0 % propaganda.
- **Padalijimas:** stratifikuotas 80/20 (`random_state=42`) → 11 882 train / 2 971 test.
- **Validacija:** duomenų kontraktas `tests/test_data_contract.py` (13 patikrų).

## Evaluation Data

- **Hold-out:** `data/processed/test.csv` (20 %, 31.0 % propaganda).
- **Metodas:** `src/evaluate.py` rašo `metrics.json`; `src/quality_gate.py` tikrina F1 ≥ `gate.min_f1`.
- **Pastaba:** padalijimas daromas sakinių lygiu, todėl to paties straipsnio sakiniai gali būti ir train,
  ir test dalyje.
- **Dreifo patikra:** 75 `dev-articles` (be žymių) — `scripts/drift.py --current dev`, dreifo nerasta.

## Ethical Considerations

- Klaidingai teigiamas žymėjimas gali paliesti teisėtą nuomonę — modelis tik siūlo, sprendžia žmogus.
- Temų šališkumas (žr. Factors) — tekstai apie religiją, tautybę ar seksualinę orientaciją gali būti
  žymimi dažniau.
- Asmens duomenys: API įvesties tekstų nesaugo ir nelog'ina; metrikose tik agreguoti skaičiai.

## Caveats and Recommendations

- Nediegti be žalio CI (`pytest`) ir CD kokybės varto.
- Rodyti naudotojui `propaganda_probability`, ne tik `label`.
- Trumpų sakinių (≤ 10 žodžių) rezultatus vertinti atsargiai.
- Stebėti dreifą (`PropagandaPredictionShift`, `scripts/drift.py`), veiksmai — `docs/runbook.md`.
- Nenaudoti kitoms kalboms ar žanrams be naujų duomenų ir pakartotinio įvertinimo.
