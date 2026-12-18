"""Small independent checks for authenticated archives and benchmark accounting."""

from datetime import date, timedelta
from io import BytesIO
import json
from zipfile import ZipFile

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from scripts.recovery import Frames, safe_artifact, key_file
from scripts.load_check import stats
from scripts import local_maintenance as maintenance


def test_recovery_key_and_frame_integrity(tmp_path):
    secret = tmp_path / "test.key"
    key = key_file(secret, True)
    assert key == key_file(secret, True)
    blob = BytesIO()
    with ZipFile(blob, "x") as z:
        f = Frames(z, key)
        f.write(b"sensitive record")
        f.write(b"another record")
        f.write(b"private counts", "manifest")
    assert b"sensitive record" not in blob.getvalue()
    with ZipFile(blob) as z:
        assert Frames(z, key).read() == b"sensitive record"
        with pytest.raises(InvalidTag):
            Frames(z, AESGCM.generate_key(bit_length=256)).read("manifest")
        altered = BytesIO()
        with ZipFile(altered, "x") as changed:
            for name in z.namelist():
                changed.writestr(name, z.read("1" if name == "0" else name))
    with ZipFile(altered) as changed, pytest.raises(InvalidTag):
        Frames(changed, key).read()


@pytest.mark.parametrize(
    "name", ["raw/../private.json", "raw/x.csv", "models/unknown.py", "/tmp/plaintext"]
)
def test_recovery_rejects_unknown_paths(name):
    with pytest.raises(ValueError):
        safe_artifact(name)


def test_benchmark_counts_failed_responses():
    values = stats([(ms, True) for ms in range(1, 21)] + [(1, False)])
    assert values == dict(
        requests=21, errors=1, error_rate=0.04762, median_ms=10.5, p95_ms=19
    )
    assert stats([(1, False)])["p95_ms"] is None


def test_scheduled_backup_retention_limits_managed_files(tmp_path):
    today = date(2026, 12, 18)
    for age in range(60):
        day = today - timedelta(days=age)
        (tmp_path / (day.isoformat() + ".fsb")).touch()
    manual = tmp_path / "manual-backup.fsb"
    manual.touch()
    invalid = tmp_path / "2026-02-31.fsb"
    invalid.touch()
    kept = set(tmp_path.iterdir()) - set(maintenance.expired_archives(tmp_path))
    assert len(kept) == 13
    assert {manual, invalid} <= kept
    assert all(
        tmp_path / ((today - timedelta(days=age)).isoformat() + ".fsb") in kept
        for age in range(7)
    )


def test_scheduled_restore_failure_keeps_previous_backup(tmp_path, monkeypatch):
    previous = tmp_path / "2026-12-17.fsb"
    previous.write_bytes(b"previous backup")
    key_file(tmp_path / "local.key", create=True)
    monkeypatch.setattr(maintenance, "backup", lambda _, __, path, ___: path.touch())

    def fail(*args):
        raise ValueError("Restore failed")

    monkeypatch.setattr(maintenance, "restore", fail)
    day = date(2026, 12, 18)
    with pytest.raises(ValueError, match="Restore failed"):
        maintenance.daily_snapshot(
            None, tmp_path, tmp_path, tmp_path / "local.key", day
        )
    assert not (tmp_path / "2026-12-18.fsb").exists()
    assert previous.read_bytes() == b"previous backup"
    assert not list(tmp_path.glob("pending-*"))


def test_maintenance_records_outage_without_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(maintenance, "probe", lambda: "unreachable")
    ops, archives = tmp_path / "ops", tmp_path / "archives"
    result = maintenance.cycle(ops, archives)
    assert result["health"] == "unreachable" and result["backup"] == "waiting"
    assert json.loads((ops / "latest.json").read_text()) == result
    assert json.loads((ops / "events.jsonl").read_text()) == result
    assert not archives.exists()
