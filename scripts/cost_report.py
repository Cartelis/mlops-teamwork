"""Generate docs/cost-analysis.md from docs/cost/{base,spot,x10}.json and docs/cost/prices.json.

The numbers are never typed by hand: rerun after changing prices or measurements.

uv run python scripts/cost_report.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COST = ROOT / "docs/cost"
HOURS = 730  # hours per month, same as scripts/tco_gcp.py
NAMES = {"vm-kind": "VM + kind", "gke": "GKE Standard", "cloud-run": "Cloud Run + MLflow VM"}
SETUP_OPS = {  # qualitative, our own experience with the project
    "vm-kind": ("~1 h (jau veikia)", "Aukštos: viskas rankomis, nėra HA"),
    "gke": ("~2 d", "Aukštos: mazgai, atnaujinimai, Cloud SQL"),
    "cloud-run": ("~4 h", "Žemos API daliai (MLflow VM lieka)"),
}


def load(name):
    return json.loads((COST / name).read_text())


def money(value):
    return f"{value:,.2f}"


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def main():
    base, spot, x10, prices = load("base.json"), load("spot.json"), load("x10.json"), load("prices.json")
    inputs = base["inputs"]
    options = base["options"]

    monthly = table(
        ["Variantas", "Compute", "Storage", "Managed", "Iš viso, USD/mėn.", "USD / 1 mln. užklausų"],
        [[f"**{NAMES[n]}**" if n == base["cheapest"] else NAMES[n], money(o["compute"]), money(o["storage"]),
          money(o["managed"]), f"**{money(o['total_month'])}**" if n == base["cheapest"] else money(o["total_month"]),
          money(o["per_million_requests"])] for n, o in options.items()])

    scenarios = table(
        ["Variantas", "Bazė (on-demand)", "Spot", "10× užklausų, 3 replikos"],
        [[NAMES[n]] + [money(s["options"][n]["total_month"]) for s in (base, spot, x10)] for n in NAMES]
        + [["**Pigiausias**"] + [f"**{NAMES[s['cheapest']]}**" for s in (base, spot, x10)]])

    managed = table(
        ["Variantas", "Setup", "Ops / mėn.", "TCO, USD/mėn."],
        [[NAMES[n], SETUP_OPS[n][0], SETUP_OPS[n][1], money(options[n]["total_month"])] for n in NAMES])

    savings = []
    for key, label in NAMES.items():
        before, after = options[key]["compute"], spot["options"][key]["compute"]
        savings.append(f"{label}: {money(before)} → {money(after)} USD ({(before - after) / before:.0%})"
                       if after < before else f"{label}: be pokyčio (spot netaikomas)")

    mlflow_vm = prices["e2_standard_2_hour"] * HOURS
    always_on_api = HOURS * 3600 * (prices["cloud_run_vcpu_second"] + prices["cloud_run_gib_second"])
    request_fee = inputs["requests"] / 1e6 * prices["cloud_run_million_requests"]
    cr = options["cloud-run"]
    always_on_total = mlflow_vm + always_on_api + request_fee + cr["storage"] + cr["managed"]
    other = min(options["vm-kind"]["total_month"], options["gke"]["total_month"])
    verdict = ("lieka pigesnis už kitus variantus" if always_on_total < other
               else "tampa brangesnis už pigiausią kitą variantą")

    cheapest = base["cheapest"]
    if cheapest == "cloud-run":
        decision = (
            f"Bazinėje apkrovoje pigiausias yra **Cloud Run** ({money(cr['total_month'])} USD/mėn.): API kainuoja tik už "
            f"apdorotą laiką ({inputs['requests']:,.0f} užklausų × {inputs['p50_ms']:g} ms), o didžiąją sumą sudaro "
            "MLflow VM ir Cloud SQL, kurių reikia visais variantais. Mažam ir kintamam srautui renkamės Cloud Run API daliai, "
            f"MLflow lieka mažoje VM. Esant 10× srautui pigiausias yra **{NAMES[x10['cheapest']]}**.")
    else:
        decision = (
            f"Bazinėje apkrovoje pigiausias yra **{NAMES[cheapest]}** ({money(options[cheapest]['total_month'])} USD/mėn.). "
            f"Cloud Run kainuoja {money(cr['total_month'])} USD/mėn. Esant 10× srautui pigiausias yra "
            f"**{NAMES[x10['cheapest']]}**. Renkamės pigiausią variantą, o Cloud Run lieka alternatyva kintamam srautui.")
    decision += (
        f"\n\n**Išlyga dėl šalto starto.** API kraunasi modelį iš MLflow starto metu (fail-fast), todėl su scale-to-zero "
        f"pirma užklausa būtų lėta ir realiai tektų laikyti `min-instances=1`. Viršutinis įvertis (1 vCPU, 1 GiB visą mėnesį): "
        f"API dalis ≈ {money(always_on_api)} USD, bendra Cloud Run suma ≈ {money(always_on_total)} USD/mėn. "
        f"Tada Cloud Run {verdict} ({money(other)} USD/mėn.).")

    text = f"""# Cost Analysis — propagandos aptikimo sistema

## Assumptions

- Regionas: {prices['region']}, kainos {prices['date']} ({prices['currency']}), šaltinis: {prices['source']}
- Apkrova: {inputs['requests']:,.0f} užklausų `/predict` per mėnesį (≈ {inputs['requests'] / 30:,.0f} per dieną), p50 {inputs['p50_ms']:g} ms (Locust ir Grafana)
- API: vidutiniškai {inputs['avg_replicas']:g} Pod'o (HPA 1–3), CPU request {inputs['pod_vcpu']:g} vCPU (`k8s/api.yaml`)
- Saugykla: {inputs['storage_gb']:g} GB išmatuota (MLflow artefaktai 15 MB, DVC cache ir remote po 3.9 MB)
- Mėnuo = {HOURS} h. Skaičiuota su `scripts/tco_gcp.py`, lentelės generuojamos `scripts/cost_report.py` iš `docs/cost/*.json`

## Monthly estimate

{monthly}

Variantai: **VM + kind** — dabartinė architektūra vienoje e2-standard-4 VM; **GKE Standard** — API mazguose e2-standard-2 (+1 mazgas MLflow ir Prometheus), Cloud SQL, GCS; **Cloud Run** — API Cloud Run, MLflow mažoje VM + Cloud SQL + GCS.

### Scenarijai

{scenarios}

## Managed vs self-managed

{managed}

## Optimizations

- **Spot VM** (compute): {'; '.join(savings)}. Tinka mokymo Job'ui ir API su ≥ 2 replikomis + PodDisruptionBudget; netinka vienai MLflow/Postgres replikai.
- **Rightsizing:** CPU request ({inputs['pod_vcpu']:g} vCPU) derinti pagal realų naudojimą iš Grafana; jei p95 telpa į 50 ms su mažesniu limitu, mazgų reikia mažiau.
- **Scale-to-zero (Cloud Run):** naudinga, kai srautas mažas, bet žr. išlygą dėl šalto starto žemiau.

## Decision

{decision}

## Limitations

- Kainos keičiasi ({prices['date']}); neįskaičiuotas egress, logging, PVM ir Cloud Run nemokamas lygis.
- Cloud Run API dalis skaičiuojama pagal 1 vCPU + 1 GiB užimtą laiką; realiai priklauso nuo concurrency.
- MLflow neturi autentifikacijos; debesyje reikėtų Ingress ir auth.
- Matavimai atlikti kind klasteryje, ne GCP.
"""
    out = ROOT / "docs/cost-analysis.md"
    out.write_text(text, encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()