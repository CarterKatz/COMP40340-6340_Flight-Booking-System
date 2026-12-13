"""Render presentation figures from archived experiment evidence; no airline writes.

uv run --no-project --with matplotlib --with pillow python docs/presentation/build_assets.py --source <reviewed checkout>
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import zipfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image, ImageOps, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ASSETS = OUT / 'images'
ASSETS.mkdir(parents=True, exist_ok=True)
NAVY, TEAL, BLUE, AMBER, RED = '#142C46', '#007F78', '#487DA8', '#A46512', '#AE4141'
INK, MUTED, BG, LINE = '#203549', '#526579', '#F7F9FC', '#D7E1E9'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'text.color': INK,
                     'axes.labelcolor': INK, 'xtick.color': MUTED, 'ytick.color': MUTED,
                     'font.size': 17, 'svg.fonttype': 'none', 'pdf.fonttype': 42})
FIGURES = []

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def canvas(title, subtitle, section):
    fig = plt.figure(figsize=(16, 9), facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set(xlim=(0,16), ylim=(0,9)); ax.axis('off')
    ax.plot([.65,1.45],[8.52,8.52],color=TEAL,lw=5)
    ax.text(.65,8.0,title,fontsize=30,weight='bold',va='center')
    ax.text(.65,7.43,subtitle,fontsize=16,color=MUTED,va='center')
    ax.text(.65,.30,'FLIGHT BOOKING SYSTEM  /  PROJECT 3',fontsize=10,color=MUTED)
    ax.text(15.35,.30,section,fontsize=10,color=MUTED,ha='right')
    return fig,ax

def box(ax,x,y,w,h,title,detail='',color=TEAL,fill='white',size=19):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.02,rounding_size=.12',
                             facecolor=fill,edgecolor=LINE,linewidth=1.5))
    ax.plot([x+.20,x+w-.20],[y+h-.14,y+h-.14],color=color,lw=3)
    ax.text(x+w/2,y+h*.64 if detail else y+h/2,title,ha='center',va='center',
            fontsize=size,weight='bold',color=color)
    if detail:
        ax.text(x+w/2,y+h*.29,detail,ha='center',va='center',fontsize=14,linespacing=1.4)

def arrow(ax,a,b,color=TEAL,dashed=False):
    ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=19,
                               linewidth=2,color=color,linestyle='--' if dashed else '-'))

def note(ax,text,y=.85,color=MUTED,size=14):
    ax.text(.75,y,text,fontsize=size,color=color,va='center')

def save(fig,stem):
    for suffix in ('png','svg'):
        fig.savefig(ASSETS / f'{stem}.{suffix}',dpi=160,facecolor=BG)
    FIGURES.append((stem,fig))

def chart_style(ax):
    ax.set_facecolor(BG)
    for spine in ax.spines.values(): spine.set_visible(False)
    ax.grid(axis='y',color=LINE,linewidth=.8); ax.set_axisbelow(True)
    ax.tick_params(length=0,labelsize=15)

def walk(node):
    yield node
    for child in node.get('Plans',[]): yield from walk(child)

def build(source):
    paired = source/'experiments/results/paired-20261208-203245'
    recovery = source/'experiments/results/recovery-20261208-171255'
    scale = source/'experiments/results/catalog-20261207-155026'
    metrics = load(source/'docs/figures/metrics.json')
    p2, p3 = load(paired/'p2/test-5.json'), load(paired/'p3/test-5.json')
    trials = [load(recovery/f'trial-{n}/recovery.json') for n in (1,2,3)]
    before=[]
    for n,trial in enumerate(trials,1):
        events=[json.loads(line) for line in (recovery/f'trial-{n}/acknowledgements.jsonl').read_text().splitlines()]
        before.append(sum(e['kind']=='ack' and e['monotonic']<trial['times']['failure_started'] for e in events))

    fig,ax=canvas('Split the schedule. Keep booking writes together.',
                  'Read-only catalog shards share flight IDs with local inventory.','01 / ARCHITECTURE')
    box(ax,.8,4.45,3.25,1.35,'UI / Flight Control','HTTP requests',BLUE)
    box(ax,5,4.45,3.25,1.35,'FastAPI airline','search · hold · book · cancel',BLUE)
    box(ax,9.45,4.25,5.6,1.75,'Booking primary','inventory · holds · bookings\npassengers · idempotency keys')
    arrow(ax,(4.07,5.12),(4.96,5.12),BLUE)
    arrow(ax,(8.28,5.12),(9.40,5.12),BLUE)
    box(ax,4.9,1.62,3.1,1.32,'Catalog node 1','Schedule partition A',BLUE)
    box(ax,8.55,1.62,3.1,1.32,'Catalog node 2','Schedule partition B',BLUE)
    box(ax,12.2,1.62,3.05,1.32,'Booking standby','Physical database copy',TEAL,size=17)
    arrow(ax,(10.5,4.20),(6.45,2.99),BLUE)
    arrow(ax,(11.4,4.20),(10.1,2.99),BLUE)
    arrow(ax,(13.8,4.20),(13.8,2.99),TEAL)
    ax.text(7.4,3.60,'postgres_fdw: schedule reads',fontsize=14,color=BLUE,ha='center')
    ax.text(13.72,3.42,'Synchronous WAL\nremote_apply',fontsize=13,color=TEAL,ha='center')
    note(ax,'A two-leg reservation commits in one database transaction. Catalog writes are outside booking traffic.')
    save(fig,'01-system-architecture')

    fig,ax=canvas('One booking: reserve, commit, then acknowledge.',
                  'The UI calls the same API as Flight Control. Payment tokens are simulated.','02 / API SEQUENCE')
    xs=[1.55,5.5,10.1,14.05]
    for x,label,c in zip(xs,['Traveler / UI','FastAPI','Booking primary','Standby'],[BLUE,BLUE,TEAL,TEAL]):
        box(ax,x-1.10,6.55,2.20,.52,label,color=c,size=15)
        ax.plot([x,x],[6.42,1.37],color=LINE,lw=1.5,ls='--')
    steps=[(0,1,6.10,'GET /search'),(1,0,5.62,'Candidate itineraries'),
           (0,1,5.12,'POST /holds'),(1,2,4.62,'Lock inventory; check; insert hold'),
           (1,0,4.12,'201: 60-second hold'),(0,1,3.62,'POST /bookings + retry key'),
           (1,2,3.12,'Save booking + inventory + retry answer'),
           (2,3,2.62,'Commit WAL; wait for apply'),(3,2,2.12,'Applied acknowledgement'),
           (1,0,1.62,'201: confirmed booking')]
    for i,j,y,label in steps:
        arrow(ax,(xs[i],y),(xs[j],y),TEAL if i>=2 or j>=2 else BLUE)
        ax.text((xs[i]+xs[j])/2,y+.13,label,ha='center',fontsize=13.8,
                bbox={'facecolor':BG,'edgecolor':'none','pad':1})
    note(ax,'Identical booking retries replay the saved response. A different payload with the same key is rejected.',y=.79)
    save(fig,'02-booking-api-sequence')

    fig,ax=canvas('The last seat is decided under a database lock.',
                  'Illustrative example: one seat remaining, many simultaneous hold requests.','03 / CONCURRENCY')
    box(ax,.8,4.65,3.55,1.35,'Concurrent travelers','Each requests the last seat',BLUE)
    box(ax,5.2,4.65,4.15,1.35,'Inventory row lock','SELECT ... FOR UPDATE',TEAL)
    arrow(ax,(4.4,5.3),(5.15,5.3),BLUE)
    box(ax,10.25,5.15,4.8,1.15,'First transaction','Rechecks availability; commits hold',TEAL)
    box(ax,10.25,3.40,4.8,1.15,'Waiting transactions','See the hold; return HTTP 409',AMBER)
    arrow(ax,(9.4,5.35),(10.20,5.70),TEAL)
    arrow(ax,(9.4,5.05),(10.20,3.95),AMBER)
    box(ax,.9,1.60,14.1,1.15,'Available = capacity − seats sold − active, unexpired holds',
        'Hold, book and cancel lock inventory in the same flight-ID order.',TEAL,size=22)
    note(ax,'Search is a snapshot. Only a committed hold reserves seats. The system tracks seat quantities, not numbered seats.')
    save(fig,'03-last-seat-locking')

    fig,ax=canvas('Two catalog nodes were slower in this workload.',
                  'Same 350,784 flights (2027 + 2028); identical results across all measured searches.','04 / CATALOG EXPERIMENT')
    one,two=metrics['catalog']['single'],metrics['catalog']['split']
    for rect,title,vals,limit,unit in [([.09,.28,.36,.42],'Throughput · higher is better',[one['throughput'],two['throughput']],120,'searches/s'),
                                     ([.57,.28,.36,.42],'HTTP p95 · lower is better',[one['http_p95_ms'],two['http_p95_ms']],110,'ms')]:
        cax=fig.add_axes(rect); chart_style(cax)
        bars=cax.bar([0,1],vals,color=[TEAL,BLUE],width=.52)
        cax.set_xticks([0,1],['One node','Two nodes']); cax.set_ylim(0,limit); cax.set_ylabel(unit)
        cax.set_title(title,loc='left',fontsize=18,pad=24)
        for bar,value in zip(bars,vals):
            cax.text(bar.get_x()+bar.get_width()/2,value+limit*.035,f'{value:.2f}',ha='center',fontsize=23,weight='bold')
    note(ax,'96 fixed searches · concurrency 4 · warmup + 3 passes per phase · single / split / split / single',y=1.57)
    note(ax,'576 requests per layout · same laptop · two nodes have twice the catalog CPU/memory budget',y=1.13,size=13)
    note(ax,'Extra remote work is a plausible explanation; this experiment does not isolate each cost.',y=.73,size=13)
    save(fig,'04-catalog-one-vs-two')

    fig,ax=canvas('Project 2 vs. Project 3: audit latency and scores',
                  'Latest paired run · seed 4340 · same Linux client, updated grader and unchanged 2027 catalog.','05 / A–B COMPARISON')
    cax=fig.add_axes([.08,.28,.49,.40]); chart_style(cax)
    labels=['Search','Hold','Book','Cancel']; ops=['search','hold','book','cancel']
    vals2=[p2['ops'][k]['p95_server_ms'] for k in ops]; vals3=[p3['ops'][k]['p95_server_ms'] for k in ops]
    for off,vals,col,label in [(-.18,vals2,TEAL,'Project 2'),(.18,vals3,BLUE,'Project 3')]:
        bars=cax.bar([i+off for i in range(4)],vals,.32,color=col,label=label)
        for b,v in zip(bars,vals): cax.text(b.get_x()+b.get_width()/2,v+5,f'{v:g}',ha='center',fontsize=13)
    cax.set_xticks(range(4),labels); cax.set_ylim(0,325); cax.set_ylabel('p95 server time (ms)')
    cax.legend(frameon=False,loc='upper left',bbox_to_anchor=(0,1.19),ncol=2,fontsize=14)
    ax.text(10.05,6.30,'Grader scores',fontsize=20,weight='bold')
    ax.text(12.45,5.83,'P2',fontsize=15,weight='bold'); ax.text(14.12,5.83,'P3',fontsize=15,weight='bold')
    for y,label,v2,v3 in zip([5.28,4.68,4.08,3.48],['Test 2 · rush','Test 3 · last seats','Test 4 · restart','Test 5 · audit'],metrics['flightcontrol']['p2_scores'],metrics['flightcontrol']['p3_scores']):
        ax.text(9.75,y,label,fontsize=15)
        for x,v in [(12.65,v2),(14.3,v3)]: ax.text(x,y,f'{v:.2f}',ha='center',fontsize=19,weight='bold',color=TEAL if v else RED)
    ax.text(9.75,2.65,'Test 2: both reached the 15-minute limit.',fontsize=13,color=RED)
    note(ax,'P3 audit: 1,751 / 1,752 travelers correct; one search timeout. Ledger audit matched.',y=1.60,size=14)
    note(ax,'P2 has only the API-key compatibility patch. P3 uses additional nodes; this does not isolate replication cost.',y=1.11,size=12.8)
    note(ax,'Latency bars are Test 5 Server-Timing p95, not HTTP round-trip time or Test 2 capacity.',y=.71,size=12.8)
    save(fig,'05-project2-vs-project3')

    fig,ax=canvas('Primary failure: recovery in 4.9–6.2 seconds',
                  'Three completed trials · synchronous replication verified before SIGKILL · old primary fenced.','06 / RECOVERY RESULTS')
    cax=fig.add_axes([.09,.31,.42,.37]); chart_style(cax)
    values=[t['recovery_seconds'] for t in trials]
    bars=cax.bar(range(3),values,width=.5,color=[TEAL,TEAL,BLUE]); cax.set_ylim(0,8)
    cax.set_xticks(range(3),['Trial 1','Trial 2','Trial 3']); cax.set_ylabel('Recovery time (seconds)')
    for b,v in zip(bars,values): cax.text(b.get_x()+b.get_width()/2,v+.23,f'{v:.3f} s',ha='center',fontsize=22,weight='bold')
    box(ax,9.1,4.60,5.7,1.5,'0 lost confirmed bookings','0 changed confirmations · 0 unresolved outcomes',TEAL,size=23)
    ax.text(9.15,3.85,'Acknowledged before failure: 74 / 74 / 76',fontsize=16)
    ax.text(9.15,3.30,'Total during trials: 160 / 160 / 156',fontsize=16)
    ax.text(9.15,2.60,'External fsynced ledger + booking reconciliation',fontsize=14,color=MUTED)
    note(ax,'Timer: failure command starts → first acknowledged booking whose intent began after promotion.',y=1.70,size=14)
    note(ax,'Promotion is orchestrated. New connections select the writable host. Redundancy is restored separately.',y=1.18,size=13)
    note(ax,'All nodes share one physical laptop. The experiment does not test loss of that host or shared storage.',y=.73,size=13)
    save(fig,'06-booking-recovery')

    plans=load(scale/'2-split.json')['plans']
    first=plans['coordinator-BOI-JFK']; n1=plans['node1-BOI-day']; n2=plans['node2-BOI-day']
    scans=[n for n in walk(first['Plan']) if n['Node Type']=='Foreign Scan']
    fig,ax=canvas('The plan pushes filters down, but visits both nodes.',
                  'Actual EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON) · split layout · BOI → JFK.','07 / QUERY PLAN')
    box(ax,.9,4.65,4.3,1.45,'Coordinator','Foreign Scan + remote SQL\nBOI / local date filters',BLUE)
    box(ax,6.35,5.25,4.20,1.15,'Catalog node 1','Bitmap Index Scan: catalog_origin_date',TEAL,size=18)
    box(ax,6.35,3.55,4.20,1.15,'Catalog node 2','Index Scan: catalog_origin_departure',BLUE,size=18)
    arrow(ax,(5.25,5.53),(6.3,5.83),TEAL); arrow(ax,(5.25,5.1),(6.3,4.13),BLUE)
    ax.text(11.05,5.78,f"{n1['Execution Time']:.3f} ms",fontsize=24,weight='bold',color=TEAL)
    ax.text(11.05,4.08,f"{n2['Execution Time']:.3f} ms",fontsize=24,weight='bold',color=BLUE)
    box(ax,.9,1.58,13.9,1.25,f"Full coordinator probe: {first['Execution Time']:.3f} ms",
        'Node timings above are separate diagnostic queries, not components to add or HTTP percentiles.',TEAL,size=24)
    note(ax,'Remote SQL also bounds second-leg departure times. Local inventory is joined before ranking.',y=.92,size=14)
    note(ax,'Source: catalog-20261207-155026/2-split.json · full unabridged plans included in this package.',y=.57,size=11)
    save(fig,'07-query-plan-evidence')

    excerpt={'source':'experiments/results/catalog-20261207-155026/2-split.json',
             'plans':{k:plans[k] for k in ['coordinator-BOI-JFK','node1-BOI-day','node2-BOI-day']}}
    (OUT/'query-plan-evidence.json').write_text(json.dumps(excerpt,indent=2),encoding='utf-8')
    (OUT/'measurements.json').write_text(json.dumps({'review_commit':'51d131e','metrics':metrics,
        'audit_p2':p2,'audit_p3':p3,'pre_failure_acknowledged':before,
        'source_paired':str(paired.relative_to(source)), 'source_recovery':str(recovery.relative_to(source)),
        'source_catalog':str(scale.relative_to(source))},indent=2),encoding='utf-8')
    for stem in ['ui-search','ui-booked','ui-cancelled']:
        shutil.copyfile(source/f'docs/figures/{stem}.jpg',ASSETS/f'{stem}.jpg')
    with PdfPages(OUT/'visuals-preview.pdf') as pdf:
        for _,fig in FIGURES: pdf.savefig(fig,facecolor=BG)
    thumbs=[]
    for stem,_ in FIGURES:
        im=Image.open(ASSETS/f'{stem}.png').convert('RGB'); im.thumbnail((800,450)); thumbs.append(im)
    contact=Image.new('RGB',(1600,4*490),(230,236,242)); draw=ImageDraw.Draw(contact)
    for i,im in enumerate(thumbs):
        x=(i%2)*800; y=(i//2)*490; contact.paste(im,(x,y)); draw.text((x+15,y+455),FIGURES[i][0],fill=INK)
    contact.save(OUT/'visuals-overview.png')
    for _,fig in FIGURES: plt.close(fig)
    print(f'Rendered {len(FIGURES)} figures as 2560 x 1440 PNG and editable SVG, plus preview and evidence.')

def package():
    target=OUT/'flight-booking-presentation-materials.zip'
    files=[p for p in OUT.rglob('*') if p.is_file() and p!=target and '__pycache__' not in p.parts]
    manifest={str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.name!='SHA256SUMS.json'}
    (OUT/'SHA256SUMS.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file() and p!=target and '__pycache__' not in p.parts: z.write(p,p.relative_to(OUT))
    print(target)

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--source',type=Path,default=ROOT)
    ap.add_argument('--package-only',action='store_true'); args=ap.parse_args()
    if not args.package_only: build(args.source.resolve())
    package()
