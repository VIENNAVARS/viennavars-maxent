#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dominik Hagmann
# SPDX-License-Identifier: MIT
"""Verify the package checksums, schemas and figure links without running models."""
import ast
import csv
import gzip
import hashlib
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def table(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("href", "src") and value:
                self.references.append(value)


def main():
    checks = {}
    expected = {}
    for line in (ROOT / "SHA256SUMS.txt").read_text().splitlines():
        sha, name = line.split("  ", 1)
        path = (ROOT / name).resolve()
        if ROOT not in path.parents or path in expected:
            raise ValueError("Unsafe or duplicate checksum path")
        if not path.is_file() or digest(path) != sha:
            raise ValueError("Checksum failure: " + name)
        expected[path] = sha
    actual = {p.resolve() for p in ROOT.rglob("*") if p.is_file()
              and p.name != "SHA256SUMS.txt"
              and p.name != ".DS_Store" and "__pycache__" not in p.parts
              and ".git" not in p.parts and ".venv" not in p.parts}
    if set(expected) != actual:
        raise ValueError("File list differs from SHA256SUMS.txt")
    checks["sha256_files"] = len(expected)

    config = json.loads((ROOT / "08_scripts/config.json").read_text())
    fields, units = table(ROOT / "02_data/units.csv")
    assert fields == ["unit_id", "target", "fold"]
    assert len(units) == 136 and len({u["unit_id"] for u in units}) == 136
    assert sum(int(u["target"]) for u in units) == 56
    assert all(u["target"] in ("0", "1") and int(u["fold"]) in range(5) for u in units)
    ids = {u["unit_id"] for u in units}
    names = config["predictor_names"]
    fields, rows = table(ROOT / "02_data/predictors.csv.gz")
    assert fields == ["context", "unit_id", *names]
    assert len(rows) == 2176
    assert len({(r["context"], r["unit_id"]) for r in rows}) == len(rows)
    for context in config["predictor_contexts"]:
        subset = [r for r in rows if r["context"] == context]
        assert {r["unit_id"] for r in subset} == ids
        assert all(math.isfinite(float(r[n])) for r in subset for n in names)
    full = {r["unit_id"]: r for r in rows if r["context"] == "full"}
    gui_fields = ["species", "longitude", "latitude", *names]
    for filename, selected, species in (
        ("samples.csv", [u for u in units if u["target"] == "1"], "late_subadult"),
        ("background.csv", units, "background"),
    ):
        fields, gui_rows = table(ROOT / "02_data/01_gui" / filename)
        assert fields == gui_fields and len(gui_rows) == len(selected)
        for row, unit in zip(gui_rows, selected):
            assert row["species"] == species
            assert int(row["longitude"]) == int(unit["unit_id"][1:])
            assert float(row["latitude"]) == 0
            assert all(float(row[n]) == float(full[unit["unit_id"]][n]) for n in names)
    checks["gui_swd_rows"] = {"samples": 56, "background": 136}

    fields, children = table(ROOT / "02_data/children.csv")
    assert fields == ["unit_id", "x", "y"] and len(children) == 56
    assert {r["unit_id"] for r in children} == {u["unit_id"] for u in units if u["target"] == "1"}
    checks.update(units=136, targets=56, predictor_contexts=16, predictor_rows=2176)

    for name in names:
        assert digest(ROOT / "03_grids" / (name + ".asc")) == config["decompressed_predictor_grid_sha256"][name]
        assert (ROOT / "03_grids" / (name + ".prj")).read_bytes() == (ROOT / "03_grids/crs.prj").read_bytes()
    checks["predictor_grids"] = len(names)

    manifest = json.loads((ROOT / "07_figures/manifest.json").read_text())
    assert manifest["figure_count"] == 6 and len(manifest["figures"]) == 6
    assert [f["number"] for f in manifest["figures"]] == list(range(1, 7))
    for figure in manifest["figures"]:
        for extension in ("png", "pdf"):
            assert digest(ROOT / "07_figures" / figure[extension]) == figure[extension + "_sha256"]
    checks["manuscript_figures"] = 6

    link_count = 0
    for html in ROOT.rglob("*.html"):
        parser = Links()
        parser.feed(html.read_text(encoding="utf-8"))
        for reference in parser.references:
            parts = urlsplit(reference)
            if not parts.scheme and not parts.netloc and parts.path:
                path = (html.parent / unquote(parts.path)).resolve()
                assert ROOT in path.parents and path.is_file(), reference
                link_count += 1
    checks["local_html_links"] = link_count
    scripts = list(ROOT.rglob("*.py"))
    for script in scripts:
        ast.parse(script.read_text(encoding="utf-8"), filename=script.name)
    checks["python_scripts"] = len(scripts)
    print(json.dumps({"status": "PASS", "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, AssertionError, SyntaxError, KeyError) as error:
        print("FAIL: " + str(error), file=sys.stderr)
        sys.exit(1)
