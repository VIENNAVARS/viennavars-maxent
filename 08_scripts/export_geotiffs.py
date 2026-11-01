#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dominik Hagmann
# SPDX-License-Identifier: MIT
"""Export the study's native ASCII grids to lossless, verified GeoTIFFs.

Requires NumPy and either Rasterio or GDAL's Python bindings. No model is run.
The output directory must not exist. Inputs remain unchanged.
"""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

PREDICTORS = (
    "distance_adult", "distance_female", "distance_male",
    "distance_status_higher", "distance_status_lower", "distance_weapons",
    "distance_sarcophagus", "local_depth_idw", "distance_other_late_grave",
)
MAPS = (
    ("subadult_raw", "float64", "Relative Raw score, not a probability"),
    ("subadult_raw_clamping", "float64", "Absolute clamped/unclamped difference"),
    ("subadult_mess", "float64", "Negative values indicate training-range violations"),
    ("subadult_mess_limiting", "int16", "Predictor codes 0-8; 9 means no range violation"),
)
EXPECTED_HEADER = {
    "ncols": 376.0, "nrows": 518.0, "xllcorner": 10042.6405,
    "yllcorner": 334860.5474, "cellsize": 0.25, "nodata_value": -9999.0,
}
CRS = "EPSG:31256"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def find_ascii(folder, stem):
    for suffix in (".asc", ".asc.gz"):
        source = folder / (stem + suffix)
        if source.is_file():
            return source
    raise ValueError("Missing ASCII grid: " + stem)


def read_ascii(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as stream:
        header = {}
        for _ in range(6):
            key, value = stream.readline().split()
            if key.lower() in header:
                raise ValueError("Duplicate ASCII header key: " + path.name)
            header[key.lower()] = float(value)
        if header != EXPECTED_HEADER:
            raise ValueError("Unexpected study-grid geometry: " + path.name)
        values = np.loadtxt(stream, dtype=np.float64)
    if values.shape != (518, 376) or not np.isfinite(values).all():
        raise ValueError("Invalid dimensions or non-finite values: " + path.name)
    return header, values


class GeoTIFF:
    def __init__(self):
        try:
            import rasterio
            from rasterio.transform import from_origin
            self.rasterio = rasterio
            self.from_origin = from_origin
            self.backend = "rasterio"
        except ImportError:
            try:
                from osgeo import gdal, osr
            except ImportError as error:
                raise RuntimeError("Install rasterio, or use Python with GDAL bindings") from error
            self.gdal, self.osr = gdal, osr
            gdal.UseExceptions()
            gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
            self.backend = "GDAL"

    def write_and_verify(self, path, values, dtype, header):
        nodata = header["nodata_value"]
        transform = (
            header["xllcorner"], header["cellsize"], 0.0,
            header["yllcorner"] + header["nrows"] * header["cellsize"],
            0.0, -header["cellsize"],
        )
        if dtype == "int16":
            if not np.equal(values, np.floor(values)).all():
                raise ValueError("Non-integer limiting-variable code")
            if not np.isin(values, [*range(10), nodata]).all():
                raise ValueError("Unknown limiting-variable code")
        data = values.astype(dtype)
        if not np.array_equal(data.astype(np.float64), values):
            raise ValueError("Data-type conversion would change cell values")
        if self.backend == "rasterio":
            rio = self.rasterio
            affine = self.from_origin(transform[0], transform[3], transform[1], -transform[5])
            with rio.open(path, "w", driver="GTiff", width=376, height=518,
                          count=1, dtype=dtype, crs=CRS, transform=affine,
                          nodata=nodata, compress="deflate",
                          predictor=3 if dtype == "float64" else 2) as target:
                target.write(data, 1)
            with rio.open(path) as target:
                actual = target.read(1)
                geometry_ok = (target.crs == rio.crs.CRS.from_epsg(31256)
                               and target.transform == affine
                               and target.nodata == nodata
                               and target.count == 1
                               and target.dtypes[0] == dtype)
        else:
            gdal, osr = self.gdal, self.osr
            spatial_ref = osr.SpatialReference()
            spatial_ref.ImportFromEPSG(31256)
            target = gdal.GetDriverByName("GTiff").Create(
                str(path), 376, 518, 1,
                gdal.GDT_Float64 if dtype == "float64" else gdal.GDT_Int16,
                options=["COMPRESS=DEFLATE", "PREDICTOR=" + ("3" if dtype == "float64" else "2")],
            )
            target.SetGeoTransform(transform)
            target.SetProjection(spatial_ref.ExportToWkt())
            target.GetRasterBand(1).SetNoDataValue(nodata)
            target.GetRasterBand(1).WriteArray(data)
            target.FlushCache()
            target = None
            target = gdal.Open(str(path))
            actual = target.ReadAsArray()
            actual_crs = osr.SpatialReference(wkt=target.GetProjection())
            geometry_ok = (bool(actual_crs.IsSame(spatial_ref))
                           and target.GetGeoTransform() == transform
                           and target.GetRasterBand(1).GetNoDataValue() == nodata
                           and target.RasterCount == 1
                           and actual.dtype == np.dtype(dtype))
            target = None
        if not geometry_ok or not np.array_equal(actual.astype(np.float64), values):
            raise ValueError("GeoTIFF round-trip verification failed: " + path.name)
        valid = values[values != nodata]
        return {
            "dtype": dtype, "cells": int(values.size),
            "nodata_cells": int(values.size - valid.size),
            "minimum": float(valid.min()) if valid.size else None,
            "maximum": float(valid.max()) if valid.size else None,
            "sha256": sha256(path), "all_cell_values_exact": True,
            "crs_geometry_and_nodata_verified": True,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reproduction", type=Path,
                        help="Reproduction output containing map_projection/")
    parser.add_argument("--predictors", type=Path,
                        help="Optional folder of nine predictor .asc or .asc.gz grids")
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    if not args.reproduction and not args.predictors:
        parser.error("Supply --reproduction, --predictors, or both")
    if args.output.exists():
        parser.error("Output directory already exists")
    pending = []
    if args.reproduction:
        for stem, dtype, meaning in MAPS:
            source = find_ascii(args.reproduction / "map_projection", stem)
            pending.append((source, Path(stem + ".tif"), dtype, meaning,
                            "map_projection/" + source.name))
    if args.predictors:
        for stem in PREDICTORS:
            source = find_ascii(args.predictors, stem)
            pending.append((source, Path("predictors") / (stem + ".tif"), "float64",
                            "Full-data projection predictor; not self-excluded fitting input",
                            "03_grids/" + source.name))
    backend = GeoTIFF()
    args.output.mkdir(parents=True)
    files = []
    for source, relative, dtype, meaning, source_label in pending:
        header, values = read_ascii(source)
        target = args.output / relative
        target.parent.mkdir(exist_ok=True)
        row = backend.write_and_verify(target, values, dtype, header)
        row.update(file=relative.as_posix(), meaning=meaning,
                   source=source_label, source_sha256=sha256(source))
        files.append(row)
    manifest = {
        "status": "PASS", "backend": backend.backend,
        "crs": CRS, "width": 376, "height": 518, "cell_size_metres": 0.25,
        "nodata": -9999, "compression": "DEFLATE, lossless",
        "conversion": "Native decimal ASCII parsed directly to Float64; no resampling, clipping, or reprojection",
        "files": files,
    }
    (args.output / "geotiff_export_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("PASS: exported and verified %d GeoTIFFs" % len(files))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        sys.exit(1)
