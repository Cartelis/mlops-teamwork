# Kaštų analizė — propagandos aptikimo sistema

## Prielaidos

- Regionas: europe-west1, kainos 2026-12-09 (USD), šaltinis: cloud.google.com pricing pages (compute general-purpose, spot-vms, disks, storage, sql, run, kubernetes-engine), region Belgium (europe-west1)
- Apkrova: 1,000,000 užklausų `/predict` per mėnesį (≈ 33,333 per dieną), p50 9 ms (Locust ir Grafana)
- API: vidutiniškai 1.5 Pod'o (HPA 1–3), CPU request 0.1 vCPU (`k8s/api.yaml`)
- Saugykla: 0.03 GB išmatuota (MLflow artefaktai 15 MB, DVC cache ir remote po 3.9 MB)
- Mėnuo = 730 h. Skaičiuota su `scripts/tco_gcp.py`, lentelės generuojamos `scripts/cost_report.py` iš `docs/cost/*.json`

## Mėnesinio sąmata

| Variantas | Compute | Storage | Managed | Iš viso, USD/mėn. | USD / 1 mln. užklausų |
|---|---|---|---|---|---|
| VM + kind | 107.60 | 5.00 | 0.00 | 112.60 | 112.60 |
| GKE Standard | 107.60 | 0.00 | 9.37 | 116.97 | 116.97 |
| **Cloud Run + MLflow VM** | 54.44 | 0.00 | 9.37 | **63.81** | 63.81 |

Variantai: **VM + kind** — dabartinė architektūra vienoje e2-standard-4 VM; **GKE Standard** — API mazguose e2-standard-2 (+1 mazgas MLflow ir Prometheus), Cloud SQL, GCS; **Cloud Run** — API Cloud Run, MLflow mažoje VM + Cloud SQL + GCS.

### Scenarijai

| Variantas | Bazė (on-demand) | Spot | 10× užklausų, 3 replikos |
|---|---|---|---|
| VM + kind | 112.60 | 63.11 | 112.60 |
| GKE Standard | 116.97 | 67.48 | 116.97 |
| Cloud Run + MLflow VM | 63.81 | 63.81 | 69.56 |
| **Pigiausias** | **Cloud Run + MLflow VM** | **VM + kind** | **Cloud Run + MLflow VM** |

## Managed vs self-managed

| Variantas | Setup | Ops / mėn. | TCO, USD/mėn. |
|---|---|---|---|
| VM + kind | ~1 h (jau veikia) | Aukštos: viskas rankomis, nėra HA | 112.60 |
| GKE Standard | ~2 d | Aukštos: mazgai, atnaujinimai, Cloud SQL | 116.97 |
| Cloud Run + MLflow VM | ~4 h | Žemos API daliai (MLflow VM lieka) | 63.81 |

## Optimizacijos

- **Spot VM** (compute): VM + kind: 107.60 → 58.11 USD (46%); GKE Standard: 107.60 → 58.11 USD (46%); Cloud Run + MLflow VM: be pokyčio (spot netaikomas). Tinka mokymo Job'ui ir API su ≥ 2 replikomis + PodDisruptionBudget; netinka vienai MLflow/Postgres replikai.
- **Rightsizing:** CPU request (0.1 vCPU) derinti pagal realų naudojimą iš Grafana; jei p95 telpa į 50 ms su mažesniu limitu, mazgų reikia mažiau.
- **Scale-to-zero (Cloud Run):** naudinga, kai srautas mažas, bet žr. išlygą dėl šalto starto žemiau.

## Sprendimas

Bazinėje apkrovoje pigiausias yra **Cloud Run** (63.81 USD/mėn.): API kainuoja tik už apdorotą laiką (1,000,000 užklausų × 9 ms), o didžiąją sumą sudaro MLflow VM ir Cloud SQL, kurių reikia visais variantais. Mažam ir kintamam srautui renkamės Cloud Run API daliai, MLflow lieka mažoje VM. Esant 10× srautui pigiausias yra **Cloud Run + MLflow VM**.

**Išlyga dėl šalto starto.** API kraunasi modelį iš MLflow starto metu (fail-fast), todėl su scale-to-zero pirma užklausa būtų lėta ir realiai tektų laikyti `min-instances=1`. Viršutinis įvertis (1 vCPU, 1 GiB visą mėnesį): API dalis ≈ 69.64 USD, bendra Cloud Run suma ≈ 133.21 USD/mėn. Tada Cloud Run tampa brangesnis už pigiausią kitą variantą (112.60 USD/mėn.).

## Apribojimai

- Kainos keičiasi (2026-12-09); neįskaičiuotas egress, logging, PVM ir Cloud Run nemokamas lygis.
- Cloud Run API dalis skaičiuojama pagal 1 vCPU + 1 GiB užimtą laiką; realiai priklauso nuo concurrency.
- MLflow neturi autentifikacijos; debesyje reikėtų Ingress ir auth.
- Matavimai atlikti kind klasteryje, ne GCP.
