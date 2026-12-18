# Credit card research | Local simulation only

I. Yeh (2009), Default of Credit Card Clients, UCI Machine Learning Repository, [DOI 10.24432/C55S3H](https://doi.org/10.24432/C55S3H), CC BY 4.0. The project uses the pinned workbook and its second header row. See [source manifest](../data/manifests/UCI-CC.json) and [machine-readable model card](../models/credit/card.json). The application ships derived data-only weights and aggregate statistics. Raw rows are excluded.

## Experiment

At the end of September 2005, use the previous six observed months in Taiwan to estimate the next-month default label. Amounts are in New Taiwan dollars. The 19 predictors are LIMIT_BAL, the six repayment codes PAY_0 and PAY_2 through PAY_6, six bill amounts and six payment amounts, most recent month first. Repayment codes are categorical, including codes 0 and -2 whose interpretation is left unspecified. ID, sex, education, marital status, age and target are excluded. Age is used for evaluation only. No missing cells were observed.

The export had 30,000 records. A conservative exact-match rule excluding ID removed 35 repeated rows. Different clients can have identical records, so this choice may underrepresent common profiles. A grouped, stratified 20-fold assignment with seed 57 places 14 folds in training, three in validation and three in final testing. Identical predictor vectors stay together. There are 20,973 training, 4,491 validation and 4,501 test cases. Only training data fits the preprocessing and classifier. Numeric fields use median imputation and standard scaling. Repayment codes use one-hot encoding. The API requires complete inputs within observed training ranges.

The validation criterion was average precision, a non-interpolated summary of the precision-recall curve. Each non-baseline model used its best validation F1 cutoff at increments of 0.05. The majority baseline predicts no defaults. No class resampling was used. Model and thresholds were fixed before comparison on the held-out set.

| Test result | ROC AUC | Average precision | F1 | Brier |
|---|---:|---:|---:|---:|
| Majority baseline | 0.500 | 0.222 | 0.000 | 0.222 |
| Logistic regression | 0.760 | 0.535 | 0.536 | 0.137 |
| Decision tree | 0.747 | 0.497 | 0.516 | 0.139 |
| Random forest | 0.773 | 0.560 | 0.551 | 0.135 |

At a cutoff of 0.30 the selected forest detected 536 of 998 defaults and missed 462. It raised 411 false alarms and correctly cleared 3,092 negatives. Recall was 53.7% and precision 56.6%. The 95% percentile interval for ROC AUC is 0.755 to 0.791 from 200 row bootstrap samples. This interval does not reflect possible dependence between profiles or deployment drift. Calibration differs across score ranges. In the highest test bin, mean estimated probability was 62.6% and the observed share was 70.9%.

The age-group audit in the card reports support, recall and false-positive rates. Selected-model recall varies from 51.7% to 55.5% across these three groups. This alone cannot establish fairness. Permuting one column on validation estimates global sensitivity. Correlated predictors can obscure effects and no causal explanation follows.

## Safe demo boundary

The experiment has historical and geographic selection limits, potential proxy bias and no external validation. Never use it to approve loans, assess real people or estimate Indian portfolio delinquency. Editable Low, Medium and High bands are presentation aids. They do not change the model or evaluation cutoff.

The server checks the SHA-256 of the compressed JSON model and binds admin activation to the model card hash. It rejects inactive, corrupted or mismatched artifacts. This assumes a trusted source checkout. Hashes are not signatures. Retraining is offline. A changed card needs fresh review. The service accepts neither uploaded models nor executable pickle files.

![Credit comparison on local Chrome](credit.png)
