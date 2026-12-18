# Pre-call subscription experiment

This research uses UCI Bank Marketing, bank-full.csv, DOI 10.24432/C5K306. See data/manifests/UCI-BM.json for the pinned archive, table checksum and CC BY 4.0 attribution. The bundled source notes cite Moro, Laureano and Cortez (2011), Using Data Mining for Bank Direct Marketing. Data covers historical marketing at a Portuguese bank. This is an aggregate experiment with no customer search, outreach or individual scoring endpoint.

## Question and design

The binary target is whether the client subscribed to a term deposit. At the pre-call decision point, the account indicators default, housing and loan, historical balance and prior campaign information pdays, previous and poutcome are assumed available. The data dictionary's negative pdays sentinel is retained. Unknown campaign outcome remains a category. No input nulls were present. Direct identifiers were unavailable. Age, employment, marital status and education are excluded. Current call duration, channel, day, month and campaign count are excluded to avoid using information recorded as part of the current contact. The target is never a feature. No loan outcomes or DEMO-FIN records are joined.

The source notes specify date order. After exact duplicate removal, all 45,211 records remain. We preserve that order and move the approximate 70/15/15 cutoffs to nearby changes of contact day. Training has 31,671 rows with 1,845 positives. Validation has 7,062 with 807 positives. Testing has 6,478 with 2,637 positives. Lack of client IDs prevents ruling out repeat contacts across periods.

A scikit-learn pipeline fits median imputation, scaling and one-hot encoding on training data alone. Unknown categories at evaluation are ignored. We use seed 57 and no resampling. Validation average precision selects the model. Each non-baseline threshold maximizes validation F1 on a 0.05 to 0.95 grid in steps of 0.05. The majority baseline predicts no subscriptions. All choices precede the held-out comparison.

## Results

| Model | Validation AP | Test AP | Test ROC AUC | Test F1 | Test Brier |
|---|---:|---:|---:|---:|---:|
| Majority | 0.1143 | 0.4071 | 0.5000 | 0.0000 | 0.4071 |
| Logistic regression | 0.2718 | 0.5777 | 0.6621 | 0.5795 | 0.3286 |
| Decision tree | 0.1794 | 0.4361 | 0.5282 | 0.5127 | 0.3579 |
| Random forest | 0.2481 | 0.5333 | 0.6343 | 0.5854 | 0.3486 |

AP denotes average precision. The selected logistic model has an approximate 95% test AP interval of 0.5584 to 0.5956 from 200 row bootstrap samples. This interval assumes independent observations and misses temporal and repeated-client dependence. At threshold 0.05 it produced 864 true negatives, 2,977 false positives, 347 false negatives and 2,290 true positives. Precision was 43.48%, recall 86.84% and accuracy 48.69%.

The subscription rate increased from 5.83% in training to 40.71% in testing. Test calibration bins show systematic underestimation. This limits transfer to another campaign. Review campaign mix, calibration and time drift before any further experiment. Do not contact or rank individuals, infer causal effects, or use this study to make credit decisions.

## Reproduction

From an activated project environment, place the verified archive at data/raw/bank+marketing.zip. Run python -m scripts.train_bank to rebuild models/bank/card.json and model.json.gz. The card records feature order, package versions, trainer hash, split hashes, fitted estimator settings, validation tradeoffs, confusion matrices and calibration bins. The compressed model stores JSON parameters only. Training checks restored test probabilities against scikit-learn to an absolute tolerance of 1e-12. Run python -m scripts.bank_notebook to repeat in a temporary folder, compare the results with the reference and build notebooks/03_bank_marketing.ipynb. The app displays the saved results without requiring the raw archive.
