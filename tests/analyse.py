#!/usr/bin/env python3
"""Agrège resultats/ -> resultats/tableau.csv + resultats/graphe_debit.png + graphe_p95.png.
Usage : python tests/analyse.py [dossier]
Lit : loadgen_<run>.json, k6_<run>.txt, count_<run>.txt, metrics_<run>_{avant,apres}.json"""
import csv, glob, json, os, re, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = sys.argv[1] if len(sys.argv) > 1 else "resultats"
MS = {"µs": 1e-3, "us": 1e-3, "ms": 1.0, "s": 1000.0}

def dur(s):  # "12.3ms" -> ms
    m = re.match(r"([\d.]+)\s*(µs|us|ms|s)", s); return float(m[1]) * MS[m[2]] if m else None

def k6(run):
    p = f"{D}/k6_{run}.txt"
    if not os.path.exists(p): return {}
    t = open(p, encoding="utf-8", errors="ignore").read()
    out = {}
    line = re.search(r"http_req_duration[.\s]*:(.*)", t)
    if line:
        for k, key in (("avg", "mean"), ("p\\(95\\)", "p95"), ("p\\(99\\)", "p99")):
            m = re.search(k + r"=([\d.]+(?:µs|us|ms|s))", line[1]); out[key] = dur(m[1]) if m else None
    m = re.search(r"http_req_failed[.\s]*:\s*([\d.]+)%", t); out["err"] = float(m[1]) if m else None
    return out

def stored(run):
    p = f"{D}/count_{run}.txt"
    if not os.path.exists(p): return None
    sec = open(p).read().split("== seq distincts")[0]
    nums = re.findall(r",(\d+)\s*$", sec, re.M)
    return int(nums[-1]) if nums else None

rows = []
for f in sorted(glob.glob(f"{D}/loadgen_*.json")):
    g = json.load(open(f)); run = g["run"]; s = stored(run); k = k6(run)
    rows.append({"run": run, "rate_demande": g.get("rate_demande"), "rate_effectif": g["rate_effectif"],
                 "envoyes": g["sent"], "stockes": s,
                 "debit_stocke": round(s / g["elapsed_s"], 1) if s is not None else None,
                 "perte_pct": round(100 * (1 - s / g["sent"]), 2) if s is not None else None,
                 "retard_envois": g["envois_en_retard"], **k})
cols = ["run", "rate_demande", "rate_effectif", "envoyes", "stockes", "debit_stocke", "perte_pct",
        "retard_envois", "mean", "p95", "p99", "err"]
with open(f"{D}/tableau.csv", "w", newline="") as f:
    w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
for r in rows: print({c: r.get(c) for c in cols})

ramp = [r for r in rows if r["debit_stocke"] is not None and re.match(r"^[bsh]\d", r["run"])]
if ramp:
    x = [r["rate_effectif"] for r in ramp]
    plt.figure(figsize=(5, 3.6)); plt.plot(x, [r["debit_stocke"] for r in ramp], "o-", label="débit stocké")
    plt.plot([0, max(x)], [0, max(x)], "--", color="gray", label="idéal (stocké = envoyé)")
    for r in ramp: plt.annotate(r["run"], (r["rate_effectif"], r["debit_stocke"]), fontsize=8)
    plt.xlabel("débit envoyé (msg/s)"); plt.ylabel("débit stocké (msg/s)"); plt.legend(); plt.grid(alpha=.3)
    plt.tight_layout(); plt.savefig(f"{D}/graphe_debit.png", dpi=200)
    p95 = [(r["run"], r["p95"]) for r in ramp if r.get("p95") is not None]
    if p95:
        plt.figure(figsize=(5, 3.6)); plt.bar([a for a, _ in p95], [b for _, b in p95])
        plt.axhline(1000, ls="--", color="red", label="seuil 1 s"); plt.ylabel("latence p95 (ms)")
        plt.legend(); plt.tight_layout(); plt.savefig(f"{D}/graphe_p95.png", dpi=200)
