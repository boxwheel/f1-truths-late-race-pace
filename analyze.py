#!/usr/bin/env python3
import argparse, hashlib, json, platform
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

SEED = 20260710


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(root):
    races = pd.read_csv(root / "races.csv", na_values=["\\N"])
    results = pd.read_csv(root / "results.csv", na_values=["\\N"])
    status = pd.read_csv(root / "status.csv", na_values=["\\N"])
    laps = pd.read_csv(root / "lap_times.csv", na_values=["\\N"])
    races = races.loc[races.year.between(1996, 2024), ["raceId", "year", "round", "name"]]
    # Lap 1 starts from staggered grid slots and is not a comparable full flying
    # lap; exclude it before deriving each driver's fastest recorded full lap.
    laps = laps.loc[laps.lap.gt(1)].copy()
    idx = laps.groupby(["raceId", "driverId"])["milliseconds"].idxmin()
    personal = laps.loc[idx, ["raceId", "driverId", "lap", "milliseconds"]].rename(
        columns={"lap": "fastest_lap", "milliseconds": "fastest_ms"})
    winners = results.loc[results.positionOrder.eq(1), ["raceId", "laps"]].rename(
        columns={"laps": "winner_laps"})
    d = (results.merge(races, on="raceId", how="inner")
         .merge(status, on="statusId", how="left")
         .merge(personal, on=["raceId", "driverId"], how="inner")
         .merge(winners, on="raceId", how="inner"))
    d["fraction"] = d.fastest_lap / d.winner_laps
    d["grid_band"] = ((d.grid - 1) // 5).astype(float)
    d["classified_strict"] = d.status.str.match(r"^(Finished|\+\d+ Lap(s)?)$", na=False)
    d["numeric_finish"] = pd.to_numeric(d.positionOrder, errors="coerce").notna()
    return d


def fit(d, late_cut=.85, mid_lo=.40, mid_hi=.70, strict=True,
        continuous_grid=False, exclude_over_one=False, boots=10000):
    q = d.loc[d.grid.gt(0) & (d.classified_strict if strict else d.numeric_finish)].copy()
    if exclude_over_one:
        q = q.loc[q.fraction.le(1)]
    q = q.loc[q.fraction.ge(late_cut) | q.fraction.between(mid_lo, mid_hi)].copy()
    q["late"] = q.fraction.ge(late_cut).astype(int)
    formula = "positionOrder ~ late + C(raceId) + grid" if continuous_grid else \
              "positionOrder ~ late + C(raceId) + C(grid_band)"
    model = smf.ols(formula, data=q).fit()
    cluster = model.get_robustcov_results(cov_type="cluster", groups=q.raceId)
    j = model.model.exog_names.index("late")
    cluster_ci = [float(x) for x in cluster.conf_int()[j]]

    # Fast unrestricted wild cluster bootstrap: Rademacher weights by race.
    X = model.model.exog
    resid = model.resid.to_numpy()
    influence = np.linalg.pinv(X.T @ X)[j] @ X.T * resid
    groups = pd.factorize(q.raceId)[0]
    scores = np.bincount(groups, weights=influence)
    rng = np.random.default_rng(SEED)
    draws = np.empty(boots)
    batch = 1000
    for start in range(0, boots, batch):
        n = min(batch, boots - start)
        weights = rng.choice((-1.0, 1.0), size=(n, len(scores)))
        draws[start:start+n] = model.params.iloc[j] + weights @ scores
    boot_ci = np.quantile(draws, [.025, .975]).tolist()
    return {
        "late_cut": late_cut, "mid_window": [mid_lo, mid_hi],
        "strict_classified": strict, "continuous_grid": continuous_grid,
        "exclude_fraction_over_one": exclude_over_one,
        "n": int(len(q)), "races": int(q.raceId.nunique()),
        "late_n": int(q.late.sum()), "mid_n": int((1-q.late).sum()),
        "late_raw_mean": float(q.loc[q.late.eq(1), "positionOrder"].mean()),
        "mid_raw_mean": float(q.loc[q.late.eq(0), "positionOrder"].mean()),
        "adjusted_difference": float(model.params.iloc[j]),
        "cluster_robust_se": float(cluster.bse[j]),
        "cluster_robust_ci95": cluster_ci,
        "wild_cluster_bootstrap_ci95": [float(x) for x in boot_ci],
        "bootstrap_replicates": boots,
    }, q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data/raw"))
    ap.add_argument("--archive", type=Path, default=Path("data/f1.zip"))
    ap.add_argument("--out", type=Path, default=Path("artifacts"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    d = load(args.data)
    primary, q = fit(d)
    specs = [
        ("late80", dict(late_cut=.80)), ("late90", dict(late_cut=.90)),
        ("mid30_70", dict(mid_lo=.30)), ("mid40_75", dict(mid_hi=.75)),
        ("all_numeric_finishes", dict(strict=False)),
        ("continuous_grid", dict(continuous_grid=True)),
        ("fraction_le_one", dict(exclude_over_one=True)),
    ]
    sensitivity = {name: fit(d, **kw)[0] for name, kw in specs}
    coverage = {
        "joined_driver_races": int(len(d)), "races": int(d.raceId.nunique()),
        "years": [int(d.year.min()), int(d.year.max())],
        "missing_personal_fastest_lap_note": "Inner join limits inference to driver-races represented in lap_times.csv.",
        "lap_one_excluded": "Standing-start lap is not a comparable full flying lap.",
        "fraction_over_one": int(d.fraction.gt(1).sum()),
    }
    verdict = "GREEN" if primary["adjusted_difference"] > 0 and primary["wild_cluster_bootstrap_ci95"][0] > 0 else \
              ("REFUTED" if primary["adjusted_difference"] < 0 and primary["wild_cluster_bootstrap_ci95"][1] < 0 else "RED")
    result = {"verdict": verdict, "primary": primary, "sensitivity": sensitivity,
              "coverage": coverage,
              "dataset_archive_sha256": sha256(args.archive),
              "seed": SEED, "python": platform.python_version(),
              "definitions": {"very_late": "fastest_lap/winner_laps >= 0.85",
                              "mid_race": "0.40 <= fastest_lap/winner_laps <= 0.70",
                              "classified": "status Finished or +N Lap(s)",
                              "outcome": "official positionOrder; larger is worse"}}
    (args.out / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    q[["raceId", "year", "round", "driverId", "grid", "grid_band", "positionOrder",
       "status", "fastest_lap", "winner_laps", "fraction", "late"]].to_csv(args.out / "analysis_sample.csv", index=False)

    labels = ["Primary", "Late >=80%", "Late >=90%", "Mid 30–70%", "Mid 40–75%",
              "All numeric", "Grid linear", "Fraction <=1"]
    rows = [primary] + list(sensitivity.values())
    est = np.array([x["adjusted_difference"] for x in rows])
    lo = np.array([x["wild_cluster_bootstrap_ci95"][0] for x in rows])
    hi = np.array([x["wild_cluster_bootstrap_ci95"][1] for x in rows])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    y = np.arange(len(labels))
    ax.errorbar(est, y, xerr=[est-lo, hi-est], fmt="o", color="#9b1c31", capsize=3)
    ax.axvline(0, color="#333", lw=1)
    ax.set_yticks(y, labels); ax.invert_yaxis()
    ax.set_xlabel("Adjusted finishing-position difference (very late minus mid-race)\nPositive means worse finish; 95% wild race-cluster bootstrap CI")
    ax.set_title("Personal-fastest-lap timing does not support the frozen detrimental claim")
    fig.tight_layout(); fig.savefig(args.out / "effect_sensitivity.png", dpi=180)


if __name__ == "__main__":
    main()
