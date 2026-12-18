import gzip
import pytest
from scripts.check_release import inspect_entry


@pytest.mark.parametrize(
    "name",
    [
        "artifacts/local/raw/test.csv",
        "../file",
        "sample.fsb",
        "demo-logins.json",
        "data/raw/study.csv",
        ".env.production",
        "state/recovery.key",
    ],
)
def test_private_path_excluded(name):
    with pytest.raises(ValueError):
        inspect_entry(name, b"", ())


def test_release_inspects_text_and_models():
    sample = b"temporary test string"
    inspect_entry(".env.example", b"KEY=", ())
    with pytest.raises(ValueError):
        inspect_entry("README.md", sample, (sample,))
    with pytest.raises(ValueError):
        inspect_entry("weights.json.gz", gzip.compress(sample), (sample,))
