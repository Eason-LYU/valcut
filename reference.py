"""Local style measurements. Only the bounded numeric summary is portable."""
from pathlib import Path
import math
import shutil
import cv2 as cv
import numpy as np
from media import checkpoint, fingerprint, load, probe, run, save
from localize import tr

HZ=10


def frames(path,seconds):
    """Bound decoder memory and honor cancellation even on long matches."""
    for at in range(0,math.ceil(seconds),45):
        checkpoint()
        params=('-ss',at,'-i',path,'-t',45,'-map','0:v:0','-an','-vf',
                'fps=10,scale=128:72:flags=area','-pix_fmt','bgr24','-f','rawvideo','-')
        try:
            if not shutil.which('nvidia-smi'):raise RuntimeError()
            raw=run('ffmpeg','-hwaccel','cuda',*params)
        except RuntimeError:
            raw=run('ffmpeg','-threads',4,*params)
        yield from np.frombuffer(raw,np.uint8).reshape(-1,72,128,3)


def measure(path,seconds):
    """Estimate abrupt changes, dip boundaries, texture and hold time from low-res frames."""
    prev=hist=None
    deltas=[]
    color=[]
    signs=[]
    edges=[]
    for frame in frames(path,seconds):
        mid=frame[7:65,4:-4]
        hsv=cv.cvtColor(mid,cv.COLOR_BGR2HSV)
        gray=cv.cvtColor(mid,cv.COLOR_BGR2GRAY)
        # Use all three channels, distinguishing dark locations from bright skies.
        current=cv.calcHist([mid],[0,1,2],None,[6,6,6],[0,256]*3)
        current/=current.sum()
        thumb=cv.resize(mid,(16,9),interpolation=cv.INTER_AREA).astype('float32').ravel()
        signs.append((thumb-thumb.mean())/max(1.,float(thumb.std())))
        delta=(0,0,0)
        if prev is not None:
            change=cv.absdiff(mid,prev).max(2)
            delta=(change.mean(),(change>35).mean(),cv.compareHist(current,hist,cv.HISTCMP_BHATTACHARYYA))
        deltas.append(delta)
        color.append((gray.mean(),hsv[:,:,1].mean(),gray.std()))
        edges.append(cv.Laplacian(gray,cv.CV_32F).var())
        prev,hist=mid.copy(),current
    if len(signs)<10:raise ValueError(tr('参考视频至少需要一秒'))
    return np.array(deltas),np.array(color),np.array(edges),np.stack(signs)


def boundaries(delta,color,edge,signs):
    motion,area,distance=delta.T
    light=color[:,0]
    # Collapse neighboring spikes into one estimated change. Reject one-frame flashes.
    changes=[]
    for i in range(2,len(motion)-2):
        is_dark=light[i]<17 and max(light[max(0,i-6):i])>38 and max(light[i:i+7])>38
        if not is_dark and (motion[i]<30 or area[i]<.37 or distance[i]<.37):continue
        old,new=signs[i-2],signs[i+2]
        if (old@new)/len(old)>.82 and abs(light[i-2]-light[i+2])<28:continue
        spike=motion[i]/max(8,np.median(motion[max(1,i-4):i].tolist()+motion[i+1:i+5].tolist()))
        if not is_dark and spike<1.5 and distance[i]<.65:continue
        kind='dip' if is_dark else ('blur' if min(edge[i-1:i+2])<.42*np.median(edge[max(0,i-4):i+5]) else 'cut')
        weight=150 if is_dark else motion[i]*distance[i]
        if changes and i-changes[-1][0]<5:
            if weight<=changes[-1][1]:continue
            changes.pop()
        changes.append((i,float(weight),kind))
    return [dict(at=i/HZ,kind=kind) for i,_,kind in changes]


def cut_audio(hits,cuts):
    # A mixed game soundtrack contains gunfire. Do not call attacks musical beats.
    if not hits or not cuts:return None
    times=np.array([t for t,w in hits if w>=.7])
    if not len(times):return None
    return round(100*sum(np.min(np.abs(times-c['at']))<=.091 for c in cuts)/len(cuts),1)


def metrics(path,meta):
    from montage import accents
    duration=meta['duration']
    delta,color,edge,signs=measure(path,duration)
    cuts=boundaries(delta,color,edge,signs)
    last=np.flatnonzero(delta[:,0]>2.2)
    hold=round((len(delta)-1-last[-1])/HZ,1) if last.size else round(duration,1)
    if not last.size:raise ValueError(tr('参考片没有可分析的画面变化'))
    # An outro can have live particles over an otherwise stationary frame.
    if len(signs)>=30:
        changed=np.flatnonzero(signs[:-5]@signs[-6]/signs.shape[1]<.988)
        if changed.size:
            hold=max(hold,(len(signs)-1-int(changed[-1]))/HZ)
    if hold<1.5:hold=0.
    hold=float(hold)
    end=duration-hold
    cuts=[c for c in cuts if c['at']<end-.2]
    hits=accents(path,math.ceil(duration))[0] if meta['audio'] else []
    return dict(template=describe(cuts,duration,hold,color,hits),cuts=cuts),signs,color,hits


def describe(cuts,duration,hold,color,hits):
    end=duration-hold
    points=[0.]+[c['at'] for c in cuts]+[max(.1,end)]
    lens=np.diff(points)
    active=color[:max(1,round(end*HZ))]
    stats=np.median(active,axis=0)
    relative=[float(np.median([d for a,d in zip(points,lens) if i*end/3<=a+d/2<(i+1)*end/3] or lens.tolist())) for i in range(3)]
    summary=dict(version=1,seconds=round(duration,2),shots=len(lens),hold=hold,
                 median=round(float(np.median(lens)),2),thirds=[round(t,2) for t in relative],
                 flash=sum(c['kind']=='dip' for c in cuts),blur=sum(c['kind']=='blur' for c in cuts),
                 attack=cut_audio(hits,cuts),light=round(stats[0]*100/255,1),
                 saturation=round(stats[1]*100/255,1),mono=round(100*float((active[:,1]<14).mean()),1),
                 coverage=0.,slow=None,fast=None)
    return {k:float(v) if isinstance(v,np.floating) else v for k,v in summary.items()}


def match(reference,originals):
    """Find unambiguous, locally linear time correspondences at 10 Hz."""
    size=len(reference)
    quality=np.zeros(size)
    rival=np.zeros(size)
    index=np.full(size,-1)
    position=np.zeros(size)
    for k,raw in enumerate(originals):
        for start in range(0,len(raw),600):
            checkpoint()
            for i in range(0,size,300):
                window=slice(i,i+300)
                scores=reference[window]@raw[start:start+600].T/reference.shape[1]
                best=scores.argmax(1)
                values=scores.max(1)
                scores[np.abs(np.arange(scores.shape[1])[None,:]-best[:,None])<=8]=-1
                second=scores.max(1)
                same=(index[window]==k)&(abs(position[window]-best-start)<=8)
                better=values>quality[window]
                losing=np.where(same,0,np.minimum(values,quality[window]))
                rival[window]=np.maximum(rival[window],np.maximum(second,losing))
                index[window][better]=k
                position[window][better]=best[better]+start
                quality[window][better]=values[better]
    valid=(quality>.85)&((quality-rival)>.025)
    out=[]
    for i in range(5,size-5):
        if not valid[i]:continue
        span=np.arange(i-5,i+6)
        span=span[valid[span]&(index[span]==index[i])]
        if len(span)<7 or np.ptp(span)<7:continue
        x,y=span-span.mean(),position[span]
        slope=float(x@y/(x@x))
        if not .20<=slope<=3.5 or np.max(abs(y-y.mean()-slope*x))>1.25:continue
        code='slow' if slope<.82 else 'fast' if slope>1.19 else 'normal'
        out.append(dict(at=i/HZ,source=int(index[i]),time=float(position[i]/HZ),
                        rate=round(slope,2),kind=code))
    return out


def refine(cuts,rows,end):
    # A strong scene change can be a flick. Two tracks that stay on the same
    # source clock either side of it provide contrary evidence.
    found=list(cuts)
    for a,b in zip(rows,rows[1:]):
        gap=b['at']-a['at']
        if gap>2.5 or b['at']>=end:continue
        jump=(a['source']!=b['source'] or
              abs(b['time']-a['time']-gap*(a['rate']+b['rate'])/2)>1.)
        if not jump and gap<.45:
            found=[c for c in found if not a['at']<=c['at']<b['at']]
        if jump:
            t=round((a['at']+b['at'])/2,1)
            if not any(abs(t-c['at'])<max(.5,gap/2) for c in found):
                found.append(dict(at=t,kind='cut',matched=True))
    return sorted(found,key=lambda c:c['at'])


def verify_template(t):
    def number(x,lo,hi):
        return type(x) in (int,float) and lo<=x<=hi
    bad=ValueError(tr('风格文件无效或版本不兼容'))
    if type(t)!=dict or set(t)!=set('version seconds shots hold median thirds flash blur attack light saturation mono coverage slow fast'.split()):
        raise bad
    if type(t['version'])!=int or t['version']!=1 or not number(t['seconds'],1,86400):raise bad
    if not number(t['hold'],0,t['seconds']+.1) or not number(t['median'],.05,t['seconds']+.1):raise bad
    if type(t['thirds'])!=list or len(t['thirds'])!=3 or not all(number(x,.05,t['seconds']+.1) for x in t['thirds']):raise bad
    if any(type(t[k])!=int or not 0<=t[k]<=172801 for k in ('shots','flash','blur')):raise bad
    if t['shots']<=t['flash']+t['blur']:raise bad
    for key in ('light','saturation','mono','coverage','attack','slow','fast'):
        if key in ('attack','slow','fast') and t[key] is None:continue
        if not number(t[key],0,100):raise bad
    if ((t['slow'] is None)!=(t['fast'] is None) or
        (t['slow'] is not None and (t['coverage']<=0 or t['slow']+t['fast']>100.1))):raise bad
    return t


def analyze(work,video,sources=()):
    paths=[Path(p).resolve() for p in [video,*sources]]
    for p in paths:
        if not p.is_file() or p.suffix.lower() not in ('.mp4','.webm'):
            raise ValueError(tr('录像缺失或格式不支持  {}',p))
    if len(set(paths))!=len(paths):raise ValueError(tr('参考片和原片不能重复'))
    keys=[fingerprint(p) for p in paths]
    work.mkdir(exist_ok=True,parents=True)
    dest=work/'reference.report.json'
    if dest.exists():
        old=load(dest)
        if old.get('inputs')==keys and old.get('engine')==1:
            return verify_template(old['template'])
    report,signs,color,hits=metrics(paths[0],probe(paths[0]))
    t=report['template']
    if sources:
        def originals():
            for j,src in enumerate(paths[1:]):
                print(tr('比对原片 {}/{}',j+1,len(sources)),flush=True)
                yield measure(src,probe(src)['duration'])[3]
        rows=match(signs,originals())
        report['matches']=rows
        report['cuts']=refine(report['cuts'],rows,t['seconds']-t['hold'])
        t=report['template']=describe(report['cuts'],t['seconds'],t['hold'],color,hits)
        t['coverage']=round(100*len(rows)/len(signs),2)
        if len(rows)>=10 and t['coverage']>0:
            for key in ('slow','fast'):
                t[key]=round(100*sum(x['kind']==key for x in rows)/len(rows),1)
    verify_template(t)
    checkpoint()
    if keys!=[fingerprint(p) for p in paths]:raise ValueError(tr('原片已更改，请重新扫描'))
    save(dest,dict(report,inputs=keys,engine=1))
    return t


def reference(work,video,sources,template):
    if template:
        if template.stat().st_size>4096:raise ValueError(tr('风格文件无效或版本不兼容'))
        result=verify_template(load(template))
    else:
        result=analyze(work,video,sources)
    work.mkdir(exist_ok=True,parents=True)
    save(work/'reference.style.json',result)
    print(tr('风格模板已就绪'),flush=True)


def pace_shots(plan,rows,opts):
    """Shape handles within existing evidence, never split a continuous round."""
    template=verify_template(opts['reference'])
    segments=plan['segments']
    for i,shot in enumerate(segments):
        if shot['token'] in (opts.get('bounds') or {}):continue
        row=rows[shot['id']]
        third=min(2,int(3*(i+.5)/len(segments)))
        typical=template['thirds'][third]*.7+template['median']*.3
        head=min(3.,1.05+.41*typical)
        tail=min(2.5,.65+.35*typical)
        selected=[row['events'][j] for j in shot['indices']]
        first=min(e.get('ability_time',e['time']) for e in selected)
        last=max(max(e['time'],e.get('ability_after') or 0) for e in selected)
        left=first-head
        right=last+tail
        for j in shot['indices']:
            timing=row.get('timing') or []
            if j>=len(timing):continue
            evidence=timing[j]
            if evidence.get('anchor') is not None:left=min(left,evidence['anchor']-.65)
            if evidence.get('burst'):
                left=min(left,evidence['burst'][0]-.5)
                right=max(right,evidence['burst'][1]+.5)
        # The original window is an outer bound. Hand-set cuts always win.
        shot['start']=round(max(shot['start'],min(left,shot['max_start'])),6)
        shot['end']=round(min(shot['end'],max(right,shot['min_end'])),6)
        shot['reference_third']=third
        shot['reference_headroom']=round(shot['start'],6)
