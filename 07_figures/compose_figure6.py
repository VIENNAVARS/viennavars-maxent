# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Dominik Hagmann
"""Compose native Maxent response-plot crops with Roboto; preserve all plot pixels."""
from pathlib import Path
import argparse
import csv
import os
import hashlib
import json
import math

from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader

FIGURES = Path(__file__).resolve().parent
ROOT = FIGURES.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--sources', type=Path, default=FIGURES/'02_figure6_sources',
                    help='Directory with the three original manual-run PNG and DAT pairs.')
parser.add_argument('--reference-plots', type=Path, default=ROOT/'05_results/01_plots',
                    help='Packaged primary-model DAT files for the within-range comparison.')
parser.add_argument('--lambdas', type=Path, default=ROOT/'06_reference/late_subadult.lambdas',
                    help='Retained-model coefficients and fitted predictor ranges.')
parser.add_argument('--fonts', type=Path, default=FIGURES/'01_fonts',
                    help='Directory containing Roboto-Regular.ttf and Roboto-Bold.ttf.')
parser.add_argument('--output', type=Path, required=True,
                    help='New directory for the figure, original crops, caption and provenance.')
args = parser.parse_args()
SOURCE = args.sources.expanduser().resolve()
PRIMARY = args.reference_plots.expanduser().resolve()
LAMBDAS = args.lambdas.expanduser().resolve()
FONTS = args.fonts.expanduser().resolve()
OUT = args.output.expanduser().resolve()
if OUT.exists():
    parser.error('--output must be a new directory; existing files are never overwritten.')
variables = ('distance_weapons', 'local_depth_idw', 'distance_female')
required = [LAMBDAS, FONTS/'Roboto-Regular.ttf', FONTS/'Roboto-Bold.ttf']
required += [SOURCE/f'late_subadult_{variable}.{extension}'
             for variable in variables for extension in ('png', 'dat')]
required += [PRIMARY/f'late_subadult_{variable}.dat' for variable in variables]
missing = [str(path) for path in required if not path.is_file()]
if missing:
    parser.error('Missing input file(s): ' + ', '.join(missing))

def provenance_path(path):
    return Path(os.path.relpath(path, ROOT)).as_posix()

OUT.mkdir(parents=True, exist_ok=False)
H, S = 530, 4
# Size the spacing from the actual Roboto labels. The middle panel has
# wider y-axis numbers; the native plot crops also differ slightly in width.
tick_font = ImageFont.truetype(str(FONTS/'Roboto-Regular.ttf'), 24*S)
y_font = ImageFont.truetype(str(FONTS/'Roboto-Regular.ttf'), 28*S)
y_box = y_font.getbbox('Raw relative suitability')
y_title_width = math.ceil((y_box[3]-y_box[1]+6*S)/S)
layout = []
left = 12
for native_width, labels in [
    (517, ['0.002','0.004','0.006','0.008','0.010']),
    (531, ['0.0064','0.0068','0.0072','0.0076','0.0080','0.0084','0.0088']),
    (517, ['0.010','0.020','0.030','0.040','0.045']),
]:
    number_width = math.ceil(max(tick_font.getlength(value) for value in labels)/S)
    frame_x = left+y_title_width+22+number_width+12
    layout.append({'frame_x':frame_x, 'y_title_x':left+y_title_width/2,
                   'number_width':number_width, 'plot_width':native_width})
    left = frame_x+native_width+58
W = layout[-1]['frame_x']+layout[-1]['plot_width']+22
PAGE_WIDTH_MM = 200
PDF_SCALE = PAGE_WIDTH_MM / 25.4 * 72 / W
image = Image.new('RGB', (W*S, H*S), 'white')
draw = ImageDraw.Draw(image)
for face, filename in [('Roboto', 'Roboto-Regular.ttf'), ('RobotoBold', 'Roboto-Bold.ttf')]:
    pdfmetrics.registerFont(TTFont(face, str(FONTS / filename)))
pdf_path = OUT / 'Figure_06_Conditional_predictor_responses.pdf'
pdf = canvas.Canvas(str(pdf_path), pagesize=(W*PDF_SCALE, H*PDF_SCALE), initialFontName='Roboto')
pdf.setTitle('Figure 6. Conditional response curves: original Maxent plots')
pdf.setAuthor('Dominik Hagmann')
pdf.scale(PDF_SCALE, PDF_SCALE)
text_bounds = []

def text(x, y, value, size=24, bold=False, align='left', angle=0):
    face = 'RobotoBold' if bold else 'Roboto'
    font = ImageFont.truetype(str(FONTS / ('Roboto-Bold.ttf' if bold else 'Roboto-Regular.ttf')), size*S)
    baseline_box = font.getbbox(value, anchor='ls')
    ink_mid_y = (baseline_box[1]+baseline_box[3])/2
    if angle:
        box = font.getbbox(value)
        layer = Image.new('RGBA', (box[2]-box[0]+8*S, box[3]-box[1]+6*S))
        ImageDraw.Draw(layer).text((4*S-box[0], 3*S-box[1]), value, font=font, fill='black')
        layer = layer.rotate(angle, expand=True)
        position = (round(x*S-layer.width/2), round(y*S-layer.height/2))
        image.paste(layer, position, layer)
        bounds = (*position, position[0]+layer.width, position[1]+layer.height)
    else:
        ink_x = {'left':baseline_box[0], 'right':baseline_box[2], 'center':(baseline_box[0]+baseline_box[2])/2}[align]
        position = (x*S-ink_x, y*S-ink_mid_y)
        bounds = draw.textbbox(position, value, font=font, anchor='ls')
        draw.text(position, value, font=font, fill='black', anchor='ls')
    assert 0 <= bounds[0] < bounds[2] <= W*S and 0 <= bounds[1] < bounds[3] <= H*S, (value, bounds)
    text_bounds.append({'text':value, 'bounds':list(bounds)})
    pdf.saveState()
    pdf.setFont(face, size)
    # Actual glyph ink, rather than font ascender/descender metrics, centers
    # each tick label on its original Maxent tick/gridline in both exports.
    baseline_shift = ink_mid_y/S
    if angle:
        pdf.translate(x, H-y)
        pdf.rotate(angle)
        pdf.drawCentredString(0, baseline_shift, value)
    else:
        method = {'left':pdf.drawString, 'right':pdf.drawRightString, 'center':pdf.drawCentredString}[align]
        method(x, H-y+baseline_shift, value)
    pdf.restoreState()

specs = [
    {'panel':'A', 'variable':'distance_weapons', 'bbox':(52,30,569,367),
     'xlabel':['Distance to weapon-associated', 'graves (m)'],
     'xticks':[(98,'0'), (216,'10'), (334,'20'), (453,'30')],
     'yticks':[(349,'0.002'), (272,'0.004'), (195,'0.006'), (118,'0.008'), (41,'0.010')]},
    {'panel':'B', 'variable':'local_depth_idw', 'bbox':(38,30,569,367),
     'xlabel':['Local IDW depth (m)'],
     'xticks':[(84,'0.2'), (165,'0.4'), (246,'0.6'), (327,'0.8'), (409,'1.0'), (490,'1.2')],
     'yticks':[(345,'0.0064'), (294,'0.0068'), (242,'0.0072'), (191,'0.0076'), (140,'0.0080'), (88,'0.0084'), (37,'0.0088')]},
    {'panel':'C', 'variable':'distance_female', 'bbox':(52,30,569,367),
     'xlabel':['Distance to graves containing', 'biologically female individuals (m)'],
     'xticks':[(98,'0'), (213,'10'), (328,'20'), (444,'30'), (559,'40')],
     'yticks':[(329,'0.010'), (246,'0.020'), (162,'0.030'), (78,'0.040'), (37,'0.045')]},
]
manifest = {
    'method':'Unmodified crops from the original Maxent report PNGs; external labels in Roboto, following the existing Figure 5 composition.',
    'model':'Final LQ/RM2 model; displayed native PNGs from the matching manual Maxent GUI report',
    'curve_redrawing':False, 'model_execution':False,
    'font':'Roboto Regular/Bold', 'base_canvas':[W,H], 'png_integer_scale':S,
    'pdf_dimensions_mm':[PAGE_WIDTH_MM, PAGE_WIDTH_MM*H/W],
    'note':'Panel axis scales differ. Native grids, borders, response traces and clamped tails are preserved. Manual-run and primary-reference curves are compared only within fitted predictor ranges; outside these ranges, the manual curves have clamped tails whereas the packaged primary curves contain zero values.',
    'path_base':'Package root (parent of the directory containing this script)',
    'inputs':{'sources':provenance_path(SOURCE), 'reference_plots':provenance_path(PRIMARY),
              'lambdas':provenance_path(LAMBDAS), 'fonts':provenance_path(FONTS)},
    'lambdas_sha256':hashlib.sha256(LAMBDAS.read_bytes()).hexdigest(),
    'panels':[],
}
features = {}
for row in csv.reader(LAMBDAS.open()):
    if len(row)==4:
        features[row[0].strip()] = tuple(map(float,row[1:]))

for i, spec in enumerate(specs):
    variable, bbox = spec['variable'], spec['bbox']
    path = SOURCE/f'late_subadult_{variable}.png'
    original = Image.open(path).convert('RGB')
    assert original.size == (600,400)
    crop = original.crop(bbox)
    crop.save(OUT/f'original_plot_area_{spec["panel"].lower()}.png')
    x, y = layout[i]['frame_x'], 72
    scaled_crop = crop.resize((crop.width*S, crop.height*S), Image.Resampling.NEAREST)
    image.paste(scaled_crop, (x*S,y*S))
    pdf.drawImage(ImageReader(crop), x, H-y-crop.height, width=crop.width, height=crop.height)
    text(x, 29, spec['panel'], size=34, bold=True)
    for tick, label in spec['xticks']:
        text(x+tick-bbox[0], y+crop.height+24, label, align='center')
    for tick, label in spec['yticks']:
        text(x-12, y+tick-bbox[1], label, align='right')
    text(layout[i]['y_title_x'], y+crop.height/2, 'Raw relative suitability', size=28, angle=90)
    for line_no, line in enumerate(spec['xlabel']):
        text(x+crop.width/2, 472+31*line_no, line, size=28, align='center')
    # Confirm exact source pixels survive after all external labels are drawn.
    placed = image.crop((x*S,y*S,(x+crop.width)*S,(y+crop.height)*S))
    assert placed.tobytes() == scaled_crop.tobytes()
    lo, hi = features[variable][1:]
    curves = []
    for model in [SOURCE, PRIMARY]:
        with (model/f'late_subadult_{variable}.dat').open() as f:
            curves.append([(r['x'],r['y']) for r in csv.DictReader(f) if lo<=float(r['x'])<=hi])
    assert curves[0] == curves[1]
    manifest['panels'].append({
        'panel':spec['panel'], 'variable':variable, 'source':provenance_path(path),
        'source_curve_dat':provenance_path(SOURCE/f'late_subadult_{variable}.dat'),
        'source_curve_dat_sha256':hashlib.sha256((SOURCE/f'late_subadult_{variable}.dat').read_bytes()).hexdigest(),
        'reference_curve_dat':provenance_path(PRIMARY/f'late_subadult_{variable}.dat'),
        'reference_curve_dat_sha256':hashlib.sha256((PRIMARY/f'late_subadult_{variable}.dat').read_bytes()).hexdigest(),
        'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'crop_bbox_exclusive':list(bbox), 'crop_size':list(crop.size),
        'crop_rgb_sha256':hashlib.sha256(crop.tobytes()).hexdigest(),
        'all_plot_pixels_preserved':True, 'base_placement':[x,y],
        'fitted_range': [lo,hi], 'within_range_curve_values_match_primary':True,
        'verified_curve_points':len(curves[0]),
        'labelled_native_xticks':spec['xticks'], 'labelled_native_yticks':spec['yticks'],
    })

pdf.showPage()
pdf.save()
# Check the completed composition, including labels from adjacent panels.
for panel in manifest['panels']:
    x,y = panel['base_placement']
    w,h = panel['crop_size']
    native = Image.open(ROOT/panel['source']).convert('RGB').crop(panel['crop_bbox_exclusive'])
    actual = image.crop((x*S,y*S,(x+w)*S,(y+h)*S))
    assert actual.tobytes() == native.resize(actual.size,Image.Resampling.NEAREST).tobytes()
for i,a in enumerate(text_bounds):
    ax0,ay0,ax1,ay1=a['bounds']
    for b in text_bounds[i+1:]:
        bx0,by0,bx1,by1=b['bounds']
        assert not (ax0<bx1 and ax1>bx0 and ay0<by1 and ay1>by0), (a['text'],b['text'])
png_path = OUT/'Figure_06_Conditional_predictor_responses.png'
image.save(png_path, dpi=(W*S/(PAGE_WIDTH_MM/25.4),)*2)
reader = PdfReader(str(pdf_path))
assert len(reader.pages)==1
pdf_text = reader.pages[0].extract_text()
assert 'biologically female individuals (m)' in pdf_text
assert len(reader.pages[0].images)==3
embedded_hashes = sorted(hashlib.sha256(item.image.convert('RGB').tobytes()).hexdigest() for item in reader.pages[0].images)
source_hashes = sorted(panel['crop_rgb_sha256'] for panel in manifest['panels'])
assert embedded_hashes == source_hashes
manifest['pdf_embedded_crops_pixel_identical']=True
manifest['all_text_within_canvas']=True
manifest['all_text_boxes_nonoverlapping']=True
manifest['layout']=layout
manifest['spacing_base_pixels']={'between_plot_and_next_y_title':58,'y_title_to_numbers':22,'numbers_to_frame':12,'frame_to_x_tick_center':24}
manifest['output_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [pdf_path,png_path]}
(OUT/'provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
caption = 'Figure 6. Conditional response curves of the retained Maxent model: (A) distance to weapon-associated graves, (B) local IDW depth and (C) distance to graves containing biologically female individuals.'
(OUT/'Figure_06_Conditional_predictor_responses_caption.txt').write_text(caption+'\n')
print(json.dumps({'pdf':str(pdf_path), 'png':str(png_path), 'source_pixels_preserved':True, 'pdf_crop_pixels_verified':True, 'within_range_comparison_points':[p['verified_curve_points'] for p in manifest['panels']]}))
