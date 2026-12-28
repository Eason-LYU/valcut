"""Local edit timing. All analysis produces hints, never additional kill events."""
import math
from pathlib import Path

import cv2 as cv
import numpy as np

from media import checkpoint, fingerprint, load, save


def movement_runs(trace, rate, lo, hi):
    """Trust sustained movement, outside even isolated ammo / health changes."""
    a,b = math.ceil(lo*rate),min(len(trace),math.floor(hi*rate))
    if b-a < 2*rate:
        return []
    cue = np.asarray(trace[a:b])
    if cue.shape != (b-a,4):
        return []
    # Protect shots and damage, hard cuts, flashes, held angles and menus.
    busy = (cue[:,1:3].max(1)>0) | (cue[:,0]>72)
    moving = np.convolve((cue[:,0]>=9).astype(float),np.ones(rate)/rate,'same') >= .5
    safe = moving & (np.convolve(busy.astype(int),np.ones(rate+1),'same')==0)
    edges = np.flatnonzero(np.diff(np.r_[0,safe,0]))
    return [((a+int(i))/rate,(a+int(j))/rate,1.5)
            for i,j in edges.reshape(-1,2) if j-i>=rate*1.75]


def speed_windows(shot, row, events, mode, traces, overrides=None):
    """Only time-compress unused space between separate, verified fights."""
    if overrides and all(overrides.get(shot['id']+'-'+str(j))==1 for j in shot['indices']):
        return []
    if mode=='normal' and not overrides:
        return []
    ranges=[]
    if mode=='adaptive' and len(events)>1:
        trace=traces.get(row.get('key'),[])
        cuts=row.get('cuts') or []
        for a,b in zip(cuts,cuts[1:]):
            lo,hi=a[1],b[0]
            if hi-lo<2 or lo<shot['start'] or hi>shot['end']:
                continue
            before=[e for e in events if e['time']<lo]
            after=[e for e in events if e.get('ability_time',e['time'])>hi]
            if not before or not after or len(before)+len(after)!=len(events):
                continue
            lo=max(lo,max(max(e['seen'],e.get('ability_after') or 0) for e in before)+1.2)
            hi=min(hi,min(e.get('ability_time',e['time']) for e in after)-2.1)
            ranges.extend(movement_runs(trace,row['rate'],lo,hi))
    # Explicit per-kill overrides are keyed by evidence index, even after reordering.
    # Coalesce overlapping emphasis regions. Simultaneous kills share one clock.
    emphasis=[]
    for j,t in zip(shot['indices'],shot['marks']):
        mode_rate=.7 if mode!='normal' and t==row['last'] else 1.
        rate=(overrides or {}).get(shot['id']+'-'+str(j),mode_rate)
        if type(rate) not in (int,float) or rate not in (.5,.7,.85,1.):
            from localize import tr
            raise ValueError(tr('无效参数'))
        if rate==1:continue
        a,b=max(shot['start']+.18,t-.38),min(t+.67,shot['end']-.18)
        if b-a<.35 or not a<t<b:continue
        if emphasis and a<=emphasis[-1][1]:
            lo,hi,prior=emphasis.pop()
            a,b,rate=lo,max(hi,b),min(prior,rate)
        emphasis.append((a,b,rate))
    return sorted(ranges+emphasis)


def mapping(start,end,ranges):
    """Each entry gives original in/out, relative presentation in/out and rate."""
    result=[]
    pos=0.
    def part(a,b,speed):
        nonlocal pos
        if b-a<=1e-8:return
        stop=pos+(b-a)/speed
        result.append([a,b,round(pos,8),round(stop,8),speed])
        pos=stop
    cursor=start
    for a,b,speed in ranges:
        if a<cursor-1e-6 or b>end+1e-6 or b<=a:
            raise ValueError('Invalid speed range')
        part(cursor,a,1.)
        part(a,b,speed)
        cursor=b
    part(cursor,end,1.)
    return result


def offset(parts, at):
    for a,b,lo,hi,speed in parts:
        if at<=b:return lo+max(0.,at-a)/speed
    return parts[-1][3]


def resample_peaks(peaks,shot,fps,origin):
    """Max pool over the source interval covered by each output waveform bin."""
    count=math.ceil(shot['frames']/fps*40)
    parts=shot['map']
    samples=np.arange(count+1)/40
    edges=np.interp(samples,[p[2] for p in parts]+[parts[-1][3]],
                    [p[0] for p in parts]+[parts[-1][1]])
    indices=np.clip(np.rint((edges-origin)*40).astype(int),0,len(peaks)-1)
    return [max(peaks[a:max(a+1,b)]) for a,b in zip(indices,indices[1:])]


def shot_motion(prev, curr):
    """Median scene motion with a forward/backward tracking check, ignoring HUD."""
    points=cv.goodFeaturesToTrack(prev,120,.012,7)
    if points is None or len(points)<12:return [0.,0.,0.]
    moved,ok,_=cv.calcOpticalFlowPyrLK(prev,curr,points,None,winSize=(19,19),maxLevel=3)
    back,valid,_=cv.calcOpticalFlowPyrLK(curr,prev,moved,None,winSize=(19,19),maxLevel=3)
    good=((ok*valid).ravel()>0)&(np.linalg.norm((back-points).reshape(-1,2),axis=1)<1.5)
    delta=(moved-points).reshape(-1,2)[good]
    if len(delta)<10:return [0.,0.,0.]
    center=np.median(delta,axis=0)
    coherent=np.linalg.norm(delta-center,axis=1)<max(2.5,np.linalg.norm(center)*.30)
    if coherent.sum()/len(points)<.32:return [0.,0.,0.]
    return [round(float(n),2) for n in (*center,coherent.sum()/len(points))]


def transition(a,b):
    def direction(v):
        x,y,confidence=v
        if confidence<.32 or math.hypot(x,y)<4:return ''
        return 'h' if abs(x)>=abs(y) else 'v'
    first,last=direction(a),direction(b)
    if not first and not last:return 'cut'
    if first and last and (first!=last or a[0]*b[0]+a[1]*b[1]<0):
        return 'dip'
    return 'sweep_'+(first or last)


def motion_edits(work,plan,rows):
    """Read short edge pairs from existing local proxies. Missing evidence means a cut."""
    lookup={r['id']:r for r in rows}
    cache=work/'motion-v1.json'
    try:stats=load(cache) if cache.is_file() else {}
    except (ValueError,OSError):stats={}
    if not isinstance(stats,dict):stats={}
    def sample(shot,opening):
        r=lookup[shot['id']]
        path=work/'proxy'/Path(r.get('proxy','')).name
        if not path.is_file():return [0.,0.,0.]
        rate=r['rate']
        f=math.ceil(shot['start']*rate) if opening else math.floor(shot['end']*rate)-2
        if f<0 or f/rate<shot['start'] or (f+1)/rate>=shot['end']:return [0.,0.,0.]
        key=f'{fingerprint(path)}-{f}'
        if key not in stats:
            checkpoint()
            cap=cv.VideoCapture(str(path))
            try:
                cap.set(cv.CAP_PROP_POS_FRAMES,f)
                ims=[]
                for _ in range(2):
                    ok,im=cap.read()
                    if not ok:return [0.,0.,0.]
                    small=cv.resize(im,(400,224),interpolation=cv.INTER_AREA)
                    ims.append(cv.cvtColor(small[40:182,48:352],cv.COLOR_BGR2GRAY))
                stats[key]=shot_motion(*ims)
            finally:cap.release()
        return stats[key]
    shots=plan['segments']
    for a,b in zip(shots,shots[1:]):
        if a['fx_out']!='motion':continue
        outgoing,incoming=sample(a,False),sample(b,True)
        a['motion_out'],b['motion_in']=outgoing,incoming
        a['fx_out']=b['fx_in']=transition(outgoing,incoming)
    if stats:save(cache,stats)


def energy_profile(samples,hits):
    """Quarter-second loudness plus onset density, smoothed over 1.75 seconds."""
    if len(samples)<3000:return []
    bins=np.pad(samples,(0,(-len(samples))%3000)).reshape(-1,3000)
    loud=np.sqrt((bins*bins).mean(axis=1))
    if np.max(loud)<1e-5:return [0]*len(bins)
    density=np.zeros(len(bins))
    for t,weight in hits:
        density[min(int(t*4),len(density)-1)]+=weight
    def norm(x):
        return np.minimum(1,x/max(.0001,float(np.percentile(x,99.5))))
    curve=norm(loud)*.78+norm(density)*.22
    smooth=np.convolve(np.pad(curve,(3,3),mode='edge'),np.ones(7)/7,'valid')
    return np.rint(smooth*100).astype(int).tolist()


def recurring_sections(samples,energy):
    """Guess repeating high-energy passages from timbre. No audio or notes are stored."""
    # 0.5 s per descriptor. Avoid all-pairs memory growth on unusually long recordings.
    n=min(len(samples)//6000,1200)
    if n<50:return []
    pcm=samples[:n*6000].reshape(n,12,500)
    spectrum=np.abs(np.fft.rfft(pcm*np.hanning(500),axis=2)).mean(axis=1)
    bands=np.add.reduceat(spectrum[:,1:],[0,3,6,10,15,22,33,48,68,96,140,190],axis=1)
    profile=np.log1p(bands)
    profile-=profile.mean(axis=1,keepdims=True)
    profile-=profile.mean(axis=0,keepdims=True)
    profile/=np.maximum(np.linalg.norm(profile,axis=1,keepdims=True),.08)
    # Compare the sequence of timbres across six seconds, not just one loud beat.
    width=12
    count=n-width+1
    features=np.lib.stride_tricks.sliding_window_view(profile,width,axis=0).reshape(count,-1)
    sim=features@features.T/width
    runs=np.lib.stride_tricks.sliding_window_view(np.asarray(energy[:n*2]),width*2)[::2]
    power=runs.mean(axis=1)
    cutoff=max(35,float(np.percentile(energy,55)))
    dynamic=np.linalg.norm(profile[1:]-profile[:-1],axis=1)
    changing=np.convolve(dynamic,np.ones(width-1)/(width-1),'valid')>.28
    strong=(power>=cutoff)&changing
    # Nearby windows overlap. Require both a separate occurrence and contrast to the rest.
    i,j=np.triu_indices(count,width+4)
    eligible=(sim[i,j]>.81)&strong[i]&strong[j]
    if not eligible.any() or np.ptp(power)<12:return []
    strengths=np.where(eligible,sim[i,j]+.002*(power[i]+power[j]),-1)
    best=int(np.argmax(strengths))
    left,right=int(i[best]),int(j[best])
    out=[dict(at=left*.5,kind='hook'),dict(at=right*.5,kind='hook')]
    if left>=18 and power[left-14]<power[left]-10:
        out.append(dict(at=(left-14)*.5,kind='verse'))
    return out


def music_cue(energy,duration,plan,rows):
    """Find a contiguous music window whose build or peak complements the best play."""
    # Leave room for beat slips, and never force a short track to loop.
    shots=plan['segments']
    room=duration-plan['duration']-.52*len(shots)
    if room<.5 or len(energy)<12 or max(energy)-min(energy)<12:return 0.
    grades={r['id']:r.get('highlight') or 0 for r in rows}
    key=max(shots,key=lambda s:(s['ace'],grades[s['id']],s['kills'],s['impact']))
    anchor=key['impact']
    curve=np.asarray(energy,dtype=float)
    # Clamp candidate offsets to the actual analyzed content.
    shifts=np.arange(int(room*4)+1)
    def at(t):return curve[np.clip(shifts+round(t*4),0,len(curve)-1)]
    score=at(anchor)+.35*(at(anchor)-at(anchor-2.0))+.2*at(anchor+.5)
    for s in shots:
        score+=at(s['impact'])*.25*max(.1,grades[s['id']]/100)/len(shots)
    return int(np.argmax(score))/4 if score.max()>score[0]+4 else 0.


def sections(energy,patterns=(),cue=0.):
    """Describe audible changes, without assuming a verse/chorus song structure."""
    if len(energy)<4 or max(energy)<4:return []
    curve=np.asarray(energy)
    events=[dict(at=0.,kind='intro')]
    loud=int(np.argmax(curve))
    rises=curve[8:]-curve[:-8]
    if len(rises) and max(rises)>=24:
        k=int(np.argmax(rises))+8
        if k>10:events.append(dict(at=(k-8)/4,kind='build'))
        events.append(dict(at=k/4,kind='lift'))
    if max(energy)-min(energy)>=12 and loud>0:
        events.append(dict(at=loud/4,kind='peak'))
    for pattern in patterns:
        at=pattern['at']-cue
        if 0<=at<len(energy)/4:
            events.append(dict(at=at,kind=pattern['kind']))
    return sorted(events,key=lambda s:s['at'])
