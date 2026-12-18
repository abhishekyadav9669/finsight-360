"""Pure data model format. No pickle loading or executable model files."""

import math
import struct

STATUS = ["PAY_0", *[f"PAY_{i}" for i in range(2, 7)]]
NUMERIC = [
    "LIMIT_BAL",
    *[f"{p}{i}" for p in ("BILL_AMT", "PAY_AMT") for i in range(1, 7)],
]
FEATURES = NUMERIC + STATUS


def score(model, record):
    values = [
        (record[k] - m) / s for k, m, s in zip(NUMERIC, model["mean"], model["scale"])
    ]
    for k in STATUS:
        values.extend(float(record[k] == v) for v in model["levels"][k])
    if model["kind"] == "logistic":
        z = model["intercept"] + sum(
            w * x for w, x in zip(model["weights"], values, strict=True)
        )
        return 1 / (1 + math.exp(-max(-700, min(700, z))))
    # sklearn tree comparisons use float32 inputs, double thresholds.
    values = [struct.unpack("f", struct.pack("f", v))[0] for v in values]
    probabilities = []
    for tree in model["trees"]:
        i = 0
        while tree[i][0] != -1:
            left, right, feature, cut = tree[i]
            i = left if values[feature] <= cut else right
        probabilities.append(tree[i][1])
    return sum(probabilities) / len(probabilities)
