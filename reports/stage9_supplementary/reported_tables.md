### Test metrics, all projects

| tolerance_days | model_type | n | prevalence | AUC-PR [95% CI] | ECE [95% CI] | precision | recall |
|---|---|---|---|---|---|---|---|
| 0 | xgboost | 5974 | 0.128 | 0.226 [0.203, 0.254] | 0.018 [0.011, 0.027] | 0.220 | 0.454 |
| 0 | logistic_regression | 5974 | 0.128 | 0.209 [0.191, 0.234] | 0.043 [0.035, 0.052] | 0.190 | 0.635 |
| 0 | random_forest | 5974 | 0.128 | 0.213 [0.191, 0.240] | 0.028 [0.020, 0.036] | 0.188 | 0.516 |
| 0 | prevalence | 5974 | 0.128 | 0.128 [0.120, 0.136] | 0.050 [0.042, 0.058] | 0.128 | 1.000 |
| 1 | xgboost | 5974 | 0.121 | 0.205 [0.183, 0.232] | 0.029 [0.021, 0.037] | 0.198 | 0.439 |
| 1 | logistic_regression | 5974 | 0.121 | 0.189 [0.172, 0.213] | 0.034 [0.028, 0.043] | 0.167 | 0.671 |
| 1 | random_forest | 5974 | 0.121 | 0.205 [0.183, 0.232] | 0.028 [0.021, 0.036] | 0.176 | 0.481 |
| 1 | prevalence | 5974 | 0.121 | 0.121 [0.112, 0.129] | 0.047 [0.039, 0.055] | 0.121 | 1.000 |
| 7 | xgboost | 5974 | 0.102 | 0.172 [0.153, 0.196] | 0.029 [0.022, 0.037] | 0.155 | 0.527 |
| 7 | logistic_regression | 5974 | 0.102 | 0.158 [0.142, 0.180] | 0.039 [0.031, 0.046] | 0.182 | 0.412 |
| 7 | random_forest | 5974 | 0.102 | 0.167 [0.148, 0.192] | 0.035 [0.028, 0.042] | 0.155 | 0.422 |
| 7 | prevalence | 5974 | 0.102 | 0.102 [0.095, 0.110] | 0.048 [0.040, 0.055] | 0.102 | 1.000 |

### XGBoost by project

| tolerance_days | scope | n | n_late | prevalence | AUC-PR [95% CI] |
|---|---|---|---|---|---|
| 0 | FLINK | 4753 | 480 | 0.101 | 0.151 [0.133, 0.176] |
| 0 | JBIDE | 925 | 182 | 0.197 | 0.370 [0.312, 0.442] |
| 0 | JRASERVER | 296 | 100 | 0.338 | 0.366 [0.298, 0.455] |
| 1 | FLINK | 4753 | 465 | 0.098 | 0.148 [0.130, 0.173] |
| 1 | JBIDE | 925 | 172 | 0.186 | 0.382 [0.320, 0.454] |
| 1 | JRASERVER | 296 | 83 | 0.280 | 0.235 [0.192, 0.301] |
| 7 | FLINK | 4753 | 423 | 0.089 | 0.133 [0.116, 0.156] |
| 7 | JBIDE | 925 | 152 | 0.164 | 0.344 [0.282, 0.419] |
| 7 | JRASERVER | 296 | 36 | 0.122 | 0.097 [0.069, 0.145] |

### Paired AUC-PR differences (XGBoost minus baseline)

| tolerance_days | comparison | auc_pr_difference | ci_low | ci_high |
|---|---|---|---|---|
| 0 | xgboost - logistic_regression | 0.017 | -0.002 | 0.036 |
| 0 | xgboost - random_forest | 0.014 | 0.001 | 0.026 |
| 0 | xgboost - prevalence | 0.099 | 0.079 | 0.123 |
| 1 | xgboost - logistic_regression | 0.016 | -0.002 | 0.034 |
| 1 | xgboost - random_forest | 0.000 | -0.008 | 0.008 |
| 1 | xgboost - prevalence | 0.085 | 0.066 | 0.108 |
| 7 | xgboost - logistic_regression | 0.014 | -0.002 | 0.030 |
| 7 | xgboost - random_forest | 0.004 | -0.005 | 0.014 |
| 7 | xgboost - prevalence | 0.069 | 0.053 | 0.092 |

### Sensitivity: per-project and leave-one-project-out

| tolerance_days | project | analysis | n_train | n_test | auc_pr_alternative | auc_pr_pooled | difference | ci_low | ci_high | alternative_better | pooled_better |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | FLINK | per_project | 2966 | 4753 | 0.145 | 0.151 | -0.006 | -0.027 | 0.013 | False | False |
| 0 | FLINK | leave_one_project_out | 20382 | 4753 | 0.130 | 0.151 | -0.021 | -0.033 | -0.011 | False | True |
| 0 | JBIDE | per_project | 14941 | 925 | 0.365 | 0.370 | -0.005 | -0.030 | 0.018 | False | False |
| 0 | JBIDE | leave_one_project_out | 8407 | 925 | 0.154 | 0.370 | -0.215 | -0.276 | -0.169 | False | True |
| 0 | JRASERVER | per_project | 5441 | 296 | 0.290 | 0.366 | -0.076 | -0.127 | -0.039 | False | True |
| 0 | JRASERVER | leave_one_project_out | 17907 | 296 | 0.565 | 0.366 | 0.199 | 0.119 | 0.271 | True | False |
| 1 | FLINK | per_project | 2966 | 4753 | 0.132 | 0.148 | -0.016 | -0.035 | 0.003 | False | False |
| 1 | FLINK | leave_one_project_out | 20382 | 4753 | 0.127 | 0.148 | -0.021 | -0.033 | -0.011 | False | True |
| 1 | JBIDE | per_project | 14941 | 925 | 0.391 | 0.382 | 0.009 | -0.017 | 0.043 | False | False |
| 1 | JBIDE | leave_one_project_out | 8407 | 925 | 0.145 | 0.382 | -0.238 | -0.298 | -0.184 | False | True |
| 1 | JRASERVER | per_project | 5441 | 296 | 0.232 | 0.235 | -0.003 | -0.033 | 0.023 | False | False |
| 1 | JRASERVER | leave_one_project_out | 17907 | 296 | 0.377 | 0.235 | 0.141 | 0.076 | 0.217 | True | False |
| 7 | FLINK | per_project | 2966 | 4753 | 0.102 | 0.133 | -0.030 | -0.051 | -0.012 | False | True |
| 7 | FLINK | leave_one_project_out | 20382 | 4753 | 0.119 | 0.133 | -0.014 | -0.025 | -0.003 | False | True |
| 7 | JBIDE | per_project | 14941 | 925 | 0.357 | 0.344 | 0.013 | -0.023 | 0.052 | False | False |
| 7 | JBIDE | leave_one_project_out | 8407 | 925 | 0.147 | 0.344 | -0.197 | -0.258 | -0.145 | False | True |
| 7 | JRASERVER | per_project | 5441 | 296 | 0.097 | 0.097 | -0.000 | -0.023 | 0.020 | False | False |
| 7 | JRASERVER | leave_one_project_out | 17907 | 296 | 0.223 | 0.097 | 0.125 | 0.033 | 0.247 | True | False |

### Sensitivity: isotonic versus Platt

| tolerance_days | calibration | brier | brier_ci_low | brier_ci_high | ece | ece_ci_low | ece_ci_high | auc_pr | auc_pr_ci_low | auc_pr_ci_high |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | platt | 0.107 | 0.102 | 0.113 | 0.018 | 0.011 | 0.027 | 0.226 | 0.203 | 0.254 |
| 0 | isotonic | 0.108 | 0.102 | 0.113 | 0.019 | 0.011 | 0.027 | 0.214 | 0.193 | 0.239 |
| 1 | platt | 0.104 | 0.098 | 0.110 | 0.029 | 0.021 | 0.037 | 0.205 | 0.183 | 0.232 |
| 1 | isotonic | 0.104 | 0.098 | 0.110 | 0.024 | 0.018 | 0.033 | 0.193 | 0.174 | 0.217 |
| 7 | platt | 0.091 | 0.086 | 0.096 | 0.029 | 0.022 | 0.037 | 0.172 | 0.153 | 0.196 |
| 7 | isotonic | 0.091 | 0.086 | 0.097 | 0.030 | 0.022 | 0.037 | 0.167 | 0.148 | 0.189 |
