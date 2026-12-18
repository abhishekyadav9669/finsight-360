"""Rebuild both studies in a temporary directory and check the packaged evidence."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from threadpoolctl import threadpool_limits

from scripts import train_bank, train_models
from scripts.audit import ROOT


def verify(folder, family, artifact, keys):
    saved = ROOT / "models" / family
    expected = json.loads((saved / "card.json").read_bytes())
    rebuilt = json.loads((folder / "card.json").read_bytes())
    for base, card in ((saved, expected), (folder, rebuilt)):
        if sha256((base / artifact).read_bytes()).hexdigest() != card["sha256"]:
            raise ValueError(f"{family} file and card disagree")
    for key in ("sha256", "seed", "target", "features", "selected", "models", *keys):
        if rebuilt[key] != expected[key]:
            raise ValueError(f"{family} did not reproduce {key}")
    if rebuilt["target"] in rebuilt["features"]:
        raise ValueError("Target in training features")
    print(
        f"{family} verified {len(rebuilt['models'])} candidates, selected {rebuilt['selected']}, SHA-256 {rebuilt['sha256']}",
        flush=True,
    )


def main():
    with (
        TemporaryDirectory(prefix="finsight-verify-") as tmp,
        threadpool_limits(limits=1),
    ):
        credit = Path(tmp) / "credit"
        bank = Path(tmp) / "bank"
        previous = train_models.OUT
        try:
            train_models.OUT = credit
            train_models.run()
        finally:
            train_models.OUT = previous
        verify(
            credit,
            "credit",
            "weights.json.gz",
            ["source_sha256", "splits", "bounds", "levels", "auc_interval"],
        )
        bank.mkdir()
        train_bank.train(bank)
        verify(
            bank,
            "bank",
            "model.json.gz",
            ["table_sha256", "split", "excluded", "average_precision_ci"],
        )


if __name__ == "__main__":
    main()
