#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dominik Hagmann
# SPDX-License-Identifier: MIT
"""Reproduce the supplied MaxEnt matrices, frozen model and projections.

Requires Python 3.9+, Java, and the separately obtained MaxEnt 3.4.4 JAR.
No original burial data or actual point coordinates are read by this runner.
SWD longitude/latitude are synthetic unique row identifiers (1..136, 0).
The output directory must not exist. The supplied package is never modified.
"""
import argparse
import csv
import gzip
import hashlib
import io
import itertools
import json
import math
import shutil
import statistics
import subprocess
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

SPECIES = "late_subadult"
CANDIDATES = [(fc, rm) for fc in ("L", "LQ") for rm in (1, 2, 3, 5)]
FINAL_FLAGS = ("responsecurves", "jackknife", "pictures", "writeplotdata",
               "writebackgroundpredictions", "outputgrids", "plots",
               "writeclampgrid", "writemess")


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_csv(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def write_csv(path, fields, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


def prediction_values_sha256(path):
    """Hash native prediction strings after removing coordinate columns."""
    fields, rows = read_csv(path)
    values = fields[2:]
    if len(fields) < 3 or [field.casefold() for field in fields[:2]] != ["x", "y"]:
        raise ValueError("Unexpected point-prediction coordinate fields")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=values, lineterminator="\n")
    writer.writeheader()
    writer.writerows({key: row[key] for key in values} for row in rows)
    return hashlib.sha256(buffer.getvalue().encode("utf-8")).hexdigest()


def cid(candidate):
    return "%s_rm%d" % candidate


def equivalent(a, b):
    if str(a) == str(b):
        return True
    try:
        aa, bb = Decimal(str(a)), Decimal(str(b))
        return aa.is_finite() and bb.is_finite() and aa == bb
    except InvalidOperation:
        return False


def compare_rows(actual, reference, key_fields, label):
    def indexed(rows):
        result = {tuple(str(row[k]) for k in key_fields): row for row in rows}
        if len(result) != len(rows):
            raise ValueError("Duplicate comparison key in " + label)
        return result
    aa, rr = indexed(actual), indexed(reference)
    if aa.keys() != rr.keys():
        raise ValueError("Row keys differ from reference: " + label)
    differences = []
    for key, reference_row in rr.items():
        for field, value in reference_row.items():
            if field not in aa[key] or not equivalent(aa[key][field], value):
                differences.append({"key": key, "field": field,
                                    "expected": value, "actual": aa[key].get(field)})
    if differences:
        raise ValueError("Reference mismatch in %s: %s" % (label, differences[:5]))
    return {"rows": len(rr), "fields": len(reference[0]) if reference else 0,
            "exact_numeric_or_string_match": True}


def metrics(predictions):
    """Original tie-aware ROC-AUC and grouped average-precision definitions."""
    labels = [int(row["label"]) for row in predictions]
    scores = [float(row["raw_prediction"]) for row in predictions]
    positives, negatives = sum(labels), len(labels) - sum(labels)
    if not positives or not negatives or not all(map(math.isfinite, scores)):
        raise ValueError("Evaluation requires both classes and finite predictions")
    ordered = sorted(zip(scores, labels), key=lambda item: item[0])
    rank, positive_rank_sum, index = 1, 0.0, 0
    while index < len(ordered):
        end = index + 1
        while end < len(ordered) and ordered[end][0] == ordered[index][0]:
            end += 1
        average_rank = (rank + (rank + end - index - 1)) / 2.0
        positive_rank_sum += average_rank * sum(label for _, label in ordered[index:end])
        rank += end - index
        index = end
    auc = (positive_rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives)
    ordered = sorted(zip(scores, labels), key=lambda item: item[0], reverse=True)
    true_positive, seen, ap, index = 0, 0, 0.0, 0
    while index < len(ordered):
        end = index + 1
        while end < len(ordered) and ordered[end][0] == ordered[index][0]:
            end += 1
        group_positive = sum(label for _, label in ordered[index:end])
        true_positive += group_positive
        seen += end - index
        ap += (group_positive / positives) * (true_positive / seen)
        index = end
    return {"n": len(labels), "n_target": positives, "n_background": negatives,
            "roc_auc": auc, "average_precision": ap}


def select_candidate(scores):
    best = max(scores.values())
    eligible = [candidate for candidate in CANDIDATES
                if scores[candidate] >= best - 0.01]
    return sorted(eligible, key=lambda c: (0 if c[0] == "L" else 1, -c[1], cid(c)))[0]


class Reproduction:
    def __init__(self, args):
        self.root = Path(__file__).resolve().parent.parent
        self.output = Path(args.output).expanduser().resolve()
        self.jar = Path(args.jar).expanduser().resolve()
        self.java = args.java
        self.config = json.loads((self.root / "08_scripts/config.json").read_text(encoding="utf-8"))
        self.expected = json.loads((self.root / "06_reference/expected.json").read_text(encoding="utf-8"))
        self.report = {"status": "RUNNING", "checks": {}, "validation_requested": args.validation,
                       "coordinate_policy": "Synthetic row identifiers only; children.csv is not read"}
        if self.output.exists():
            raise ValueError("Output already exists; choose a new directory: " + str(self.output))
        if not self.jar.is_file() or sha256(self.jar) != self.config["maxent_jar_sha256"]:
            raise ValueError("MaxEnt JAR is absent or SHA-256 does not match the specified 3.4.4 binary")
        self.names = self.config["predictor_names"]
        fields, self.units = read_csv(self.root / "02_data/units.csv")
        if fields != ["unit_id", "target", "fold"] or len(self.units) != 136:
            raise ValueError("Invalid units table schema or row count")
        self.by_id = {}
        for index, unit in enumerate(self.units, 1):
            if unit["unit_id"] != "U%04d" % index:
                raise ValueError("Unit IDs must preserve original row order: U0001..U0136")
            unit["target"], unit["fold"] = int(unit["target"]), int(unit["fold"])
            if unit["target"] not in (0, 1) or unit["fold"] not in range(5):
                raise ValueError("Invalid target/fold metadata")
            self.by_id[unit["unit_id"]] = unit
        if sum(u["target"] for u in self.units) != 56:
            raise ValueError("Expected 56 target units")
        fields, rows = read_csv(self.root / "02_data/predictors.csv.gz")
        if fields != ["context", "unit_id", *self.names] or len(self.names) != 9:
            raise ValueError("Invalid predictor table schema")
        self.matrices = {}
        for row in rows:
            matrix = self.matrices.setdefault(row["context"], {})
            if row["unit_id"] in matrix or row["unit_id"] not in self.by_id:
                raise ValueError("Duplicate or unknown matrix unit")
            if not all(math.isfinite(float(row[name])) for name in self.names):
                raise ValueError("Non-finite predictor")
            matrix[row["unit_id"]] = [row[name] for name in self.names]
        contexts = {"full", *("exclude_%d" % i for i in range(5)),
                    *("exclude_%d_%d" % pair for pair in itertools.combinations(range(5), 2))}
        if set(self.matrices) != contexts or any(set(m) != set(self.by_id) for m in self.matrices.values()):
            raise ValueError("Expected 16 complete matrices, each with 136 unique units")
        self.output.mkdir(parents=True)

    def run_command(self, argv, directory, stem, timeout=600):
        dump(directory / (stem + "_command.json"), argv)
        process = subprocess.run(argv, cwd=self.output, capture_output=True, text=True, timeout=timeout)
        (directory / (stem + ".log")).write_text(process.stdout + process.stderr, encoding="utf-8")
        if process.returncode:
            raise RuntimeError("Command failed (%d); inspect %s" %
                               (process.returncode, directory / (stem + ".log")))

    def stage_grids(self):
        self.grids = self.output / "inputs/projection_layers_025"
        self.grids.mkdir(parents=True)
        hashes = {}
        for name in self.names:
            source_path = self.root / "03_grids" / (name + ".asc")
            if source_path.is_file():
                shutil.copyfile(source_path, self.grids / (name + ".asc"))
            else:
                with gzip.open(source_path.with_suffix(".asc.gz"), "rb") as source:
                    with (self.grids / (name + ".asc")).open("wb") as destination:
                        shutil.copyfileobj(source, destination)
            shutil.copyfile(self.root / "03_grids/crs.prj", self.grids / (name + ".prj"))
            actual_hash = sha256(self.grids / (name + ".asc"))
            if actual_hash != self.config["decompressed_predictor_grid_sha256"][name]:
                raise ValueError("Decompressed predictor-grid SHA-256 mismatch: " + name)
            hashes[name] = actual_hash
        self.report["checks"]["decompressed_predictor_grid_sha256"] = hashes

    def write_swd(self, path, context, units, species):
        rows = []
        for unit in units:
            rows.append(dict(zip(["species", "longitude", "latitude", *self.names],
                                 [species, int(unit["unit_id"][1:]), 0,
                                  *self.matrices[context][unit["unit_id"]]])))
        write_csv(path, ["species", "longitude", "latitude", *self.names], rows)

    def fit(self, context, excluded, candidate, directory, final=False):
        directory.mkdir(parents=True)
        train = [u for u in self.units if u["fold"] not in excluded]
        background, samples = directory / "background.csv", directory / "samples.csv"
        self.write_swd(background, context, train, "background")
        self.write_swd(samples, context, [u for u in train if u["target"]], SPECIES)
        model = directory / "model"
        model.mkdir()
        options = dict(option.split("=", 1) for option in self.config["fit_options"])
        options.update(betamultiplier=str(candidate[1]), quadratic=str(candidate[0] == "LQ").lower())
        if not final:
            options.update({name: "false" for name in FINAL_FLAGS})
        options.update(environmentallayers=str(background), samplesfile=str(samples), outputdirectory=str(model))
        if final:
            options["projectionlayers"] = str(self.grids)
        command = [self.java, "-Xmx2g", "-Djava.awt.headless=true", "-jar", str(self.jar)]
        self.run_command(command + [key + "=" + value for key, value in options.items()], model, "fit")
        log = (model / "maxent.log").read_text(encoding="utf-8", errors="replace")
        if "Ending" not in log or not (model / (SPECIES + ".lambdas")).exists():
            raise RuntimeError("MaxEnt did not finish normally: " + str(model))
        _, result = read_csv(model / "maxentResults.csv")
        if len(result) != 1 or int(result[0]["#Training samples"]) != sum(u["target"] for u in train) or int(result[0]["#Background points"]) != len(train):
            raise RuntimeError("Native sample/background counts differ from supplied matrices")
        return model

    def evaluate(self, model, context, folds):
        units = [u for u in self.units if u["fold"] in folds]
        swd, prediction = model / "evaluation.csv", model / "evaluation_projection.csv"
        self.write_swd(swd, context, units, SPECIES)
        self.run_command([self.java, "-cp", str(self.jar), "density.Project",
                          str(model / (SPECIES + ".lambdas")), str(swd), str(prediction), "raw"],
                         model, "evaluation", timeout=120)
        fields, rows = read_csv(prediction)
        values = [field for field in fields if field not in {"longitude", "latitude"}]
        if len(values) != 1:
            raise ValueError("Unexpected native projection fields")
        result, seen = [], set()
        for row in rows:
            number = float(row["longitude"])
            if number != int(number) or float(row["latitude"]) != 0:
                raise ValueError("Unexpected synthetic SWD identifier")
            unit_id = "U%04d" % int(number)
            unit = self.by_id[unit_id]
            score = float(row[values[0]])
            if unit_id in seen or unit["fold"] not in folds or not math.isfinite(score):
                raise ValueError("Invalid evaluation output")
            seen.add(unit_id)
            result.append({"unit_id": unit_id, "fold": unit["fold"], "label": unit["target"],
                           "raw_prediction": score})
        if seen != {u["unit_id"] for u in units}:
            raise ValueError("Evaluation output does not match requested units")
        return result

    def full_fit(self):
        print("Fitting final LQ/RM2 model and reproducing both spatial projections.", flush=True)
        self.stage_grids()
        model = self.fit("full", set(), ("LQ", 2), self.output / "final_fit", final=True)
        actual_hash = sha256(model / (SPECIES + ".lambdas"))
        if actual_hash != self.expected["coefficient_sha256"] or actual_hash != sha256(self.root / "06_reference/late_subadult.lambdas"):
            raise ValueError("Fitted coefficients differ from the frozen reference")
        self.report["checks"]["coefficients_sha256"] = actual_hash
        fields, result = read_csv(model / "maxentResults.csv")
        ref_fields, reference = read_csv(self.root / "06_reference/maxentResults.csv")
        if fields != ref_fields:
            raise ValueError("Native results column schema differs from reference")
        self.report["checks"]["maxent_results"] = compare_rows(result, reference, ["Species"], "maxentResults.csv")
        prediction_hashes = {}
        for name, expected_hash in self.expected.get("point_prediction_values_sha256", {}).items():
            actual = prediction_values_sha256(model / name)
            if actual != expected_hash:
                raise ValueError("Point-prediction value SHA-256 mismatch: " + name)
            prediction_hashes[name] = actual
        if prediction_hashes:
            self.report["checks"]["point_prediction_values_sha256"] = prediction_hashes
        response_hashes = {}
        for name, expected_hash in self.expected.get("response_curve_sha256", {}).items():
            actual = sha256(model / "plots" / name)
            if actual != expected_hash:
                raise ValueError("Response-curve SHA-256 mismatch: " + name)
            response_hashes[name] = actual
        if response_hashes:
            self.report["checks"]["response_curve_sha256"] = response_hashes
        map_projection = self.output / "map_projection"
        map_projection.mkdir()
        self.run_command([self.java, "-Xmx2g", "-Djava.awt.headless=true", "-cp", str(self.jar),
                          "density.Project", str(model / (SPECIES + ".lambdas")), str(self.grids),
                          str(map_projection / "subadult_raw.asc"), *self.config["projection_options"]],
                         map_projection, "projection")
        prefix = model / (SPECIES + "_projection_layers_025")
        paths = {"native_raw": Path(str(prefix) + ".asc"),
                 "native_clamping": Path(str(prefix) + "_clamping.asc"),
                 "native_mess": Path(str(prefix) + "_novel.asc"),
                 "native_mess_limiting": Path(str(prefix) + "_novel_limiting.asc"),
                 "map_raw": map_projection / "subadult_raw.asc",
                 "map_clamping": map_projection / "subadult_raw_clamping.asc"}
        for role, name in (("mess", "subadult_mess"), ("mess_limiting", "subadult_mess_limiting")):
            paths["map_" + role] = map_projection / (name + ".asc")
            shutil.copyfile(paths["native_" + role], paths["map_" + role])
        for path in paths.values():
            shutil.copyfile(self.root / "03_grids/crs.prj", path.with_suffix(".prj"))
        for role, expected_hash in self.expected["rasters"].items():
            actual = sha256(paths[role])
            if actual != expected_hash:
                raise ValueError("Raster SHA-256 mismatch: " + role)
            self.report["checks"][role + "_sha256"] = actual

    def validation(self):
        print("Reproducing nested selection and spatial validation (120 unique fits).", flush=True)
        nested, full, full_predictions = [], [], {}
        count = 0
        for a, b in itertools.combinations(range(5), 2):
            context = "exclude_%d_%d" % (a, b)
            for candidate in CANDIDATES:
                model = self.fit(context, {a, b}, candidate, self.output / "validation" / context / cid(candidate))
                predictions = self.evaluate(model, context, {a, b})
                for outer, inner in ((a, b), (b, a)):
                    row = {"outer_fold": outer, "inner_fold": inner, "candidate_id": cid(candidate),
                           "feature_class": candidate[0], "regularization_multiplier": candidate[1],
                           "status": "VALID", "error": ""}
                    row.update(metrics([p for p in predictions if p["fold"] == inner]))
                    nested.append(row)
                count += 1
            print("Nested training sets completed: %d/10." % (count // 8), flush=True)
        outer_choices = {}
        for outer in range(5):
            scores = {candidate: statistics.fmean(row["roc_auc"] for row in nested
                      if row["outer_fold"] == outer and row["candidate_id"] == cid(candidate))
                      for candidate in CANDIDATES}
            outer_choices[outer] = select_candidate(scores)
        for candidate in CANDIDATES:
            for fold in range(5):
                context = "exclude_%d" % fold
                model = self.fit(context, {fold}, candidate, self.output / "validation" / context / cid(candidate))
                predictions = self.evaluate(model, context, {fold})
                full_predictions[(fold, candidate)] = predictions
                row = {"fold": fold, "candidate_id": cid(candidate), "feature_class": candidate[0],
                       "regularization_multiplier": candidate[1], "status": "VALID", "error": ""}
                row.update(metrics(predictions))
                full.append(row)
            print("Full-data candidate completed: %s." % cid(candidate), flush=True)
        full_scores = {candidate: statistics.fmean(row["roc_auc"] for row in full
                       if row["candidate_id"] == cid(candidate)) for candidate in CANDIDATES}
        final_choice = select_candidate(full_scores)
        if final_choice != ("LQ", 2):
            raise ValueError("Final selected candidate differs from LQ/RM2")
        heldout, fold_rows = [], []
        for fold in range(5):
            candidate = outer_choices[fold]
            predictions = full_predictions[(fold, candidate)]
            heldout.extend(predictions)
            row = {"fold": fold, "candidate_id": cid(candidate), "feature_class": candidate[0],
                   "regularization_multiplier": candidate[1]}
            row.update(metrics(predictions))
            fold_rows.append(row)
        for filename, rows, keys in (
            ("inner_metrics.csv", nested, ["outer_fold", "inner_fold", "candidate_id"]),
            ("full_data_selection_metrics.csv", full, ["fold", "candidate_id"]),
            ("fold_metrics.csv", fold_rows, ["fold"]),
            ("heldout_predictions.csv", heldout, ["unit_id"]),
        ):
            _, reference = read_csv(self.root / "06_reference" / filename)
            write_csv(self.output / "validation" / filename, list(rows[0]), rows)
            self.report["checks"][filename] = compare_rows(rows, reference, keys, filename)
        self.report["validation"] = {
            "unique_model_fits": 120, "nested_directional_evaluations": 160,
            "full_data_selection_evaluations": 40, "outer_folds": 5,
            "outer_candidates": {str(fold): cid(candidate) for fold, candidate in outer_choices.items()},
            "selected_final_candidate": cid(final_choice),
            "mean_outer_roc_auc": statistics.fmean(row["roc_auc"] for row in fold_rows),
            "sd_outer_roc_auc": statistics.stdev(row["roc_auc"] for row in fold_rows),
            "mean_outer_average_precision": statistics.fmean(row["average_precision"] for row in fold_rows),
            "sd_outer_average_precision": statistics.stdev(row["average_precision"] for row in fold_rows),
            "reuse": "Identical unordered-pair fits serve both inner directions; selected outer fits reuse full-selection fits"
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jar", required=True, help="Path to the separately obtained MaxEnt 3.4.4 JAR")
    parser.add_argument("--output", required=True, help="New output directory; existing paths are rejected")
    parser.add_argument("--java", default="java", help="Java executable (default: java on PATH)")
    parser.add_argument("--validation", action="store_true", help="Also reproduce all tuning and spatial validation results")
    args = parser.parse_args()
    runner = None
    try:
        runner = Reproduction(args)
        runner.full_fit()
        if args.validation:
            runner.validation()
        runner.report["status"] = "PASS"
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        if runner is not None:
            error = str(exc)
            for path, replacement in ((runner.output, "<output>"), (runner.root, "<package>"),
                                      (runner.jar, "<maxent.jar>")):
                error = error.replace(str(path), replacement)
            runner.report.update(status="FAIL", error=error)
            dump(runner.output / "reproduction_report.json", runner.report)
        print("ERROR: " + str(exc), file=sys.stderr)
        return 1
    dump(runner.output / "reproduction_report.json", runner.report)
    print("PASS: " + str(runner.output / "reproduction_report.json"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
