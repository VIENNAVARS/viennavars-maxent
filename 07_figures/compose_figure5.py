# SPDX-FileCopyrightText: 2026 Dominik Hagmann
# SPDX-License-Identifier: MIT
"""Compose original Maxent plot-area crops with Roboto labels; no curve redrawing."""
from pathlib import Path
import argparse, hashlib, json
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--sources',type=Path,required=True,help='Folder with late_subadult_omission.png and late_subadult_roc.png')
p.add_argument('--fonts',type=Path,default=Path(__file__).resolve().parent/'01_fonts',help='Folder containing Roboto-Regular.ttf and Roboto-Bold.ttf')
p.add_argument('--output',type=Path,required=True,help='New output folder')
a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
W,H,S=700,925,4
im=Image.new('RGB',(W*S,H*S),'white');draw=ImageDraw.Draw(im)
for n,f in [('Roboto','Roboto-Regular.ttf'),('RobotoBold','Roboto-Bold.ttf')]: pdfmetrics.registerFont(TTFont(n,str(a.fonts/f)))
file=a.output/'Figure_05_Maxent_training_omission_and_ROC.pdf';pdf=canvas.Canvas(str(file),pagesize=(W*.72,H*.72),initialFontName='Roboto',initialFontSize=8)
pdf.setTitle('Figure 5. Maxent omission and ROC diagnostics');pdf.setAuthor('Dominik Hagmann');pdf.scale(.72,.72)

def txt(x,y,text,size=11,bold=False,align='left',angle=0):
 # y is the visual centre, except rotated text for which x/y is the centre.
 face='RobotoBold' if bold else 'Roboto';font=ImageFont.truetype(str(a.fonts/('Roboto-Bold.ttf' if bold else 'Roboto-Regular.ttf')),round(size*S))
 if angle:
  box=font.getbbox(text);layer=Image.new('RGBA',(box[2]-box[0]+8*S,box[3]-box[1]+6*S),(255,255,255,0));ld=ImageDraw.Draw(layer);ld.text((4*S-box[0],3*S-box[1]),text,font=font,fill='black');layer=layer.rotate(angle,expand=True);im.paste(layer,(round(x*S-layer.width/2),round(y*S-layer.height/2)),layer)
 else:draw.text((round(x*S),round(y*S)),text,font=font,fill='black',anchor={'left':'lm','right':'rm','center':'mm'}[align])
 pdf.saveState();pdf.setFont(face,size)
 ascent=pdfmetrics.getAscent(face)*size/1000;descent=pdfmetrics.getDescent(face)*size/1000
 if angle:
  pdf.translate(x,H-y);pdf.rotate(angle);pdf.drawCentredString(0,-(ascent+descent)/2,text)
 else:
  baseline=H-y-(ascent+descent)/2
  {'left':pdf.drawString,'right':pdf.drawRightString,'center':pdf.drawCentredString}[align](x,baseline,text)
 pdf.restoreState()

def square(x,y,color):
 draw.rectangle((x*S,(y-3)*S,(x+6)*S,(y+3)*S),fill=color)
 pdf.setFillColor(color);pdf.rect(x,H-y-3,6,6,fill=1,stroke=0);pdf.setFillColor('black')

specs=[('a','omission',(38,30,490,417),0),('b','roc',(38,30,497,417),475)]
yticks=[399,364,329,294,259,223,188,153,118,83,48]
manifest={'method':'Direct, unmodified original Maxent plot-area crops; only outside typography is composed in Roboto.',
 'font':'Roboto Regular/Bold','canvas_base_pixels':[W,H],'png_scale':S,'plot_redrawing':False,'model_execution':False,'panels':[]}
for panel,name,bbox,off in specs:
 source=a.sources/f'late_subadult_{name}.png';orig=Image.open(source).convert('RGB');assert orig.size==(700,450)
 crop=orig.crop(bbox);crop.save(a.output/f'original_plot_area_{panel}.png')
 x0,y0,x1,y1=bbox;placed=(x0*S,(y0+off)*S)
 im.paste(crop.resize((crop.width*S,crop.height*S),Image.Resampling.NEAREST),placed)
 pdf.drawImage(ImageReader(crop),x0,H-(y1+off),width=crop.width,height=crop.height,mask=None)
 txt(38,15+off,'a  Omission diagnostics' if panel=='a' else 'b  Training ROC',size=14,bold=True)
 for k,y in enumerate(yticks):txt(33,y+off,f'{k/10:.1f}',size=11,align='right')
 xticks=[58,99,140,181,222,263,304,345,386,427,468] if panel=='a' else [58,100,142,183,225,267,308,350,391,433,475]
 for k,x in enumerate(xticks):txt(x,428+off,str(k*10) if panel=='a' else f'{k/10:.1f}',size=11,align='center')
 txt((38+x1-1)/2,443+off,'Cumulative threshold' if panel=='a' else 'Background fraction predicted (1 − specificity)',size=12,align='center')
 txt(7,223+off,'Fractional value' if panel=='a' else 'Sensitivity (1 − omission rate)',size=12,angle=90)
 legend=[('Fraction of background predicted','red'),('Omission on training samples','blue'),('Predicted omission','black')] if panel=='a' else [('Training data (AUC = 0.5934)','red'),('Random prediction (AUC = 0.5)','black')]
 for i,(label,col) in enumerate(legend):
  y=38+i*14+off;txt(677,y,label,size=10.5,align='right');square(683,y,col)
 # Prove each pixel of the source crop survives in every corresponding4x4block.
 pasted=im.crop((placed[0],placed[1],placed[0]+crop.width*S,placed[1]+crop.height*S))
 assert pasted.tobytes()==crop.resize(pasted.size,Image.Resampling.NEAREST).tobytes()
 manifest['panels'].append({'panel':panel,'original':source.name,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'crop_bbox_exclusive':list(bbox),'crop_size':list(crop.size),'crop_rgb_sha256':hashlib.sha256(crop.tobytes()).hexdigest(),'png_offset':list(placed),'all_source_pixels_preserved':True})
pdf.showPage();pdf.save();im.save(a.output/'Figure_05_Maxent_training_omission_and_ROC.png',dpi=(400,400))
(a.output/'provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(a.output)
