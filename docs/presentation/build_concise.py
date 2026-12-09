"""Create the five-slide presentation option from reviewed evidence."""
from pathlib import Path
import argparse
import json
import shutil
import zipfile
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import build_assets as b

ap=argparse.ArgumentParser(); ap.add_argument('--source',type=Path,required=True); args=ap.parse_args()
root=Path(__file__).resolve().parent
out=root/'five-slides'; images=out/'images'; images.mkdir(parents=True,exist_ok=True)
b.ASSETS=images
source=args.source.resolve()

# Existing figures are already rendered from the same reviewed archives.
for old,new in [('01-system-architecture','01-design'),('05-project2-vs-project3','04-project2-vs-project3'),('06-booking-recovery','05-recovery')]:
    for ext in ['png','svg']: shutil.copyfile(root/f'images/{old}.{ext}',images/f'{new}.{ext}')

fig,ax=b.canvas('A booking commits once, even under competition.',
                'Search → hold → book → cancel. The UI uses the same backend as Flight Control.','02 / BOOKING + LIVE UI')
xs=[1.5,5.5,10.0,14.1]
for x,label in zip(xs,['UI / client','FastAPI','Booking primary','Standby']):
    b.box(ax,x-1.10,6.40,2.20,.65,label,color=b.BLUE if x<7 else b.TEAL,size=15)
    ax.plot([x,x],[6.25,2.75],color=b.LINE,ls='--')
steps=[(0,1,5.90,'Search, then request a hold'),(1,2,5.35,'Lock inventory; check seats; save hold'),
       (0,1,4.80,'Book with an idempotency key'),(1,2,4.25,'Save booking + seat count + retry answer'),
       (2,3,3.70,'Wait for WAL to be applied'),(3,2,3.20,'Applied acknowledgement'),
       (1,0,2.70,'201 confirmed, after commit')]
for i,j,y,label in steps:
    b.arrow(ax,(xs[i],y),(xs[j],y),b.TEAL if i>=2 or j>=2 else b.BLUE)
    ax.text((xs[i]+xs[j])/2,y+.12,label,ha='center',fontsize=14,
            bbox={'facecolor':b.BG,'edgecolor':'none','pad':1})
b.box(ax,.85,1.05,14.3,.95,'Locks prevent overselling. Retry keys prevent duplicate bookings.',
      'Holds expire after 60 seconds. Cancellation returns seats only once.',size=21)
b.note(ax,'LIVE UI: search → Hold seats and book → show booking ID → cancel',y=.65,size=14)
b.save(fig,'02-booking-and-correctness'); plt.close(fig)

m=b.load(source/'docs/figures/metrics.json')['catalog']; one,two=m['single'],m['split']
fig,ax=b.canvas('Two catalog nodes were slower in this workload.',
                '350,784 flights · same 96 searches · four clients · repeated single / split / split / single.','03 / CATALOG + QUERY PLAN')
for rect,title,vals,limit,unit in [([.09,.37,.36,.32],'Throughput · higher is better',[one['throughput'],two['throughput']],120,'searches/s'),
                                 ([.57,.37,.36,.32],'HTTP p95 · lower is better',[one['http_p95_ms'],two['http_p95_ms']],110,'ms')]:
    ca=fig.add_axes(rect); b.chart_style(ca)
    bars=ca.bar([0,1],vals,color=[b.TEAL,b.BLUE],width=.52)
    ca.set_xticks([0,1],['One node','Two nodes']); ca.set_ylim(0,limit); ca.set_ylabel(unit)
    ca.set_title(title,loc='left',fontsize=18,pad=20)
    for bar,v in zip(bars,vals): ca.text(bar.get_x()+bar.get_width()/2,v+limit*.04,f'{v:.2f}',ha='center',fontsize=22,weight='bold')
b.box(ax,.85,1.37,14.3,1.10,'Plan evidence: filters reach indexes; both remote nodes are still visited.',
      'BOI–JFK coordinator probe: 22.402 ms · separate node probes: 0.095 / 0.068 ms',size=20)
b.note(ax,'576 measured requests per layout; response hashes match. Same laptop; two nodes get twice the catalog resources.',y=.91,size=12.5)
b.note(ax,'Extra remote work may explain the slowdown. Diagnostic plan times are not HTTP percentiles.',y=.55,size=12.5)
b.save(fig,'03-catalog-and-query-plan'); plt.close(fig)

stems=['01-design','02-booking-and-correctness','03-catalog-and-query-plan','04-project2-vs-project3','05-recovery']
from PIL import Image,ImageDraw
with PdfPages(out/'five-slide-visuals.pdf') as pdf:
    for stem in stems:
        fig=plt.figure(figsize=(16,9)); ax=fig.add_axes([0,0,1,1]); ax.imshow(Image.open(images/f'{stem}.png')); ax.axis('off'); pdf.savefig(fig); plt.close(fig)
overview=Image.new('RGB',(1600,1470),'#E6ECF2'); draw=ImageDraw.Draw(overview)
for i,stem in enumerate(stems):
    im=Image.open(images/f'{stem}.png').convert('RGB'); im.thumbnail((800,450)); x=(i%2)*800; y=(i//2)*490
    overview.paste(im,(x,y)); draw.text((x+15,y+455),stem,fill=b.INK)
overview.save(out/'overview.png')
shutil.copyfile(root/'query-plan-evidence.json',out/'query-plan-evidence.json')
shutil.copyfile(root/'measurements.json',out/'measurements.json')
target=out/'five-slide-materials.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(out.rglob('*')):
        if p.is_file() and p!=target: z.write(p,p.relative_to(out))
print(target)
