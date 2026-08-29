"""SIMULATED A/B test: would a new checkout experience lift session conversion?

  >>> This is a SIMULATION, not a real randomised experiment. <<<
  - The BASELINE conversion rate and the population come from real REES46 data
    (the `ab_test_sessions` table built by sql/06_ab_test_dataset.sql).
  - The random split into control/treatment and the treatment effect are
    generated here with a FIXED SEED so the result is identical every run.

What this script does, in order:
  1. Load the real session-level outcomes.
  2. Do a power calculation: how many sessions per arm to detect the target lift?
  3. Draw a realistically-sized random sample and randomly assign control/treatment.
  4. Inject a known, simulated treatment effect into the treatment arm.
  5. Analyse it as if it were a real test:
       two-proportion z-test, chi-square, (Fisher on the sample),
       confidence interval for the absolute difference, practical-significance check.
  6. Repeat the test on the FULL population to show statistical vs practical significance.
  7. Write analytics/exports/ab_test_results.csv for Power BI.

Run:  python src/ab_test.py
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

EXPORT = Path(__file__).resolve().parents[1] / "analytics" / "exports" / "ab_test_results.csv"


def load_sessions() -> pd.DataFrame:
    """Real session outcomes: one row per session, converted in {0,1}."""
    return pd.read_sql("SELECT session_id, converted FROM ab_test_sessions", get_engine())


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

    sample_result = simulate(df, n_per_arm=n_needed, rng=rng)
    _print_report("SIMULATED TEST  (properly powered sample)", sample_result)

    full_result = simulate(df, n_per_arm=None, rng=np.random.default_rng(SEED))
    _print_report("SAME EFFECT, FULL POPULATION  (~4.6M per arm)", full_result)

    print(
        "\nNote: both runs inject the SAME true effect. The full-population run has a "
        "far smaller p-value and a tighter CI - more data buys certainty, not a bigger "
        "effect. Statistical significance is about confidence that the effect is non-zero; "
        "business significance is whether the effect is big enough to act on."
    )

    out = pd.DataFrame([
        {"scenario": "powered_sample", **sample_result},
        {"scenario": "full_population", **full_result},
    ])
    out["seed"] = SEED
    out["simulated_true_relative_uplift_pct"] = SIMULATED_RELATIVE_UPLIFT * 100
    EXPORT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(EXPORT, index=False)
    print(f"\nWrote {EXPORT.relative_to(Path.cwd())}")


if __name__ == "__main__":
    main()
