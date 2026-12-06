# Medžiaga

| Šaltinis | Pritaikymas |
|---|---|
| [U1 aprašas](https://github.com/VU-MIF-SE/mlops/blob/main/pirma.md) | U1-R1–R4, D1–D6, privaloma ir išplėstinė dalys. |
| [Pratybos](https://klevas.mif.vu.lt/~linp/mlops/mlops-pratybos.pdf), 7–10, 19–25, 31–36, 46–54 psl. | Reikalavimai, DVC/MLflow, Docker ir lokalus Kubernetes. |
| [1 savaitė](https://klevas.mif.vu.lt/~linp/mlops/mlops-01.pdf) | FR, NFR ir matuojami KPI. |
| [2 savaitė](https://github.com/VU-MIF-SE/mlops/blob/main/slides/mlops-02.pdf) | Kodas, duomenys, parametrai, aplinka, rezultatai; trys run'ai ir reprodukcija <2 min. |
| [3 savaitė](https://klevas.mif.vu.lt/~linp/mlops/mlops-03.pdf) | Docker sluoksniai, vienodos bibliotekų versijos, ne root vartotojas, Trivy ir GHCR. |
| [4 savaitė](https://klevas.mif.vu.lt/~linp/mlops/mlops-04.pdf) | Deklaratyvi infrastruktūra ir atskirai saugomi prisijungimai; debesija U1 branduoliui neprivaloma. |
| [5 savaitė](https://klevas.mif.vu.lt/~linp/mlops/mlops-05.pdf), 11, 18 skaidrės | Deployment, Service, Secret, PVC; išliekanti saugykla vietoje emptyDir. |
| [6 savaitė](https://klevas.mif.vu.lt/~linp/mlops/mlops-06.pdf) | CI/CD ir GitOps; pagal U1 aprašą pilnas CI/CD priklauso U2. |
| [Kurso Docker laboratorija](https://github.com/VU-MIF-SE/mlops/blob/main/tutorial/fraud-detection/docs/week3.md) | Sukonstravimas, vykdymas, dydis, CRITICAL patikra ir publikavimo seka. |
| [Wine](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_wine.html) | Duomenų rinkinys ir požymių aprašas. |

## Duomenys

| Laukas | Reikšmė |
|---|---|
| Rinkinys | Propaganda Techniques Corpus (PTC) v2, SemEval-2020 Task 11 |
| Šaltinis | [Zenodo](https://zenodo.org/records/3952415), DOI 10.5281/zenodo.3952415 |
| Licencija | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Failas | `data/raw/datasets-v2.tgz`, 1 142 202 B, MD5 `a67b730067e275da627ed6753586b98e` |
| Gavimas | `dvc import-url` (URL ir hash'as — `data/raw/datasets-v2.tgz.dvc`); atnaujinti: `dvc update data/raw/datasets-v2.tgz.dvc` |
| Žymės | Tik `train-articles` (371 straipsnis) turi rankines propagandos fragmentų žymes; `dev-articles` žymių neturi ir nenaudojami |
| Citata | G. Da San Martino et al. SemEval-2020 Task 11: Detection of Propaganda Techniques in News Articles. SemEval 2020. [arXiv:2009.02696](https://arxiv.org/abs/2009.02696) |

Tekstai — vieši naujienų straipsniai (juose gali būti viešų asmenų vardų); papildomų asmens duomenų nerenkame.

Kurso fraud detection duomenys nenaudojami. Referencinė infrastruktūra — CPU ir kind.
