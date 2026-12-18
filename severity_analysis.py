"""
Severity weighting sensitivity analysis.

Each step is a function that returns tables, so the Streamlit app can show the
same results. Running this file directly prints the full report:

    python severity_analysis.py
"""

import pandas as pd
import numpy as np

from natural_disaster_calculation import calculate_severity

DAMAGE = "Total Damage, Adjusted ('000 US$)"

# Weights tested in the analysis.
HUMAN_WEIGHTS = [0.5, 0.6, 0.7, 0.8]                # deaths share of humanitarian
OVERALL_WEIGHTS = [20, 25, 30, 40, 50, 60, 70, 80]  # humanitarian % of overall

# Baselines used when this file is run directly.
HUMAN_BASELINE = 0.7
OVERALL_BASELINE = 25


def humanitarian_name(death_weight):
    death = round(death_weight * 100)
    return f"humanitarian_{death}_{100 - death}"


def overall_name(human_weight):
    return f"overall_{human_weight}_{100 - human_weight}"


def overlap_table(df, columns, baseline_col, top_n=100):
    """Share of the baseline's top-N records that each column also ranks top-N."""
    top_n = min(top_n, len(df))
    baseline = set(df.nlargest(top_n, baseline_col).index)

    rows = []
    for col in columns:
        overlap = len(baseline & set(df.nlargest(top_n, col).index))
        rows.append({
            "model": col,
            "overlap": overlap,
            "top_n": top_n,
            "percent": 100 * overlap / top_n if top_n else 0.0,
        })

    return pd.DataFrame(rows)


# ============================================================
# STEP 1: LOAD AND EXAMINE COMBINED DATASET
# ============================================================

def load_analysis_data(**severity_kwargs):
    """Same filtering, imputation and normalization as the production score."""
    return calculate_severity(**severity_kwargs)


def impact_profile(df):
    columns = [
        "deaths_imputed",
        "affected_imputed",
        "damage_imputed",
        "death_score",
        "affected_score",
        "damage_score",
    ]

    rows = []
    for col in columns:
        values = pd.to_numeric(df[col], errors="coerce")
        rows.append({
            "column": col,
            "missing": values.isna().sum(),
            "zero": (values == 0).sum(),
            "positive": (values > 0).sum(),
            "maximum": values.max(),
        })

    return pd.DataFrame(rows)


def imputation_counts(df):
    return {
        col: int(df[col].sum())
        for col in [
            "deaths_was_imputed",
            "affected_was_imputed",
            "damage_was_imputed",
        ]
    }


# ============================================================
# STEP 2: HUMANITARIAN SEVERITY SENSITIVITY ANALYSIS
# ============================================================

def add_humanitarian_models(df, weights=HUMAN_WEIGHTS):
    """Add one humanitarian column per deaths/affected split. Returns names."""
    names = []
    for w in weights:
        name = humanitarian_name(w)
        df[name] = w * df["death_score"] + (1 - w) * df["affected_score"]
        names.append(name)
    return names


def humanitarian_sensitivity(df, models, baseline_col):
    corr = df[models].corr(method="spearman")
    overlap = overlap_table(df, models, baseline_col)
    return corr, overlap


# ============================================================
# STEP 3: HUMANITARIAN VS ECONOMIC DAMAGE
# ============================================================

def humanitarian_vs_damage(df, models, humanitarian_col, min_group=30):
    """Correlations using only records with positive reported (not imputed) damage."""
    damage_df = df[df[DAMAGE] > 0].copy()
    economic = damage_df["damage_score"]

    by_model = pd.DataFrame({
        "model": models,
        "spearman": [damage_df[c].corr(economic, method="spearman") for c in models],
    })

    rows = []
    for disaster_type, group in damage_df.groupby("Disaster Type"):
        if len(group) >= min_group:
            rows.append({
                "Disaster Type": disaster_type,
                "n": len(group),
                "spearman": group[humanitarian_col].corr(
                    group["damage_score"], method="spearman"
                ),
            })

    return by_model, pd.DataFrame(rows), len(damage_df)


# ============================================================
# STEP 4: POSITIVE-IMPACT DISASTER STABILITY
# ============================================================

def positive_impact_correlations(df, models):
    positive_df = df[
        (df["deaths_imputed"] > 0) | (df["affected_imputed"] > 0)
    ]
    return positive_df[models].corr(method="spearman"), len(positive_df)


# ============================================================
# STEP 5: OVERALL SEVERITY WEIGHT SENSITIVITY
# ============================================================

def add_overall_models(df, humanitarian_col, weights=OVERALL_WEIGHTS):
    """First % = humanitarian weight, second % = economic damage weight."""
    names = []
    for human_weight in weights:
        name = overall_name(human_weight)
        df[name] = (
            (human_weight / 100) * df[humanitarian_col]
            + ((100 - human_weight) / 100) * df["damage_score"]
        )
        names.append(name)
    return names


def overall_sensitivity(df, models, baseline_col):
    """Returns (rank correlations, top-100 overlap, common complete-case data)."""
    corr = df[models].corr(method="spearman")
    complete_df = df.dropna(subset=models).copy()
    overlap = overlap_table(complete_df, models, baseline_col)
    return corr, overlap, complete_df


# ============================================================
# STEP 6: MOST SEVERE DISASTERS UNDER CURRENT WEIGHTS
# ============================================================

def top_disasters(complete_df, baseline_col, humanitarian_col, n=10):
    columns = [
        "DisNo.", "Source", "Country", "Disaster Type", "Start Year",
        "death_score", "affected_score", "damage_score",
    ]
    out = complete_df.nlargest(n, baseline_col)[columns].copy()
    out["humanitarian"] = complete_df.loc[out.index, humanitarian_col]
    out[baseline_col] = complete_df.loc[out.index, baseline_col]
    return out


# ============================================================
# STEP 7: TOP 100 FREQUENCY ACROSS WEIGHTS
# ============================================================

def top100_frequency(complete_df, models):
    top_n = min(100, len(complete_df))
    frequency = pd.Series(0, index=complete_df.index, name="top100_frequency")
    for col in models:
        frequency.loc[complete_df.nlargest(top_n, col).index] += 1
    return frequency


# ============================================================
# STEP 8: IMPUTATION ROBUSTNESS CHECK
# ============================================================

def imputation_check(complete_df, models, baseline_col):
    reported_df = complete_df[
        (~complete_df["deaths_was_imputed"])
        & (~complete_df["affected_was_imputed"])
        & (~complete_df["damage_was_imputed"])
        & complete_df["Total Deaths"].notna()
        & complete_df["Total Affected"].notna()
        & complete_df[DAMAGE].notna()
    ].copy()

    overlap = overlap_table(reported_df, models, baseline_col)
    corr = reported_df[models].corr(method="spearman")

    imputed_in_top100 = int(
        complete_df.nlargest(100, baseline_col)[
            ["deaths_was_imputed", "affected_was_imputed", "damage_was_imputed"]
        ].any(axis=1).sum()
    )

    return {
        "reported_df": reported_df,
        "overlap": overlap,
        "corr": corr,
        "imputed_in_top100": imputed_in_top100,
    }


# ============================================================
# FULL REPORT (python severity_analysis.py)
# ============================================================

def print_overlap(table):
    for row in table.itertuples():
        print(f"{row.model}: {row.overlap}/{row.top_n} ({row.percent:.1f}%)")


def main():
    analysis_df = load_analysis_data()

    # STEP 1
    print("Dataset shape:", analysis_df.shape)
    print("\nRecords by source:")
    print(analysis_df["Source"].value_counts())
    print("\nDisaster types:")
    print(analysis_df["Disaster Type"].value_counts())

    for row in impact_profile(analysis_df).itertuples():
        print(f"\n{row.column}")
        print("Missing:", row.missing)
        print("Zero:", row.zero)
        print("Positive:", row.positive)
        print("Maximum:", row.maximum)

    print("\nImputation counts:")
    for col, count in imputation_counts(analysis_df).items():
        print(col, count)

    # STEP 2
    humanitarian_models = add_humanitarian_models(analysis_df)
    human_baseline_col = humanitarian_name(HUMAN_BASELINE)
    corr, overlap = humanitarian_sensitivity(
        analysis_df, humanitarian_models, human_baseline_col
    )

    print("\n===================================")
    print("HUMANITARIAN RANK CORRELATIONS")
    print("===================================")
    print(corr.round(4).to_string())

    print("\n===================================")
    print("HUMANITARIAN TOP 100 OVERLAP")
    print("===================================")
    for row in overlap.itertuples():
        print(f"{row.model}: {row.overlap}/100 ({row.overlap}%)")

    # STEP 3
    analysis_df["humanitarian"] = analysis_df[human_baseline_col]
    analysis_df["economic"] = analysis_df["damage_score"]

    by_model, by_type, n_damage = humanitarian_vs_damage(
        analysis_df, humanitarian_models, "humanitarian"
    )

    print("\n===================================")
    print("HUMANITARIAN VS REPORTED DAMAGE")
    print("===================================")
    for row in by_model.itertuples():
        print(f"{row.model}: {row.spearman:.4f}")
    print("\nRecords with positive reported damage:", n_damage)

    print("\n===================================")
    print("CORRELATIONS BY DISASTER TYPE")
    print("===================================")
    for row in by_type.itertuples():
        print(f"{row[1]}: n={row.n}, correlation={row.spearman:.4f}")

    # STEP 4
    corr, n_positive = positive_impact_correlations(analysis_df, humanitarian_models)

    print("\n===================================")
    print("POSITIVE-IMPACT RANK CORRELATIONS")
    print("===================================")
    print(corr.round(4).to_string())
    print("\nPositive-impact records:", n_positive)

    # STEP 5
    severity_models = add_overall_models(analysis_df, "humanitarian")
    baseline_col = overall_name(OVERALL_BASELINE)
    corr, overlap, complete_df = overall_sensitivity(
        analysis_df, severity_models, baseline_col
    )

    print("\n===================================")
    print("OVERALL SEVERITY RANK CORRELATIONS")
    print("===================================")
    print(corr.round(4).to_string())

    print("\nComplete records:", len(complete_df))
    print("Excluded records:", len(analysis_df) - len(complete_df))

    print("\n===================================")
    print(f"TOP 100 OVERLAP WITH {OVERALL_BASELINE}/{100 - OVERALL_BASELINE} MODEL")
    print("===================================")
    print_overlap(overlap)

    # STEP 6
    print("\n===================================")
    print(f"TOP 10 DISASTERS: {OVERALL_BASELINE}/{100 - OVERALL_BASELINE} BASELINE")
    print("===================================")
    print(
        top_disasters(complete_df, baseline_col, "humanitarian")
        .round(2)
        .to_string(index=False)
    )

    # STEP 7
    frequency = top100_frequency(complete_df, severity_models)

    print("\n===================================")
    print("TOP 100 FREQUENCY")
    print("===================================")
    print(frequency.value_counts().sort_index().to_string())
    print(
        "\nDisasters appearing in every scenario:",
        (frequency == len(severity_models)).sum(),
    )

    # Verify that the baseline reproduces the production score.
    difference = (complete_df[baseline_col] - complete_df["severity_score"]).abs()
    print("\nMaximum difference from production severity:", difference.max())

    # STEP 8
    check = imputation_check(complete_df, severity_models, baseline_col)

    print("\n===================================")
    print("IMPUTATION ROBUSTNESS CHECK")
    print("===================================")
    print("All complete records:", len(complete_df))
    print("Fully reported records:", len(check["reported_df"]))

    print("\nTop 100 overlap within reported-only records:")
    print_overlap(check["overlap"])

    print("\nRank correlations on reported-only records:")
    print(check["corr"].round(4).to_string())

    print(
        "\nBaseline top 100 with at least one imputed impact:",
        check["imputed_in_top100"],
    )


if __name__ == "__main__":
    main()
