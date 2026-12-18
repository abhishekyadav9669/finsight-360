"""Execute trusted cells defined here to build the separate bank research notebook."""

from contextlib import redirect_stdout
from io import StringIO
import nbformat as nb
from scripts.audit import ROOT

CELLS = [
    (
        "md",
        """# Term deposit subscriptions before a marketing call
FinSight 360 · UCI Bank Marketing, bank-full.csv · DOI 10.24432/C5K306

This isolated study asks whether earlier account and campaign information can separate subscription outcomes. It does not score real people for contact. Run from the project root or notebooks folder with the verified archive in data/raw. Reproduction trains in a temporary folder. Only aggregate results are shown.""",
    ),
    (
        "py",
        """from pathlib import Path
import sys, json, tempfile
root = Path.cwd() if Path("data/manifests").exists() else Path.cwd().parent
sys.path.insert(0, str(root))
from scripts.train_bank import FEATURES, source, boundaries, train
frame, table_hash = source()
train_rows, validation, test = boundaries(frame)
assert train_rows[-1] < validation[0] < test[0]
assert set(FEATURES).isdisjoint({"y", "duration", "day", "month", "campaign", "contact"})
print("Predictors", FEATURES)
for name, rows in zip(["Training","Validation","Test"], (train_rows,validation,test)):
    print(name, len(rows), "subscription rate", round(100*(frame.y.iloc[rows]=="yes").mean(),2),"%")""",
    ),
    (
        "md",
        """## Evaluation design
The archive documents date order. Preserve row order and move the split to day boundaries. IDs are unavailable, so the same client may appear in more than one period. Fit preprocessing only on training rows. Compare a majority baseline, logistic regression, decision tree and random forest. Select using validation average precision. Pick each threshold by validation F1 before evaluating the final period.""",
    ),
    (
        "py",
        """with tempfile.TemporaryDirectory() as folder:
    card = train(Path(folder))
reference = json.loads((root/"models/bank/card.json").read_text())
print("Selected model", card["selected"])
print("Matching artifact hash", card["sha256"] == reference["sha256"])
print("Model / validation AP / test AP / test ROC AUC / F1 / Brier")
for name, result in card["models"].items():
    metrics = result["test"]
    print(name, round(result["validation"]["average_precision"],4),
          *[round(metrics[m],4) for m in ("average_precision","roc_auc","f1","brier")])
    assert all(abs(metrics[m]-reference["models"][name]["test"][m]) < 1e-8
               for m in ("average_precision","roc_auc","f1","brier"))""",
    ),
    (
        "py",
        """chosen=card["models"][card["selected"]]["test"]
print("Threshold",chosen["threshold"])
print("Confusion matrix (actual rows, predicted columns)",chosen["matrix"])
print("Test AP bootstrap interval",card["average_precision_ci"])
print("Estimated and observed probabilities by test bin")
for estimate, observed in zip(chosen["calibration"]["estimated"],chosen["calibration"]["observed"]):
    print(round(estimate,3),round(observed,3))""",
    ),
    (
        "md",
        """## Interpretation
The final campaign period had far more subscriptions than training. The selected model ranks outcomes better than the constant baseline on average precision, yet substantially understates observed subscription rates and produces many false positives. Before any new experiment, investigate the change in campaign mix, validate on a later period and reassess calibration. These historical outcomes provide no evidence about loan repayment or effects of contacting a customer.

Source attribution, training parameters and limitations are in docs/bank-study.md and models/bank/card.json.""",
    ),
]


def build():
    notebook = nb.v4.new_notebook(
        metadata={
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            }
        }
    )
    scope = {}
    count = 0
    for number, (kind, text) in enumerate(CELLS):
        if kind == "md":
            cell = nb.v4.new_markdown_cell(text)
        else:
            count += 1
            output = StringIO()
            with redirect_stdout(output):
                exec(compile(text, "bank study", "exec"), scope)
            print(output.getvalue())
            cell = nb.v4.new_code_cell(
                text,
                execution_count=count,
                outputs=[
                    nb.v4.new_output("stream", name="stdout", text=output.getvalue())
                ],
            )
        cell["id"] = "bank-" + str(number)
        notebook.cells.append(cell)
    nb.validate(notebook)
    nb.write(notebook, ROOT / "notebooks/03_bank_marketing.ipynb")


if __name__ == "__main__":
    build()
