Supplemental Materials

Supplemental materials for “AI = Archaeological Intelligence? Evaluating
Machine Learning-Based Post-Diction at the Avar-Period Csokorgasse Cemetery
in Vienna, Austria”. It covers 136 Late Avar grave-pit-phase units:
56 subadult-containing targets and 80 other units. All 136 form the
availability background.

EDITORIAL REVISION 1.0.1 (2026-11-23)
Version DOI: https://doi.org/10.25365/phaidra.628
Citation metadata: CITATION.cff
This editorial revision accompanies the manuscript. It is derived
from the published version 1.0.0 archived at
https://doi.org/10.25365/phaidra.1099
and https://github.com/VIENNAVARS/viennavars-maxent/releases/tag/v1.0.0.
The source DOI and GitHub tag identify version 1.0.0. The prepared data,
model inputs, analytical outputs, reference results and reproduction scripts are
identical to those in that version. The figure
manifest identifies editorially revised map graphics. The version in the analytical
configuration identifies the frozen public model package. The dates on native model
outputs, GUI comparison records and licence declarations refer to the original
analyses, comparisons and decisions. Verification of this revision is recorded in
01_documentation/verification.json.

CONTENTS
01_documentation/   Data dictionary, script guide, metadata and rights.
02_data/            Prepared predictor matrices, fixed folds and target coordinates.
03_grids/           Nine directly usable environmental/predictor layers (.asc/.prj).
04_maps/            Four GeoTIFF outputs and the MESS limiting-variable legend.
05_results/         Native Maxent report, plots, response curves and predictions.
06_reference/       Model coefficients, selection and validation reference results.
07_figures/         Figures 1–6 as PNG and PDF, with captions and plot sources.
08_scripts/         Reproduction, verification, configuration and requirements.
08_scripts/config.json Settings; 01_documentation/DATA_DICTIONARY.txt explains variables and units.

REPRODUCE
Check package integrity with: python3 08_scripts/verify_package.py

Requires Python 3.9+, Java and the separately obtained Maxent 3.4.4 JAR.
General information and releases of Maxent are available at
https://biodiversityinformatics.amnh.org/open_source/maxent/ and
https://github.com/mrmaxent/Maxent. The specific binary tested for this
replication package is the official v3.4.4 release JAR:
https://raw.githubusercontent.com/mrmaxent/Maxent/v3.4.4/ArchivedReleases/3.4.4/maxent.jar
(SHA-256: 4c856e55412f70c5597b03cf9aaaf27e0782e0921f937262273b68bdcb8fee5e).
The runner verifies this checksum before execution. The runner uses only
the Python standard library. Choose a new output folder:

  python3 08_scripts/reproduce.py --jar /path/to/maxent.jar --output /path/to/new_results --validation

This checks the final LQ/RM2 fit, both projections, parameter selection and
nested spatial validation against the supplied references. Omit --validation
for the final fit and projections only. Results include reproduction_report.json.

MANUAL USE IN THE MAXENT 3.4.4 GUI
All paths below are relative to this unpacked package.
- Samples: 02_data/01_gui/samples.csv (56 targets, SWD format).
- Environmental layers: 02_data/01_gui/background.csv (136 background units,
  SWD format). Select this CSV, not the raster folder, for the fitted model.
- Projection layers directory: 03_grids/ (all nine .asc predictor layers).
- Output directory: choose a new, empty folder outside this package.

The two GUI CSVs contain the full-context, self-excluded predictor values
from 02_data/predictors.csv.gz. Their longitude/latitude columns are synthetic
row identifiers, not map coordinates. Do not use 02_data/children.csv as the
Samples file: it contains true coordinates but no SWD predictors. Fitting by
sampling 03_grids/ at those coordinates would change the model inputs.

Use only Linear and Quadratic features; turn Auto features off. Set the
regularization multiplier to 2, output format Raw, output file type ASC,
maximum iterations 5000, convergence threshold 0.00001, random test percentage
0, replicates 1 and threads 1. Turn random seed, duplicate removal, and both
options for adding samples to background off. In Advanced settings, disable
"Cache ascii files" (cache=false) to avoid creating cache files in 03_grids/.
Enable clamping. For the native fit/report projection, disable extrapolation.
Enable response curves, jackknife, pictures, plot data, background predictions,
clamping grid and MESS. The complete option list is in 08_scripts/config.json
(fit_options).

This GUI setup reproduces the final fit with the supplied prepared inputs;
it does not perform parameter selection or nested spatial validation.
The manuscript map in 04_maps/subadult_raw.tif uses a separate projection of
the same fitted coefficients with extrapolation and clamping enabled; see
projection_options in 08_scripts/config.json. The reproduction command above
performs and checks both projection settings.

GIS AND FIGURES
Load 03_grids/*.asc or 04_maps/*.tif directly in GIS: EPSG:31256, 0.25 m cells.
The grids are full-data projection layers; fitting and validation use the
self-excluded matrices, not raster values sampled at the target points.
Optional GeoTIFF export and Figure 5/6 composition commands are in 01_documentation/SCRIPTS.txt.

SCOPE AND AI ASSISTANCE
Reproduction starts from prepared inputs. Raw-data preparation, initial fold
construction and GIS composition of Figures 1–4 require excluded source data
and projects. The rendered figures are supplied. Raw scores are relative,
not probabilities; spatial validation did not demonstrate transferability.
Target coordinates, rasters and rendered maps retain spatial information.
Initial development of the version 1.0.0 replication package was conducted with an AI agent
(OpenAI Codex with OpenAI GPT-6 Astra) and subsequently audited and verified
using Google Gemini 4 Argon, Claude Opus 5.5 and Gemini 3.8 Flash via Google
Antigravity. The version 1.0.0 documentation records author verification of those outputs,
commands and documents.

LICENCES
Author-created data, results, figures and documentation: CC BY 4.0.
All five Python scripts: MIT. Roboto fonts: SIL OFL 1.1.
Third-party material retains its existing licences and source credits.
Full licence texts and attribution details are in 01_documentation/.
