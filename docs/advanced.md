# Advanced analytics

Open Advanced ML as an analyst or admin. These reports have their own snapshot and use the full published demo independently of the Overview filters. The bank experiment uses separate public records as described in bank-study.md. All other screens use simulated INR data through 1 December 2026.

## Borrower groups

One row per funded borrower aggregates distinct loan contracts through the cutoff. Only successful principal allocations through that date reduce outstanding principal. An installment counts as on time if fully covered by its due date. The rate uses installments due by the cutoff. Of 695 borrowers, 18 lack a due installment and receive the median rate. IDs only group rows and determine a stable order. Only the four numeric features enter clustering.

The model standardizes inputs, then compares K-means with two through eight clusters at seeds 57, 71 and 103 with six initializations per seed. Choose the greatest mean silhouette with minimum cluster size 10 and mean pairwise adjusted Rand index at least 0.75. Show seed 57 group means in original units, ordered by funding amount. Insufficient data or identical profiles yield a message. The two selected groups have 491 and 204 members, silhouette 0.3983 and stability 1. Their average on-time shares are similar at 35.52% and 35.32%. The labels describe lower versus higher funding and average loan count below versus above 1.5. They cannot determine eligibility.

## Forecast

Count funded contracts by calendar month, including zero months within complete coverage. Exclude the two partial boundary months of the 730-day fixture. January 2025 through November 2026 gives 23 full months. After 12 months, each expanding origin predicts the next one to three observed months. All methods use identical origins. The seasonal method repeats last year's corresponding month. The last-value and trailing three-month mean methods hold their point estimates constant over the three horizons.

The three-month mean won by mean absolute error over 30 origin and horizon combinations. MAE was 11.73 loans and RMSE 14.43 loans. Estimates for December 2026 through February 2027 are 61.7 loans per month. For each horizon, the displayed range adds and subtracts the empirical 90th percentile of absolute errors using the higher order statistic, floored at zero. There are only 11, 10 and 9 errors respectively. This is a descriptive range with no coverage guarantee. With fewer than eight errors no range is shown. Twelve months without a backtest uses the last observation. Shorter series yield no forecast. The forecast export includes individual backtest predictions.

## Alerts

Successful repayments are compared to their installment limits and checked for matching schedule, timestamp and amount. Statistical flags use positive payments, at least ten observations and nonzero spread. They use 1.5 IQR fences and population Z-scores beyond three standard deviations. Monthly changes exceeding 50% are flagged when the preceding month had at least ten funded loans. The current run yields 723 alerts, which can include multiple rules on one payment. No flag proves fraud.

A separate fixture with 43 payments and two monthly counts tests a duplicate, an extreme amount, a zero and a monthly shift. It identified all four planted references with no extra references. This small controlled test does not estimate real-world accuracy. Reviews store decisions and reasons separately from payment records. The API records revision history and an audit entry in a transaction. Exports include every alert with its latest status.

## Versioning

The synthetic results are saved under finsight_analytics.advanced with a key derived from the method version, input snapshot, cutoff and analysis type. Review entries and revisions live in finsight_app.anomaly_reviews and anomaly_history. ZIP exports verify their version. Results use a local data version and are designed for this demo scale.
