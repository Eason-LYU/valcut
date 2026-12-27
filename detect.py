"""Replay HUD detector. Times are seconds on the original presentation clock."""
from localize import tr
import re,time
from collections import Counter,deque
from difflib import SequenceMatcher
import cv2 as cv
import numpy as np
from ocr import Reader
from media import save, load, checkpoint

def crop(im,box):
    x,y,r,b=box
    return im[y:b,x:r]

def norm(s):
    return ''.join(c for c in s.casefold() if c.isalnum()).translate(str.maketrans('0il','o11'))

def similar(a,b):
    a,b=norm(a),norm(b)
    if not a or not b:
        return False
    return a==b or (min(len(a),len(b))>=6 and SequenceMatcher(None,a,b).ratio()>=.91)

def resolve(s,names):
    return next((n for n in names if similar(s,n)),s)

def active(line):
    # Opposite red and turquoise panels, with white lettering/weapon.
    im=line[2:-2,-345:-55]
    b,g,r=cv.split(im)
    red=(cv.subtract(r,g)>45)&(r>138)
    green=(cv.subtract(g,r)>31)&(g>126)&(b>90)
    return (red.mean()>.064 and green.mean()>.064 and
            cv.inRange(im,(181,187,189),(255,255,255)).mean()>3.5)

def personal_mark(line):
    # Live HUD highlights the local agent with a gold edge. The right edge means death.
    b,g,r=cv.split(line)
    gold=(r>165)&(g>156)&(b<154)&(cv.absdiff(r,g)<35)&(cv.subtract(g,b)>42)
    cols=np.where(gold.mean(0)>.73)[0]
    if len(cols)<4 or cols[-1]>line.shape[1]-170:return False
    x=int(np.median(cols))
    return x>5 and gold[0:3,x:x+36].mean()>.21 and gold[-3:,x:x+36].mean()>.21

def read_line(ocr,line,*,location=False):
    # Victim is right-aligned just before the 60 px portrait. Never match it as killer.
    w=line.shape[1]
    boxes=ocr.boxes(line,1.2)
    pieces=[]
    for x,y,r,b in boxes:
        if not (11<=(y+b)/2<=25 and 10<=b-y<=32 and r-x>=10 and r<w-45):
            continue
        txt,conf=ocr.recognize(line[max(0,y-1):min(34,b+1),x:r])
        if conf>=.57 and norm(txt):
            pieces.append((x,r,txt,conf))
    left=[p for p in pieces if p[1]<=w-142 and p[1]-p[0]>=17]
    right=[p for p in pieces if abs(w-66-p[1])<=18]
    best=max(left,key=lambda p:p[3]+min(.13,(p[1]-p[0])/400)) if left else None
    if location:
        return best[:2] if best else None
    return (best[2:] if best else ('',0)), (right[-1][2] if right else '')

def read_pov(ocr,patch):
    for x,y,r,b in ocr.boxes(patch):
        if x<=10 and b-y>=12 and r>=14:
            s,c=ocr.recognize(patch[max(0,y-2):b+2,x:r+2])
            if c>.65 and norm(s):
                return s,c
    return '',0

def read_score(ocr,patches):
    pair=[]
    for p in patches:
        text,conf=ocr.recognize(p)
        if not text.isdecimal() or int(text)>99 or conf<.62:
            return ''
        pair.append(str(int(text)))
    return '-'.join(pair)

def banner(ocr,patch):
    # Trigger on large, bright text. A banner alone cannot identify the killer.
    small=cv.resize(patch,None,fx=.5,fy=.5)
    bw=cv.inRange(small,(175,183,187),(255,255,255))
    count=sum(1 for c in cv.findContours(bw,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
              if 13<=cv.boundingRect(c)[3]<=54 and 2<=cv.boundingRect(c)[2]<=64)
    if count<2:
        return ''
    for x,y,r,b in ocr.boxes(patch):
        if b-y>=30:
            text,c=ocr.recognize(patch[y:b,x:r])
            if c>.6 and re.search(r'(^ACE$|五杀|四杀|三杀|双杀|王牌|一人团灭|五连绝世|[2-5]K$|QUADRA|TRIPLE|DOUBLE)',text.upper().strip()):
                return text
    return ''

class Tracker:
    def __init__(self,ocr,cfg,rate):
        self.ocr=ocr
        self.h=cfg['hud']
        self.names=cfg['names']
        self.fixed=cfg.get('fixed_player','')
        self.mode=cfg.get('input_mode','auto')
        self.rate=rate
        self.tracks=[]
        self.events=[]
        self.banners=[]
        self.history=deque(maxlen=rate*2+1)
        self.views=[]
        self.last_pov=None

    def frame(self,im,n):
        t=n/self.rate
        pov=crop(im,self.h['pov']).copy()
        scores=[crop(im,b).copy() for b in self.h['scores']]
        self.history.append((t,pov,scores))
        if n%self.rate==0:
            if self.mode!='live':
                sample=cv.inRange(pov[:,:60],(181,185,187),(255,255,255))
                if self.last_pov is None or cv.matchTemplate(sample,self.last_pov,cv.TM_CCORR_NORMED)[0,0]<.72:
                    self.last_pov=sample
                    if cv.countNonZero(sample)>80:
                        text,c=read_pov(self.ocr,pov)
                        if text and c>.85:
                            self.views.append((t,resolve(text,self.names)))
            s=banner(self.ocr,crop(im,self.h['banner']))
            if s and (not self.banners or t-self.banners[-1]['time']>5):
                self.banners.append(dict(time=t,text=s))
        x,y,r,height,step,rows=self.h['feed']
        self.tracks=[a for a in self.tracks if t-a['last']<=max(.75,1/self.rate)]
        for j in range(rows):
            top=y+step*j
            line=im[top:top+height,x:r]
            if not active(line):
                continue
            # Track victim portraits across feed scrolling. Match at most once per frame.
            stamp=cv.resize(line[3:-3,-54:-5],(24,14))
            ink=cv.resize(cv.inRange(line[6:-6,:-58],(194,198,197),(255,255,255)),(150,9))
            sims=[(float(cv.matchTemplate(stamp,a['stamp'],cv.TM_CCOEFF_NORMED)[0,0]),i)
                  for i,a in enumerate(self.tracks) if a['last']<t and
                  cv.matchTemplate(ink,a['ink'],cv.TM_CCORR_NORMED)[0,0]>.50]
            sim,idx=max(sims,default=(0,-1))
            if sim<.78:
                self.tracks.append(dict(first=t,last=t,stamp=stamp,ink=ink,attempts=0,done=False))
                continue
            a=self.tracks[idx]
            a['last']=t
            if a['done'] or a['attempts']>=4:
                continue
            a['attempts']+=1
            (killer,kc),victim=read_line(self.ocr,line)
            if not killer or (not victim and a['attempts']<3):
                continue
            marked=personal_mark(line)
            view,vc=read_pov(self.ocr,pov) if self.mode!='live' else ('',0)
            # An isolated name on the loading screen is not evidence of replay mode.
            live=self.mode=='live' or (self.mode=='auto' and not view and (marked or bool(self.fixed)))
            if live:
                view,vc=(resolve(self.fixed,self.names) or (killer if marked else ''),1)
            if not similar(view,killer) and not live:
                if a['attempts']<3:
                    continue
                if not view or (len(view)>=3 and norm(killer).startswith(norm(view))):
                    # Fallback for light backgrounds splitting the POV name.
                    for _,p,_ in list(self.history)[::2]:
                        v,c=read_pov(self.ocr,p)
                        if similar(v,killer):
                            view,vc=v,c
                            break
            who=resolve(killer,self.names)
            mine=similar(view,who)
            # Use the score immediately BEFORE the kill, including a round-winning kill.
            votes=[]
            if mine:
                for delta in (.25,.75,0,1.25):
                    _,_,patches=min(self.history,key=lambda p:abs(p[0]-a['first']+delta))
                    s=read_score(self.ocr,patches)
                    if s:
                        votes.append(s)
                    if votes and votes.count(votes[-1])>=2:
                        break
            score=Counter(votes).most_common(1)[0][0] if votes else ''
            if live and sum(cv.Laplacian(cv.cvtColor(p,cv.COLOR_BGR2GRAY),cv.CV_32F).std()>52 for p in scores)==2:
                score=''
            a['done']=True
            if any(abs(a['first']-e['time'])<1.25 and similar(who,e['killer']) and victim and
                   similar(victim,e['victim']) for e in self.events[-10:]):
                continue
            self.events.append(dict(time=a['first'],seen=t,row=j,killer=who,victim=victim,
                                    live=bool(live),marked=bool(marked),
                                    pov=resolve(view,self.names),mine=mine,score=score,
                                    confidence=round(min(kc,vc),3)))

def scan(rec,work,config,ocr):
    start=time.perf_counter()
    track=Tracker(ocr,config,rec['rate'])
    cap=cv.VideoCapture(str(work/'proxy'/rec['proxy']))
    n=0
    try:
        while True:
            if n%32==0:checkpoint()
            ok,im=cap.read()
            if not ok:
                break
            track.frame(im,n)
            n+=1
    finally:
        cap.release()
    if not n or abs(n/rec['rate']-rec['duration'])>1.1:
        raise ValueError(tr('代理解码不完整，请重新生成 ')+rec['source'])
    return dict(events=sorted(track.events,key=lambda e:e['time']),views=track.views,
                banners=track.banners,seconds=round(time.perf_counter()-start,3))

def detect_all(records,work,config,refresh=False):
    from hashlib import sha256
    import json
    from pathlib import Path
    signature=sha256(Path(__file__).read_bytes()+Path(__file__).with_name('ocr.py').read_bytes()+
                     json.dumps([config.get(k) for k in ('hud','names','fixed_player','fps','input_mode')]).encode()).hexdigest()
    reader=None
    folder=work/'detections'
    folder.mkdir(parents=True,exist_ok=True)
    results=[]
    for i,rec in enumerate(records):
        checkpoint()
        print(tr('识别视角与击杀栏   {}/{}   {}', i + 1, len(records), Path(rec['source']).name),flush=True)
        path=folder/(rec['key']+'.json')
        data=load(path) if path.exists() else {}
        if refresh or data.get('signature')!=signature:
            reader=reader or Reader()
            data=scan(rec,work,config,reader)
            data.update(signature=signature)
            save(path,data)
            print(tr('识别完成   {}/{}   用时 {} 秒', i + 1, len(records), data['seconds']),flush=True)
        results.append(data)
    return results
