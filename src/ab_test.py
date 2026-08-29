"""SIMULATED A/B test: would a new checkout experience lift session conversion?

  >>> This is a SIMULATION, not a real randomised experiment. <<<
  - The BASELINE conversion rate and the population come from real REES46 data
    (the `ab_test_sessions` table built by sql/06_ab_test_dataset.sql).
  - The random split into control/treatment and the treatment effect are
    generated here with a FIXED SEED so the result is identical every run.

What this script does, in order:
  1. Load the real session-level outcomes (ORDER BY session_id -> reproducible).
  2. Power calculation: how many sessions per arm to detect the target lift?
  3. Run ONE simulated experiment at that sample size (seed 42): draw the
     sample, randomise 50/50, inject a known +6% relative effect, then analyse
     it as a real test - two-proportion z-test, chi-square, Fisher (on the
     sample), Newcombe CI for the absolute difference, practical-significance.
  4. EMPIRICAL POWER: repeat the whole experiment on 400 fresh draws and report
     the share that reach p < 0.05 (should be ~0.80).
  5. Run the same effect on the FULL population (statistical vs practical sig).
  6. Write analytics/exports/ab_test_results.csv for Power BI.

Run:  python src/ab_test.py     (~60s, mostly the 400-run power check)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportion_confint,
    proportions_ztest,
)

from db import get_engine

# ---- Experiment parameters (all decided up front, as you must in a real test) --
SEED = 42
TARGET_RELATIVE_UPLIFT = 0.06      # we want to be able to detect a +6% relative lift
SIMULATED_RELATIVE_UPLIFT = 0.06   # the "true" effect we secretly inject
ALPHA = 0.05                       # 5% false-positive rate
POWER = 0.80                       # 80% chance of detecting the effect if it's real
MDE_PRACTICAL_PP = 0.30            # min effect the business cares about: +0.30 percentage points
N_POWER_REPS = 400                 # replications for the empirical-power check

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "analytics" / "exports" / "ab_test_results.csv"


def ensure_base_table() -> None:
    """Create ab_test_sessions from sql/06 if it isn't there yet, so this
    script works straight after ingestion without a manual SQL step."""
    from db import get_conn

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.ab_test_sessions')")
        if cur.fetchone()[0] is None:
            print("ab_test_sessions not found - building it from sql/06 ...")
            cur.execute((ROOT / "sql" / "06_ab_test_dataset.sql").read_text())
            conn.commit()


def load_sessions() -> pd.DataFrame:
    """Real session outcomes: one row per session, converted in {0,1}.

    ORDER BY is essential: PostgreSQL does not guarantee row order without it,
    and the simulation's random sampling must see the same rows in the same
    order every run to be reproducible.
    """
    ensure_base_table()
    return pd.read_sql(
        "SELECT session_id, converted FROM ab_test_sessions ORDER BY session_id",
        get_engine(),
    )


def required_sample_size(p0: float, rel_uplift: float) -> int:
    """Sessions PER ARM needed for the target power, using the effect size for
    two independent proportions (Cohen's h)."""
    p1 = p0 * (1 + rel_uplift)
    h = 2 * np.arcsin(np.sqrt(p1)) - 2 * np.arcsin(np.sqrt(p0))
    n = NormalIndPower().solve_power(effect_size=h, alpha=ALPHA, power=POWER, alternative="two-sided")
    return int(np.ceil(n))


def run_two_proportion_test(conv_c: int, n_c: int, conv_t: int, n_t: int) -> dict:
    """Everything a stakeholder asks for about a conversion comparison."""
    p_c, p_t = conv_c / n_c, conv_t / n_t
    abs_uplift = p_t - p_c
    rel_uplift = abs_uplift / p_c

    # --- Two-proportion z-test (the right default for comparing two rates) ---
    # Not a t-test: the outcome is binary (0/1), its variance is p(1-p) - fixed
    # by the mean - so the normal approximation for proportions applies directly.
    z_stat, p_value = proportions_ztest([conv_t, conv_c], [n_t, n_c], alternative="two-sided")

    # --- Chi-square test of independence (equivalent here; reported for cross-check) ---
    table = np.array([[conv_t, n_t - conv_t], [conv_c, n_c - conv_c]])
    chi2, chi2_p, _, _ = stats.chi2_contingency(table, correction=False)

    # --- Fisher's exact: only sensible on small/imbalanced tables; skip if huge ---
    if table.sum() <= 200_000:
        _, fisher_p = stats.fisher_exact(table)
    else:
        fisher_p = np.nan  # not needed: with millions of rows the z-test is exact enough

    # --- 95% CI for the ABSOLUTE difference in conversion (Newcombe method) ---
    ci_low, ci_high = confint_proportions_2indep(
        conv_t, n_t, conv_c, n_c, method="newcomb", compare="diff", alpha=ALPHA
    )

    return {
        "n_control": n_c,
        "n_treatment": n_t,
        "conv_control": conv_c,
        "conv_treatment": conv_t,
        "rate_control": p_c,
        "rate_treatment": p_t,
        "abs_uplift_pp": abs_uplift * 100,
        "rel_uplift_pct": rel_uplift * 100,
        "z_stat": z_stat,
        "p_value": p_value,
        "chi2": chi2,
        "chi2_p": chi2_p,
        "fisher_p": fisher_p,
        "ci95_low_pp": ci_low * 100,
        "ci95_high_pp": ci_high * 100,
        "significant_5pct": bool(p_value < ALPHA),
        "practically_significant": bool(ci_low * 100 >= MDE_PRACTICAL_PP),
    }


def simulate(df: pd.DataFrame, n_per_arm: int | None, rng: np.random.Generator) -> dict:
    """Randomly assign, inject the simulated effect, return the test result."""
    if n_per_arm is not None:
        df = df.sample(n=min(2 * n_per_arm, len(df)), random_state=rng.integers(1 << 32))
    df = df.copy()

    # 50/50 randomisation
    df["group"] = rng.integers(0, 2, size=len(df))  # 0 = control, 1 = treatment

    control = df[df.group == 0]
    treat = df[df.group == 1].copy()

    # Inject the simulated treatment effect:
    # move treatment's true rate from p0 to p0*(1+uplift) by converting a share
    # of its non-converters:  flip_prob = (p1 - p0) / (1 - p0)
    p0 = control["converted"].mean()
    flip_prob = (p0 * SIMULATED_RELATIVE_UPLIFT) / (1 - p0)
    non_conv = treat["converted"] == 0
    flips = rng.random(non_conv.sum()) < flip_prob
    treat.loc[non_conv, "converted"] = flips.astype(int)

    return run_two_proportion_test(
        int(control["converted"].sum()), len(control),
        int(treat["converted"].sum()), len(treat),
    )


def empirical_power(df: pd.DataFrame, n_per_arm: int, reps: int, seed: int) -> dict:
    """Run the whole simulated experiment `reps` times on fresh random draws.

    The share of runs that reach p < ALPHA is the test's *empirical* power - it
    should land near the POWER we designed for (0.80). This is what tells us a
    single non-significant draw is normal sampling variation, not a broken test.
    """
    rng = np.random.default_rng(seed)
    sig = 0
    uplifts, pvals = [], []
    for _ in range(reps):
        r = simulate(df, n_per_arm=n_per_arm, rng=rng)
        sig += r["significant_5pct"]
        uplifts.append(r["abs_uplift_pp"])
        pvals.append(r["p_value"])
    return {
        "reps": reps,
        "empirical_power": sig / reps,
        "mean_abs_uplift_pp": float(np.mean(uplifts)),
        "median_p_value": float(np.median(pvals)),
    }


def _print_report(title: str, r: dict) -> None:
    print(f"\n===== {title} =====")
    print(f"  control   : {r['conv_control']:>9,} / {r['n_control']:>10,}  = {r['rate_control']*100:.3f}%")
    print(f"  treatment : {r['conv_treatment']:>9,} / {r['n_treatment']:>10,}  = {r['rate_treatment']*100:.3f}%")
    print(f"  absolute uplift : {r['abs_uplift_pp']:+.3f} pp")
    print(f"  relative uplift : {r['rel_uplift_pct']:+.2f}%")
    print(f"  z = {r['z_stat']:.3f}   p-value = {r['p_value']:.2e}")
    print(f"  chi-square p = {r['chi2_p']:.2e}   Fisher p = {r['fisher_p']}")
    print(f"  95% CI for absolute uplift : [{r['ci95_low_pp']:+.3f} pp , {r['ci95_high_pp']:+.3f} pp]")
    print(f"  statistically significant (a=0.05) : {r['significant_5pct']}")
    print(f"  practically significant (CI low >= +{MDE_PRACTICAL_PP} pp) : {r['practically_significant']}")


def main() -> None:
    rng = np.random.default_rng(SEED)
    df = load_sessions()
    p0 = df["converted"].mean()
    print(f"Real baseline session conversion : {p0*100:.3f}%  (n = {len(df):,} sessions)")

    n_needed = required_sample_size(p0, TARGET_RELATIVE_UPLIFT)
    print(f"Power analysis: to detect a +{TARGET_RELATIVE_UPLIFT*100:.0f}% relative lift "
          f"at {int(POWER*100)}% power / a={ALPHA} -> ~{n_needed:,} sessions PER ARM "
          f"({2*n_needed:,} total).")

    # --- one example experiment at the powered sample size (seed 42) ----------
    sample_result = simulate(df, n_per_arm=n_needed, rng=rng)
    _print_report("ONE SIMULATED TEST  (powered sample, seed 42)", sample_result)
    if not sample_result["significant_5pct"]:
        print("  -> this particular draw is not significant; the power check below "
              "shows that's expected ~20% of the time.")

    # --- empirical power: repeat the experiment on many fresh draws ----------
    power = empirical_power(df, n_needed, reps=N_POWER_REPS, seed=SEED + 1)
    print(f"\n===== EMPIRICAL POWER  ({power['reps']} independent simulated tests) =====")
    print(f"  significant at a=0.05 in {power['empirical_power']*100:.1f}% of runs "
          f"(designed for {POWER*100:.0f}%)")
    print(f"  mean observed absolute uplift : {power['mean_abs_uplift_pp']:+.3f} pp")
    print(f"  median p-value                : {power['median_p_value']:.4f}")

    # --- the same effect measured on the full population --------------------
    full_result = simulate(df, n_per_arm=None, rng=np.random.default_rng(SEED))
    _print_report("SAME EFFECT, FULL POPULATION  (~4.6M per arm)", full_result)

    print(
        "\nReading it: the test is correctly powered (~80% of draws detect the effect). "
        "A single run can still land just short of significance - which is why the "
        "confidence interval and the effect size matter more than the significant/"
        "not-significant label. On the full population the same effect is unambiguous: "
        "more data buys certainty, not a bigger effect."
    )

    out = pd.DataFrame([
        {"scenario": "example_powered_draw", **sample_result},
        {"scenario": "full_population", **full_result},
    ])
    out["seed"] = SEED
    out["simulated_true_relative_uplift_pct"] = SIMULATED_RELATIVE_UPLIFT * 100
    out["empirical_power_pct"] = round(power["empirical_power"] * 100, 1)
    out["power_reps"] = power["reps"]
    out["mean_abs_uplift_pp_over_reps"] = round(power["mean_abs_uplift_pp"], 3)
    EXPORT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(EXPORT, index=False)
    print(f"\nWrote {EXPORT.relative_to(Path.cwd())}")


if __name__ == "__main__":
    main()
