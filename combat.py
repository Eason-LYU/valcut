"""Local timing cues on the 1080p analysis proxy. No signal here awards a kill."""
from collections import Counter
import cv2 as cv
import numpy as np
from media import run, checkpoint


def glyph(im, box):
    x,y,r,b=box
    return cv.inRange(im[y:b,x:r],(195,205,207),(255,255,255))


def changed(old,new):
    # Ignore a hidden weapon, flash or menu instead of treating it as a shot.
    if old is None or new.size==0:return False
    if not all(.045<m.mean()/255<.47 for m in (old,new)):return False
    return cv.countNonZero(cv.absdiff(old,new))>new.size*.055


def headshot(line):
    """Look for the four diagonal ticks surrounding the divided cross."""
    if line.shape[0]<26 or line.shape[1]<140:return False
    yy,xx=np.mgrid[-12:13,-12:13]
    a,b=np.minimum(abs(xx),abs(yy)),np.maximum(abs(xx),abs(yy))
    template=(((a<=1)&(b>=4))|((a>=5)&(b-a<=1)&(a+b<=15))).astype('uint8')*255
    bright=cv.subtract(cv.cvtColor(line[:,60:-50],cv.COLOR_BGR2GRAY),156)
    # Soften subpixel offsets across 1080p and rescaled 1440p recordings.
    match=cv.matchTemplate(cv.GaussianBlur(bright,(3,3),.7),
                           cv.GaussianBlur(template,(3,3),.7),cv.TM_CCOEFF_NORMED)
    return bool(cv.minMaxLoc(match)[1]>.52)


def teams(im):
    """Replay POV diamond and alive bars. Return nothing on an ambiguous HUD."""
    if im.shape[:2]!=(88,1920):return None
    y,x=np.mgrid[-9:10,-10:11]
    diamond=(abs(abs(x)+abs(y)-8)<=1).astype('uint8')*255
    counts=[]
    pov=[]
    for side,origin in enumerate((466,1190)):
        count=0
        for center in range(origin,origin+5*66,66):
            panel=im[6:28,center-13:center+14]
            edge=cv.subtract(cv.cvtColor(panel,cv.COLOR_BGR2GRAY),152)
            marker=cv.minMaxLoc(cv.matchTemplate(edge,diamond,cv.TM_CCOEFF_NORMED))[1]>.62
            bar=im[77:82,center-17:center+17].max(axis=2)
            if (bar>135).mean()>.86 and im[32:68,center-18:center+18].std()>23:
                count+=1
                if marker:pov.append(side)
        counts.append(count)
    if len(pov)==1 and min(counts)>0:return counts[pov[0]],counts[1-pov[0]]


def enrich(ocr,history,event,line):
    event['headshot']=headshot(line)
    snapshots=[s for s in history if event['time']-.85<=s[0]<event['time']]
    if not snapshots:return
    hp=[]
    for _,patch,_ in snapshots[-2:]:
        txt,conf=ocr.recognize(patch)
        if conf>=.90 and txt.isdecimal() and 0<int(txt)<=150:hp.append(int(txt))
    if len(hp)==2 and hp[0]==hp[1]:event['hp_before']=hp[0]
    if not event['live']:
        match,n=Counter(teams(s[2]) for s in snapshots).most_common(1)[0]
        if match and n>=2:event['alive_before']=list(match)


class Trace:
    def __init__(self):
        self.last=None
        self.frames=[]

    def add(self,im):
        # Proxy coordinates are normalized in media.py, including black bars.
        center=cv.cvtColor(cv.resize(im[253:807,464:1456],(96,54)),cv.COLOR_BGR2GRAY)
        ammo=glyph(im,(1276,1005,1331,1045))
        life=glyph(im,(575,1005,652,1045))
        motion=0
        if self.last is not None:
            old,mag,hp=self.last
            motion=int(cv.absdiff(center,old).mean())
            shot=changed(mag,ammo)
            hit=changed(hp,life)
        else:shot=hit=False
        self.frames.append([motion,int(shot),int(hit),0])
        self.last=center,ammo,life
        return im[1003:1047,575:652].copy()


def audio_peaks(raw,rate):
    """Return bins with sharp rising edges relative to local energy, not speech labels."""
    samples=np.frombuffer(raw,dtype='<i2')
    n=len(samples)//400
    if n<4:return []
    pcm=samples[:n*400].astype('float32').reshape(n,400)
    rms=np.sqrt((pcm*pcm).mean(1)+1)
    baseline=np.maximum(90,cv.blur(rms[:,None],(1,21)).ravel())
    transient=(rms>baseline*1.45)&(rms>np.roll(rms,1)*1.28)
    transient[0]=False
    return sorted({int(i*rate//20) for i in np.flatnonzero(transient)})


def sound(rec,events,frames,track):
    if not 0<=track<len(rec.get('audio',[])):return 'unavailable'
    # Decode only audio near candidates. Blocks cap memory even on long matches.
    times=[e['time'] for e in events if e['mine']]
    blocks=sorted({int(max(0,t+shift)//60)*60 for t in times for shift in (-6,0,5)
                   if t+shift<rec['duration']})
    rate=rec['rate']
    try:
        for start in blocks:
            checkpoint()
            pcm=run('ffmpeg','-ss',start,'-t',60,'-i',rec['source'],'-map',f'0:a:{track}',
                    '-vn','-ac',1,'-af','aresample=8000:async=1:first_pts=0','-ar',8000,'-f','s16le','-')
            for i in audio_peaks(pcm,rate):
                pos=start*rate+i
                if pos<len(frames):frames[pos][3]=1
    except (RuntimeError,OSError) as ex:
        if isinstance(ex,InterruptedError):raise
        for f in frames:f[3]=0
        return 'unavailable'
    return 'ok' if blocks else 'unused'


def rating(events):
    n=len(events)
    quick=sum(b['time']-a['time']<=3 for a,b in zip(events,events[1:]))
    hs=sum(bool(e.get('headshot')) for e in events)
    hp=min((e['hp_before'] for e in events if 'hp_before' in e),default=None)
    enemies=max((e['alive_before'][1] for e in events if e.get('alive_before',[0])[0]==1),default=0)
    points=min(100,10+12*min(n,5)+min(12,4*quick)+min(12,4*hs)+
               (6 if hp and hp<=40 else 0)+(8 if enemies>=2 else 0))
    return dict(highlight=points,headshots=hs,fast_kills=quick,min_hp=hp,solo_vs=enemies)


def strong(f):
    motion,ammo,damage,sound=f
    return (ammo and (sound or motion>=7)) or (damage and motion>=6)


def adaptive(row,frames):
    """Extend around connected bursts. Cut only between verified kill clusters."""
    rate=row['rate']
    left,right=row['limits']
    result=[]
    log=[]
    previous=None
    for e in row['events']:
        anchor=e.get('ability_time',e['time'])
        t=e['time']
        start=round(anchor*rate)
        stop=round(t*rate)
        a,b=start,stop
        # A run of fire may begin several seconds before a kill. A single
        # sound or a camera pan by itself cannot extend this run.
        for j in range(start,max(0,start-int(4*rate))-1,-1):
            if a-j>rate*1.05:break
            if j<len(frames) and strong(frames[j]):a=j
        for j in range(stop+1,min(len(frames),stop+int(rate*2.5)+1)):
            if j-b>rate*.85:break
            if strong(frames[j]):b=j
        pre=1.95 if not result else 1.55
        # Leave room to see a held angle before the first peek.
        hold=frames[max(0,a-rate):a]
        if len(hold)>=rate*.7 and np.median([f[0] for f in hold])<8:pre+=.45
        if 'ability_time' in e:pre=max(2.5,pre)
        if e.get('alive_before',[0])[0]==1:pre=max(2.5,pre)
        lo=max(left,round(a/rate-pre,3))
        last=e is row['events'][-1]
        post=(1.85 if last else 1.2)+(.45 if last and row['ace'] else 0)
        hi=min(right,round(max(t+post,b/rate+.95,e['seen']+.55),3))
        if e.get('ability_after') is not None:
            hi=min(right,max(hi,e['ability_after']+1.25))
        # Preserve the kill-to-kill transition, and only jump over a real pause.
        join=False
        if result:
            gap=anchor-previous
            join=gap<=6.1 or lo-result[-1][1]<1.15
            if not join and gap<=10 and e.get('alive_before',[0])[0]==1:
                join=True
            if not join and gap<=12:
                middle=frames[round(result[-1][1]*rate):round(lo*rate)]
                width=max(1,round(rate*1.75))
                join=len(middle)>=width and all(any(strong(x) for x in middle[i:i+width])
                                                 for i in range(len(middle)-width+1))
        if join:result[-1][1]=max(result[-1][1],hi)
        else:result.append([lo,hi])
        previous=t
        log.append(dict(kill=t,anchor=anchor,burst=[a/rate,b/rate],joined=bool(join)))
    row['timing']=log
    return result
