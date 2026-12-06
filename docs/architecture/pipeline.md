# Architecture

Mermaid diagrams (rendered by GitHub). The modules named are under `src/schedule_guard/`.

## Pipeline: one command, `make reproduce`

```mermaid
flowchart LR
    subgraph source["Source (data/raw, gitignored)"]
        Z["Public Jira Dataset zip<br/>5.8 GB, MD5-checked<br/>2.7M issues, 16 repos"]
    end
    subgraph mongo["Project MongoDB (127.0.0.1:27018, auth)"]
        RAW[("raw_issues<br/>100,010")]
        CLEAN[("issues · issue_changes<br/>comments · versions")]
        LAB[("labels<br/>29,826")]
        PRED[("predictions<br/>186,180")]
        EXP[("explanations<br/>17,922<br/>feature_importance")]
        MOD[("models<br/>12 current")]
        EXC[("exclusions")]
    end
    Z -- "ingest/importer<br/>stream, 3 projects" --> RAW
    RAW -- "clean/cleaner<br/>normalise + validate" --> CLEAN
    CLEAN -- "labels/labeller<br/>late at 0/1/7 days" --> LAB
    RAW & CLEAN & LAB -. "dropped records" .-> EXC
    CLEAN & LAB -- "features/<br/>36 features at commitment" --> T["features.parquet<br/>(data/interim)"]
    T -- "models/train<br/>tune · calibrate · refit" --> MOD
    T --> PRED
    MOD -- "explain/<br/>TreeSHAP + template" --> EXP
    PRED & EXP & MOD -- "read-only user sg_app" --> APP["Streamlit app<br/>risk list · issue · importance"]
    PRED -- "evaluate/final<br/>(once, logged)" --> R["reports/stage8_final"]
```

## Where leakage is prevented

```mermaid
flowchart TB
    S["Snapshot = commitment<br/>(first fix version assigned)"]
    F["Features: only data at or before the snapshot<br/>values rebuilt from issue_changes<br/>resolution state from its changelog<br/>other issues' outcomes only once known"]
    L["Label: deadline set before resolution<br/>and before the release day ended"]
    SP["Splits: time-ordered, test from 2019-07-12<br/>embargo: training outcomes known<br/>before each evaluation block"]
    TU["Tuning, calibration, threshold:<br/>development folds only"]
    TE["Test period: scored once,<br/>every access logged"]
    S --> F & L
    F & L --> SP --> TU --> TE
```

Each box is tested:

| Box | Tests |
|---|---|
| Features | `tests/leakage/test_feature_leakage.py`, `test_harness_detects_leaks.py` |
| Label | `tests/leakage/test_label_deadline_before_resolution.py` |
| Splits | `tests/leakage/test_splits.py` |
| Tuning, calibration, threshold | `tests/leakage/test_training_ignores_test.py` |
| Test period | `reports/stage8_final/test_access_log.csv` |

## Data contract

Field-by-field: [`docs/data_model.md`](../data_model.md). Decisions:
[`docs/decisions/`](../decisions/).

Maintained by Group 11.
