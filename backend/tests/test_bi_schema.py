"""Keep Power Query columns and the backend export contract aligned."""

import re
from pathlib import Path
from scripts.bi_contract import SCHEMA


def test_power_query_mapping():
    script = (Path(__file__).resolve().parents[2] / "powerbi/FinSight.pq").read_text()
    definitions = re.findall(
        r'^(\w+) = Load\("(\w+)", (.+)\)', script.replace("        ", ""), re.M
    )
    assert len(definitions) == len(SCHEMA) == 14
    assert {key for key, _, _ in definitions} == set(SCHEMA)
    for key, name, columns in definitions:
        assert key == name
        assert re.findall(r'\{"(\w+)", ', columns) == SCHEMA[name]
    assert "Folder.Contents(ExportFolder)" in script
