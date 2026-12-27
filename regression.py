"""Compare local snapshots without exporting, changing selections, or copying footage."""
import argparse
from collections import Counter
from pathlib import Path
from media import load
from review import timeline, validate


def identity(r):
    return (r['key'],r['id'],r['player'],r['score'],r['kills'],r['ace'],
            tuple((e['time'],e['victim']) for e in r['events']))


def compare(old,new,config):
    if [r['key'] for r in load(old/'media.json')]!=[r['key'] for r in load(new/'media.json')]:
        raise ValueError('Source fingerprints or order changed')
    before=load(old/'candidates.json')
    rows=load(new/'candidates.json')
    known=Counter(map(identity,before))
    now=Counter(map(identity,rows))
    diffs=[]
    for label,items in [('missing',known-now),('added',now-known)]:
        diffs.extend((label,key[1]) for key in items.elements())
    previous={identity(r):r for r in before}
    for r in rows:
        old_row=previous.get(identity(r))
        if old_row and any(old_row.get(k)!=r.get(k) for k in ('multi','eligible')):
            diffs.append(('classification',r['id']))
    checks=0
    for r in rows:
        if not r['eligible']:continue
        item=dict(r,selected=True)
        for mode in ['every','multi']:
            if mode=='multi' and not r['multi']:continue
            for style in ('clean','vertical','recap'):
                for cut in ('smart','continuous','classic'):
                    plan=timeline([item],style,dict(config,mode=mode,cut=cut))
                    validate([item],plan,[r['id']])
                    spans=[[s['start'],s['end']] for s in plan['segments']]
                    if len(spans)==0 or any(a<r['limits'][0] or b>r['limits'][1] for a,b in spans):
                        raise ValueError('Out of bounds '+r['id'])
                    if plan['cut']=='continuous' and len(spans)!=1:
                        raise ValueError('Unexpected jump cut '+r['id'])
                    if plan['cut']!='continuous':
                        expected=r['cuts'] if cut=='smart' else r['classic_cuts']
                        if spans!=expected:raise ValueError('Preview mismatch '+r['id'])
                    checks+=1
    print('Candidates:',len(rows),'kills:',sum(r['kills'] for r in rows),
          'multi:',sum(r['multi'] for r in rows),'plans verified:',checks,'changes:',diffs)
    return not diffs


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path)
    p.add_argument('current',type=Path)
    p.add_argument('--config',type=Path,default=Path(__file__).with_name('config.json'))
    args=p.parse_args()
    raise SystemExit(0 if compare(args.baseline,args.current,load(args.config)) else 1)
