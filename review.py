from localize import tr, english_flag, language
import csv, hashlib, html, json, math
from pathlib import Path
import cv2 as cv
import numpy as np
from detect import similar, norm
from combat import adaptive, rating
from media import load, save, ROOT, fingerprint, checkpoint

def tc(seconds):
    ms=round(seconds*1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'

FIGHT_GAP = 6.1

def same_view(last,e,views):
    from difflib import SequenceMatcher
    return similar(last['pov'],e['pov']) and not any(
        last['time']<t<e['time'] and not similar(last['pov'],v)
        and not norm(last['pov']).startswith(norm(v))
        and SequenceMatcher(None,norm(last['pov']),norm(v)).ratio()<.70
        for t,v in views)

def lead(event):
    return event.get('ability_time',event['time'])

def groups(data,minimum=3):
    batch=[]
    for e in data['events']:
        if not e['mine']:
            continue
        if batch:
            last=batch[-1]
            if (not same_view(last,e,data['views']) or
                last['score']!=e['score'] or e['time']-batch[0]['time']>160 or
                not e['score']):
                if len(batch)>=minimum:
                    yield batch
                batch=[]
        batch.append(e)
    if len(batch)>=minimum:
        yield batch

def frame_at(cap,t,rate):
    cap.set(cv.CAP_PROP_POS_FRAMES,round(t*rate))
    ok,im=cap.read()
    if not ok:
        raise RuntimeError(tr('无法解码代理帧 {}', tc(t)))
    return im

def jpeg(path,im):
    ok,blob=cv.imencode('.jpg',im,[cv.IMWRITE_JPEG_QUALITY,93])
    if not ok:
        raise RuntimeError(tr('无法生成缩略图'))
    path.write_bytes(blob.tobytes())

def contact(work,row,hud):
    cap=cv.VideoCapture(str(work/'proxy'/row['proxy']))
    strips=[]
    x,y,r,h,d,_=hud['feed']
    try:
        for i,e in enumerate(row['events']):
            im=frame_at(cap,e['seen'],row['rate'])
            if not i:
                jpeg(work/row['thumbnail'],cv.resize(im,(640,360),interpolation=cv.INTER_AREA))
            top=y+e['row']*d
            a,b,c,f=hud['pov']
            left=im[b:f,a:c]
            right=im[top:top+h,x:r]
            if e.get('live'):
                left=im[top:top+h,x:x+(c-a)]
                f=b+h
            strip=np.zeros((max(h,f-b)+12,152+left.shape[1]+right.shape[1]+24,3),np.uint8)
            cv.putText(strip,tc(e['time']),(5,31),cv.FONT_HERSHEY_SIMPLEX,.54,(218,224,230),1,cv.LINE_AA)
            strip[5:5+f-b,152:152+c-a]=left
            strip[5:5+h,-r+x-8:-8]=right
            strips.append(strip)
        jpeg(work/row['evidence'],np.vstack(strips))
    finally:
        cap.release()

def ability_icon(line,mask):
    if mask is None or any(a<b for a,b in zip(line.shape,mask.shape)):return False
    gray=cv.subtract(cv.cvtColor(line,cv.COLOR_BGR2GRAY),155)
    return cv.minMaxLoc(cv.matchTemplate(gray,mask,cv.TM_CCOEFF_NORMED))[1]>.76

def coalesce(batch,rec,work,hud):
    # HUD rows can remain visible after a flash or disappear during scrolling.
    # Keep a simultaneous second row for the same victim after a resurrection.
    kept=[]
    x,y,r,h,d,rows=hud['feed']
    for event in batch:
        from difflib import SequenceMatcher
        dup=next((a for a in kept if event['time']-a['time']<5.2 and
                  (similar(event['victim'],a['victim']) or
                   SequenceMatcher(None,norm(event['victim']),norm(a['victim'])).ratio()>=.80
                   and bool(event['victim']))),None)
        if dup is not None:
            from detect import active, read_line, Reader
            cap=cv.VideoCapture(str(work/'proxy'/rec['proxy']))
            try:
                im=frame_at(cap,event['seen'],rec['rate'])
            finally:
                cap.release()
            top=y+d*event['row']
            portrait=im[top+3:top+h-3,r-54:r-5]
            matches=[]
            template=ROOT/'models'/'ability.npy'
            mask=np.load(template,allow_pickle=False) if template.exists() else None
            for j in range(rows):
                line=im[y+d*j:y+d*j+h,x:r]
                if active(line) and not ability_icon(line,mask) and cv.matchTemplate(line[3:-3,-54:-5],portrait,cv.TM_CCOEFF_NORMED)[0,0]>.83:
                    matches.append(j)
            if len(matches)<2:
                continue
            reader=Reader()
            names=[j for j in matches if similar(read_line(reader,im[y+d*j:y+d*j+h,x:r])[0][0],event['killer'])]
            if len(names)<2:
                continue
            event=dict(event,row=max(names),repeat_confirmed=True)
        kept.append(event)
    return kept

def lingering_row(cap,previous,current,old,line,rec,hud,views):
    """Require uninterrupted visual evidence across a round-score update."""
    if (not previous['score'] or not current['score'] or previous['row']!=current['row']
            or not similar(previous['victim'],current['victim'])
            or not same_view(previous,current,views)):return False
    x,y,r,h,d,_=hud['feed']
    top=y+d*current['row']
    # The left side contains transparent background that changes as the player turns.
    def matches(patch):
        return (cv.matchTemplate(patch[3:-3,-345:],old[3:-3,-345:],cv.TM_CCOEFF_NORMED)[0,0]>.86
                and cv.matchTemplate(patch[3:-3,-54:],old[3:-3,-54:],cv.TM_CCOEFF_NORMED)[0,0]>.85)
    if not matches(line):return False
    rate=rec['rate']
    for n in range(round(previous['seen']*rate)+1,round(current['seen']*rate)):
        im=frame_at(cap,n/rate,rate)
        if not matches(im[top:top+h,x:r]):return False
    return True

def reconcile(data,rec,work,hud):
    """A round-winning feed row can arrive one sample after the score changes."""
    x,y,r,h,d,n=hud['feed']
    template=ROOT/'models'/'ability.npy'
    mask=np.load(template,allow_pickle=False) if template.exists() else None
    cap=None
    events=[]
    previous=None
    ability=None
    lingering=[]
    try:
        for e in data['events']:
            if not e['mine']:
                events.append(e)
                continue
            if cap is None: cap=cv.VideoCapture(str(work/'proxy'/rec['proxy']))
            im=frame_at(cap,e['seen'],rec['rate'])
            top=y+d*e['row']
            line=im[top:top+h,x:r]
            if ability_icon(line,mask):
                # A late ultimate can also finish a fight with no subsequent kill.
                ability=e
                if (previous and e['score'] and e['score']==previous['score']
                        and 0<e['time']-previous['time']<=3 and same_view(previous,e,data['views'])):
                    previous['ability_after']=e['seen']
                continue
            e=dict(e)
            if previous and similar(e['pov'],previous['pov']) and e['score']!=previous['score'] and e['time']-previous['time']<4:
                if lingering_row(cap,previous,e,old,line,rec,hud,data['views']):
                    lingering.append(dict(time=e['time'],original=previous['time']))
                    continue
                # Require a matching portrait AND previous weapon/name still on screen.
                for j in range(e['row']):
                    patch=im[y+d*j:y+d*j+h,x:r]
                    if cv.matchTemplate(patch,old,cv.TM_CCOEFF_NORMED)[0,0]>.78:
                        e=dict(e,raw_score=e['score'],score=previous['score'])
                        break
            if (ability and e['score'] and e['score']==ability['score']
                    and 0<e['time']-ability['time']<=FIGHT_GAP
                    and same_view(ability,e,data['views'])):
                e=dict(e,ability_time=ability['time'])
            ability=None
            previous=e
            old=line.copy()
            events.append(e)
    finally:
        if cap is not None: cap.release()
    return dict(data,events=events,lingering=lingering)

def build(records,results,work,cfg):
    rows=[]
    leads=[]
    (work/'thumbs').mkdir(exist_ok=True)
    excluded=[]
    diagnostics=[]
    for rec,data in zip(records,results,strict=True):
        checkpoint()
        print(tr('整理候选和缩略图  ')+Path(rec['source']).name,flush=True)
        data=reconcile(data,rec,work,cfg['hud'])
        diagnostics.append(dict(key=rec['key'],audio=data.get('audio_status','unavailable'),
                                rechecks=data.get('rechecks',[]),lingering=data['lingering']))
        scored=[(e['time'],e['score']) for e in data['events'] if e['mine'] and e['score']]
        if any(len({s for t,s in scored if start<=t<start+60})>=4 for start,_ in scored):
            excluded.append(dict(source=rec['source'],reason='60 秒内出现至少四组比分，疑似跳剪或快进',events=data['events']))
            continue
        batches=[coalesce(b,rec,work,cfg['hud']) for b in groups(data,1)]
        for b in data['banners']:
            leads.append(dict(source=rec['source'],**b))
        for k,batch in enumerate(batches):
            checkpoint()
            first,last=batch[0]['time'],batch[-1]['time']
            ident='K'+hashlib.sha256(f"{rec['key']}|{first}|{last}|{batch[0]['pov']}".encode()).hexdigest()[:6].upper()
            count=len(batch)
            score=batch[0]['score']
            flags=[]
            victims=[norm(e['victim']) for e in batch]
            if not score: flags.append('无可靠回合比分，仅逐杀')
            if batch[0].get('live'):flags.append('实录 · '+('本人金边' if batch[0].get('marked') else '固定玩家'))
            if first<.5: flags.append('开头可能缺失')
            if rec['duration']-last<.9: flags.append('结尾较短')
            if '' in victims: flags.append('被击杀者文字不清')
            if len(set(victims))<count: flags.append('有重复名字，核对复活或重播')
            if any(e.get('repeat_confirmed') for e in batch):flags.append('同时出现两条同名击杀，请核对复活')
            if any(e.get('recovered') for e in batch):flags.append('二次识别补回，请核对击杀栏')
            if count>5: flags.append('超过五杀，核对回放')
            if len(set(e['score'] for e in data['events'] if e['mine']))>=4 and rec['duration']<300:
                flags.append('疑似已有剪辑，检查跳切')
            for prior in rows:
                if prior['key']==rec['key'] or prior['score']!=score or prior['player']!=batch[0]['pov']:
                    continue
                common=set(victims)&{norm(e['victim']) for e in prior['events']}-{''}
                if len(common)>=2:
                    flags.append('疑似重复 '+prior['id'])
                    prior['flags'].append('疑似重复 '+ident)
                    if len(common)>=min(count,prior['kills'])-1 and count!=prior['kills']:
                        short,other=(flags,prior['id']) if count<prior['kills'] else (prior['flags'],ident)
                        short.append('疑似不完整，优先核对 '+other)
                    break
            conf=min(e['confidence'] for e in batch)
            left=max(0, (batches[k-1][-1]['seen']+lead(batch[0]))/2 if k else 0)
            right=min(rec['duration'],(batch[-1]['seen']+lead(batches[k+1][0]))/2 if k+1<len(batches) else rec['duration'])
            row=dict(id=ident,source=rec['source'],key=rec['key'],proxy=rec['proxy'],rate=rec['rate'],live=bool(batch[0].get('live')),
                     player=batch[0]['pov'],score=score,kills=count,ace=count==5,
                     first=first,last=last,first_tc=tc(first),last_tc=tc(last),duration=rec['duration'],
                     limits=[left,right],events=batch,flags=flags,confidence=round(conf*(.7 if not score else 1),3),
                     selected=False,thumbnail=f'thumbs/{ident}.jpg',evidence=f'thumbs/{ident}-feed.jpg')
            row.update(rating(batch))
            row['classic_cuts']=windows(row,'classic',cfg['styles']['clean'])
            row['cuts']=adaptive(row,data['trace']) if data.get('trace') else row['classic_cuts']
            contact(work,row,cfg['hud'])
            rows.append(row)
    for r in rows:
        r['banners']=[b['text'] for b in leads if b['source']==r['source'] and r['last']-1<=b['time']<=r['last']+20
                      and not any(q['source']==r['source'] and r['last']<q['first']<=b['time'] for q in rows)]
        if r['score'] and r['kills']<5 and any(
                any(key in text.upper() for key in ('王牌','ACE','五杀','一人团灭','五连绝世'))
                for text in r['banners']):
            r['flags'].append('出现 ACE 横幅，击杀数不足五次，请核对视角和击杀栏')
        r['eligible']=bool(r['first']>0 and not any('疑似不完整' in s for s in r['flags']))
        r['multi']=bool(r['score'] and r['kills']>=3)
    save(work/'diagnostics.json',diagnostics)
    save(work/'quarantine.json',excluded)
    save(work/'banner_leads.json',leads)
    return rows

def windows(r,cut,p):
    """Keep short fights together. Long pauses get separate lead-in and tail handles."""
    if cut=='smart' and r.get('cuts'):return r['cuts']
    if cut=='classic' and r.get('classic_cuts'):return r['classic_cuts']
    left,right=r['limits']
    events=r['events']
    if cut=='continuous':
        tail=events[-1].get('ability_after',0)
        return [[max(left,lead(events[0])-p['pre']),min(right,max(r['last']+p['post'],
                 events[-1]['seen']+.25,tail+1.25 if tail else 0))]]
    clusters=[]
    for e in events:
        if not clusters or lead(e)-clusters[-1][-1]['time']>FIGHT_GAP:
            clusters.append([])
        clusters[-1].append(e)
    cuts=[]
    for i,g in enumerate(clusters):
        pre=2.5 if i==0 else 1.9
        post=2.0 if i==len(clusters)-1 else 1.45
        start=max(left,lead(g[0])-min(pre,p['pre']))
        end=min(right,max(g[-1]['time']+min(post,p['post']),g[-1]['seen']+.55))
        if cuts and start-cuts[-1][1]<.75:
            cuts[-1][1]=end
        else:cuts.append([start,end])
    return cuts

def timeline(rows,style,cfg):
    quality=cfg.get('quality','standard')
    p=dict(cfg['styles'][style])
    preset=cfg.get('qualities',{}).get(quality,{})
    p.update(preset)
    if style=='vertical' and p['width']>p['height']:p['width'],p['height']=p['height'],p['width']
    mode=cfg.get('mode','multi')
    cut=cfg.get('cut','smart') if style!='recap' else 'continuous'
    segments=[]
    for r in rows:
        if not r['selected']: continue
        if mode=='multi' and (r['kills']<3 or not r['score']):raise ValueError(tr('多杀版仅接受同回合至少三杀 ')+r['id'])
        for start,end in windows(r,cut,cfg['styles']['clean'] if cut!='continuous' else p):
            segments.append(dict(id=r['id'],source=r['source'],player=r['player'],kills=r['kills'],ace=r['ace'],start=start,end=end))
    return dict(version=2,mode=mode,quality=quality,cut=cut,style=style,settings=p,segments=segments)

def revision(rows):
    raw=json.dumps([{k:v for k,v in r.items() if k not in ('selected','model')} for r in rows],sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()

def publish(work,rows):
    save(work/'candidates.json',rows)
    columns='id source player score first_tc last_tc kills ace confidence live multi eligible selected flags thumbnail evidence highlight headshots fast_kills min_hp solo_vs'.split()
    with (work/'candidates.csv').open('w',newline='',encoding='utf-8-sig') as f:
        out=csv.DictWriter(f,columns,extrasaction='ignore')
        out.writeheader()
        for r in rows:
            item=dict(r,flags=' / '.join(r['flags']),live=r.get('live',False),multi=r.get('multi',r['kills']>=3 and bool(r['score'])))
            for k in columns:
                if isinstance(item.get(k),str) and item[k].startswith(('=', '+','-','@')):
                    item[k]="'"+item[k]
            out.writerow(item)
    cards=[]
    for r in rows:
        esc=html.escape
        label='ACE · 5K' if r['ace'] else str(r['kills'])+'K'
        name=esc(Path(r['source']).name)
        link=esc(Path(r['source']).as_uri())
        start=max(r.get('limits',[0])[0],lead(r['events'][0])-3 if r.get('events') else r['first']-3)
        end=min(r['duration'],r['last']+2.5)
        if r.get('cuts'):
            start=min(start,r['cuts'][0][0])
            end=max(end,r['cuts'][-1][1])
        grade=f" · {r['highlight']}/100" if 'highlight' in r else ''
        banners=r.get('banners',[])
        flags=esc('　'.join(r['flags']+banners))
        english=esc('　'.join([english_flag(flag) for flag in r['flags']]+banners))
        cards.append(f"""<article data-multi="{int(r.get('multi',r['kills']>=3 and bool(r['score'])))}" data-n="{r['kills']}"><div class="meta"><label><input type=checkbox value="{r['id']}" {'checked' if r['selected'] else ''} {'' if r.get('eligible',True) else 'disabled'}> {r['id']}　<strong>{label}{grade}</strong>　{esc(r['player'])}</label>
        <span>{esc(r['score'])}　{r['first_tc']} – {r['last_tc']}　OCR {r['confidence']:.0%}</span></div>
        <div class="row"><video controls preload="none" poster="{r['thumbnail']}" src="{link}#t={start},{end}"></video>
        <div><img loading="lazy" src="{r['evidence']}" alt="时间 / 视角名 / 击杀行"><p class="warn" data-en="{english}">{flags}</p>
        <a href="{link}#t={start},{end}" target="_blank" rel="noopener">{name} ↗</a>
        <p>{esc(str(r.get('model','')))}</p></div></div></article>""")
    page=(ROOT/'review.html').read_text(encoding='utf8').replace('@@LANG@@',language()).replace('@@REV@@',revision(rows)).replace('@@CARDS@@','\n'.join(cards))
    (work/'index.html').write_text(page,encoding='utf8')

def approve(work,cfg,chosen,style,expected=None):
    rows=load(work/'candidates.json')
    rev=revision(rows)
    if expected is not None and rev!=expected:
        raise ValueError(tr('审核清单已变化，请重新勾选'))
    if not chosen or len(set(chosen))!=len(chosen) or set(chosen)-{r['id'] for r in rows}:
        raise ValueError(tr('请明确指定一个或多个有效且不重复的候选 ID'))
    for r in rows:
        r['selected']=r['id'] in chosen
    selected=sorted([r for r in rows if r['selected']],key=lambda r:chosen.index(r['id']))
    plan=timeline(selected,style,cfg)
    validate(rows,plan,chosen)
    save(work/'timeline.json',plan)
    save(work/('timeline.'+plan['mode']+'.json'),plan)
    save(work/('selection.'+plan['mode']+'.json'),dict(revision=rev,ids=chosen,mode=plan['mode']))
    publish(work,rows)
    save(work/'approved.json',dict(revision=rev,ids=chosen,mode=plan['mode']))

def validate(rows,plan,allowed):
    lookup={r['id']:r for r in rows if r['selected'] and r['id'] in allowed}
    seen=set()
    ranges={}
    mode=plan.get('mode','legacy')
    if mode not in ('multi','every','legacy'):raise ValueError(tr('无效剪辑模式'))
    for s in plan['segments']:
        r=lookup.get(s['id'])
        if not r:
            raise ValueError(tr('时间轴包含未批准或重复的片段'))
        seen.add(s['id'])
        if not r.get('eligible',True):
            raise ValueError(s['id']+tr(' 证据不完整，请改选完整录像'))
        if any('疑似重复 '+i in r['flags'] for i in seen):
            raise ValueError(s['id']+tr(' 与已选片段疑似重复，请只选一条'))
        if any(s[k]!=r[k] for k in ('source','kills','ace','player')) or len(r['events'])!=r['kills'] or s['kills']<{'multi':3,'legacy':2,'every':1}[mode]:
            raise ValueError(tr('原片或击杀证据与清单不符'))
        if not all(e['mine'] and e['score']==r['score'] and similar(e['pov'],r['player']) for e in r['events']):
            raise ValueError(tr('同人同回合证据不一致'))
        if (not r['score'] and mode!='every') or r['first']==0:
            raise ValueError(s['id']+tr(' 缺少比分或首杀前画面，不能导出'))
        spans=ranges.setdefault(s['id'],[])
        if not (0<=s['start']<s['end']<=r['duration']) or (spans and spans[-1][1]>s['start']):
            raise ValueError(tr('片段越界或重叠 ')+s['id'])
        spans.append((s['start'],s['end']))
        if not any(s['start']<=e['time'] and s['end']>=e['seen'] for e in r['events']):
            raise ValueError(tr('片段缺少完整击杀'))
        if fingerprint(Path(s['source']))!=r['key']:
            raise ValueError(tr('原片已更改，请重新扫描'))
    for ident,spans in ranges.items():
        for e in lookup[ident]['events']:
            if e.get('ability_time') is not None and not any(
                    lo<=max(lookup[ident]['limits'][0],lead(e)-.45) and hi>=e['seen'] for lo,hi in spans):
                raise ValueError(tr('剪切点截断或遗漏击杀 ')+ident)
            if not any(lo<=max(0,e['time']-.45) and hi>=e['seen'] for lo,hi in spans):
                raise ValueError(tr('剪切点截断或遗漏击杀 ')+ident)
    if not seen:
        raise ValueError(tr('未选择任何片段'))
