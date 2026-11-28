# Supplemental Materials

Supplemental materials accompanying *AI = Archaeological Intelligence? Evaluating Machine Learning-Based Post-Diction at the Avar-Period Csokorgasse Cemetery in Vienna, Austria*.

This repository brings together analytical data, spatial predictor layers, model outputs, maps, figures, Python scripts, and documentation for the Maxent analysis of Late Avar burial patterns at Vienna-Csokorgasse. The analytical sample comprises 136 grave-pit-phase units, including 56 units containing subadult individuals.

## Contents

```text
viennavars-maxent/
├── README.txt             Detailed instructions and model settings
├── SHA256SUMS.txt         File integrity checksums
├── 01_documentation/      Metadata, data dictionary, guides, and licenses
├── 02_data/               Analytical tables, coordinates, and spatial folds
├── 03_grids/              Nine spatial predictor grids and CRS information
├── 04_maps/               GeoTIFF model outputs
├── 05_results/            Maxent reports, plots, and predictions
├── 06_reference/          Model coefficients and validation reference results
├── 07_figures/            Figures 1–6, captions, sources, and composition scripts
└── 08_scripts/            Reproduction scripts, configuration, and dependencies
```

Spatial layers use EPSG:31256 (MGI / Austria GK East), with raster cells of 0.25 m.

## Reproduce the analysis

The main runner requires Python 3.9+, Java, and Maxent 3.4.4. It uses the Python standard library. Obtain the tested Maxent JAR from the [official v3.4.4 release](https://raw.githubusercontent.com/mrmaxent/Maxent/v3.4.4/ArchivedReleases/3.4.4/maxent.jar).

```bash
python3 08_scripts/verify_package.py
python3 08_scripts/reproduce.py --jar /path/to/maxent.jar --output /path/to/new_results --validation
```

The runner checks the Maxent binary checksum, fits the final linear–quadratic model with regularization multiplier 2, reproduces the raster projections, and checks model selection and nested spatial validation against reference results. See [README.txt](README.txt) for complete settings and manual GUI instructions, and [SCRIPTS.txt](01_documentation/SCRIPTS.txt) for GeoTIFF export and figure composition commands. Optional dependencies are listed in `08_scripts/requirements-gis.txt` and `08_scripts/requirements-figures.txt`.

## Version and archival package

Version 1.0.1 updates the location map (Figure 1), the Maxent score map (Figure 4), the figure captions, and the documentation accompanying the manuscript. The analytical data, model outputs, and reproduction workflow are identical to those in version 1.0.0.

- Download the complete archival ZIP and its SHA-256 checksum from the [v1.0.1 release](https://github.com/VIENNAVARS/viennavars-maxent/releases/tag/v1.0.1).
- Cite the [PHAIDRA deposit for version 1.0.1](https://doi.org/10.25365/phaidra.628).
- The original version is available in [PHAIDRA](https://doi.org/10.25365/phaidra.1099) and as [GitHub release v1.0.0](https://github.com/VIENNAVARS/viennavars-maxent/releases/tag/v1.0.0).

The repository includes a GitHub README, citation metadata, and a file manifest for the source distribution. The archival ZIP contains its own file manifest. Related collection: [VIENNAVARS in PHAIDRA](https://doi.org/10.25365/phaidra.537).

## Citation

Use the citation metadata in [CITATION.cff](CITATION.cff) to cite this version and identify the related study by its title above.

## Licenses

Author-created data, results, documentation, and figure contributions: **CC BY 4.0**. The five Python scripts: **MIT**. Bundled Roboto fonts: **SIL Open Font License 1.1**. Third-party materials retain their existing rights and attributions. Full terms and source credits are documented in [RIGHTS.txt](01_documentation/RIGHTS.txt) and the figure metadata.

## Project

Prepared by Dominik Hagmann within [VIENNAVARS](https://viennavars.github.io/), funded by the Hochschuljubiläumsfonds der Stadt Wien, project **H-448297/2023**. ORCID: [0000-0002-4481-6234](https://orcid.org/0000-0002-4481-6234).
