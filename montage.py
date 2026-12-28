"""Offline montage. Rebuild each preview from reviewed evidence, never trust edit times from disk."""
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from localize import tr
from media import checkpoint, fingerprint, load, run, save
from review import lead, revision, timeline, validate
from render import encode, _finish, preview_join
from rhythm import (speed_windows, mapping, offset, resample_peaks, motion_edits,
                    energy_profile, music_cue, sections, recurring_sections)


def accents(path, seconds, profile=False):
    """Pick local attacks in 10 ms steps. Quiet music has no forced beat grid."""
    raw = run('ffmpeg', '-i', path, '-t', seconds, '-map', '0:a:0', '-ac', 1,
              '-ar', 12000, '-f', 'f32le', '-')
    x = np.frombuffer(raw, dtype='<f4')
    if x.size < 6000:
        raise ValueError(tr('配乐太短，请选择至少半秒的音频'))
    windows = np.lib.stride_tricks.sliding_window_view(x, 480)[::120]
    taper = np.hanning(480).astype('float32')
    flux = np.zeros(len(windows))
    for i in range(1, len(windows), 1800):
        checkpoint()
        mag = np.abs(np.fft.rfft(windows[i-1:i+1800]*taper))
        delta = np.diff(np.log1p(4*mag), axis=0)
        flux[i:i+len(delta)] = np.maximum(delta, 0).mean(axis=1)
    floor = np.convolve(flux, np.ones(41)/41, mode='same')
    candidates = np.where((flux > 1.45*floor+.008) &
                          (flux >= np.roll(flux, 1)) & (flux > np.roll(flux, -1)))[0]
    hits = []
    for i in candidates:
        if hits and i-hits[-1] < 18:
            if flux[i] > flux[hits[-1]]:
                hits[-1] = i
        else:
            hits.append(i)
    norm = max(float(np.percentile(flux[hits], 90)), .01) if hits else 1
    result=[((int(i)+2)/100, min(1., float(flux[i])/norm)) for i in hits]
    if profile:
        power=energy_profile(x,result)
        return result,len(x)/12000,power,recurring_sections(x,power)
    return result, len(x)/12000


def arrange(rows):
    # End with the strongest round, open with the runner-up. Never split a POV group.
    seq = sorted(rows, key=lambda r: (r.get('highlight') or 0, r['kills'], r.get('headshots', 0)))
    if len(seq) > 2:
        seq.insert(0, seq.pop(-2))
    return seq


def edit_segments(originals, plan, opts):
    """Derive a new selection from immutable evidence. Cuts never grant new kills."""
    omitted = opts.get('omit') or {}
    trims = opts.get('bounds') or {}
    kept, pieces = {}, []
    for ident, row in originals.items():
        events = row['events']
        skip = set(omitted.get(ident, []))
        if not skip.issubset(range(len(events))) or len(skip) == len(events):
            raise ValueError(tr('请保留至少一次击杀，或移出整个回合'))
        remaining = [e for j,e in enumerate(events) if j not in skip]
        kept[ident] = dict(row,events=remaining,kills=len(remaining),
                           ace=row['ace'] and not skip,first=remaining[0]['time'],last=remaining[-1]['time'])
        if plan['mode']=='multi' and len(remaining)<3:
            raise ValueError(tr('多杀版每回合至少三杀，请切到逐杀再删减'))
    for s in plan['segments']:
        ident = s['id']
        r = originals[ident]
        events = r['events']
        skip = set(omitted.get(ident, []))
        groups = []
        for j,e in enumerate(events):
            if j in skip or not s['start'] <= e['time'] <= s['end']:
                continue
            if not groups or groups[-1][-1]+1 != j:
                groups.append([])
            groups[-1].append(j)
        for group in groups:
            a,b = group[0],group[-1]
            key = ident + '-' + str(a)
            left,right = r['limits']
            start,end = s['start'],s['end']
            if a:
                prev = events[a-1]
                left = max(left,prev['seen']+.10,prev.get('ability_after') or 0)
                if a-1 in skip:
                    start = max(start,left,lead(events[a])-2.5)
            if b+1<len(events):
                right = min(right,lead(events[b+1])-.45)
                if b+1 in skip:
                    end = min(end,right,max(events[b]['time']+1.8,events[b]['seen']+.35,events[b].get('ability_after') or 0))
            if key in trims:
                pair = trims[key]
                if not isinstance(pair,list) or len(pair)!=2 or not all(type(v) in (int,float) and math.isfinite(v) for v in pair):
                    raise ValueError(tr('无效参数'))
                start,end = pair
            floor = min(lead(events[j]) for j in group)
            ceil = max(max(events[j]['seen'],events[j].get('ability_after') or 0) for j in group)
            min_end = min(r['limits'][1],ceil+.08)
            max_start = max(r['limits'][0],floor-.45)
            if not (left-1e-6<=start<=max_start+1e-6 and min_end-1e-6<=end<=right+1e-6):
                raise ValueError(tr('剪切点会截断交火，或相邻击杀太近，无法安全分开'))
            part = dict(s,start=start,end=end,kills=kept[ident]['kills'],ace=kept[ident]['ace'],
                        token=key,indices=group,marks=[events[j]['time'] for j in group],
                        left=left,right=right,max_start=max_start,min_end=min_end)
            if pieces and pieces[-1]['id']==ident:
                prev = pieces[-1]
                part['left'] = max(part['left'],prev['end'])
                prev['right'] = min(prev['right'],start)
            pieces.append(part)
    plan['segments'] = pieces
    return kept


def layout(work,cfg):
    """Cache 40 peak values per second, only for selected windows and the chosen stream."""
    plan = build(work,cfg)
    cache = work/'waves'
    cache.mkdir(exist_ok=True)
    track = plan['audio_track']
    for s in plan['segments']:
        checkpoint()
        t = math.floor(s['start']*40)
        stop = math.ceil(s['end']*40)
        path = cache/f"{fingerprint(Path(s['source']))}-{track}-{t}-{stop}.json"
        if not path.is_file():
            samples = run('ffmpeg','-ss',t/40,'-i',s['source'],'-t',(stop-t)/40,
                          '-map',f'0:a:{track}','-ac',1,'-ar',4000,'-f','s16le','-')
            pcm = np.frombuffer(samples,dtype='<i2').astype('float32')
            pcm = np.pad(pcm[:(stop-t)*100],(0,max(0,(stop-t)*100-len(pcm))))
            peaks = np.abs(pcm.reshape(-1,100)).max(axis=1)
            save(path,np.rint(255*np.sqrt(peaks/32768)).astype(int).tolist())
        s['wave'] = resample_peaks(load(path),s,plan['settings']['fps'],t/40)
    save(work/'montage.layout.json',plan)


def compose(rows, opts, cfg, hits, traces=None):
    speed=opts.get('speed') or 'normal'
    if speed not in ('normal','finish','adaptive') or opts.get('mix') not in (None,'plain','align','duck','both'):
        raise ValueError(tr('无效参数'))
    ids = opts['ids']
    chosen = {r['id']: dict(r, selected=True) for r in rows if r['id'] in ids}
    if not ids or len(chosen) != len(ids):
        raise ValueError(tr('请明确指定一个或多个有效且不重复的候选 ID'))
    if (opts['mode'] not in ('every','multi') or opts['effect'] not in ('auto','blur','dip','cut','motion')
            or opts['quality'] not in ('compact','standard','high') or opts['style'] not in ('clean','vertical')
            or opts['cut'] not in ('smart','continuous') or opts['level'] not in (12,25,45)):
        raise ValueError(tr('无效参数'))
    ordered = [chosen[i] for i in ids]
    if opts.get('auto'):
        ordered = arrange(ordered)
    # Validate duplicates in the original candidate order even when the editor reorders them.
    selected = list(chosen.values())
    if any('疑似重复 '+ident in r['flags'] for r in selected for ident in ids):
        raise ValueError(tr('时间轴包含未批准或重复的片段'))
    plan = timeline(ordered, opts['style'], dict(cfg, **{k:opts[k] for k in ('quality','mode','cut')}))
    originals=chosen
    chosen = edit_segments(originals,plan,opts)
    slip=.52
    if opts.get('reference') is not None or opts.get('recipe') is not None:
        from reference import pace_shots,BEAT_WINDOWS
        pace_shots(plan,originals,opts)
        recipe=opts.get('recipe') or opts.get('reference')
        if recipe['version']==2 and recipe['beat']>=0:slip=BEAT_WINDOWS[recipe['beat']]
    selected = list(chosen.values())
    settings = plan['settings']
    settings['label'] = False
    fps = settings['fps']
    cursor = 0
    segments = plan['segments']
    for i, s in enumerate(segments):
        r = chosen[s['id']]
        events = [e for e in r['events'] if s['start'] <= e['time'] <= s['end']]
        if not events:
            raise ValueError(tr('片段缺少完整击杀'))
        first = min(lead(e) for e in events)
        tail = max(max(e['seen'], e.get('ability_after') or 0) for e in events)
        # Keep adjacent shots disjoint. Slip only this shot's head, leave the tail intact.
        left = max(s['left'], s['start']-slip)
        if i and segments[i-1]['id'] == s['id']:
            left = max(left, segments[i-1]['end'])
        right = min(first-1.2, s['start']+slip)
        if 'reference_headroom' in s:
            right=min(right,s['reference_headroom'])
        anchor = events[-1]['time']
        now = cursor/fps
        ranges=speed_windows(s,r,events,speed,traces or {},opts.get('rates'))
        parts=mapping(s['start'],s['end'],ranges)
        base=now+offset(parts,anchor)
        if ranges:right=min(right,ranges[0][0]-.1)
        choices = [(strength - abs(t-base)*1.2, t) for t, strength in hits
                   if left <= s['start']+base-t <= right and slip>0 and abs(t-base) <= slip]
        if choices and s['token'] not in (opts.get('bounds') or {}):
            beat=max(choices)[1]
            s['start']=round(s['start']+base-beat,6)
            parts=mapping(s['start'],s['end'],ranges)
            s['accent']=beat
        s['map']=parts
        s['markers']=[round(offset(parts,t),6) for t in s['marks']]
        n=math.floor(parts[-1][3]*fps+1e-6)
        if n < 2:
            raise ValueError(tr('片段长度不足'))
        s.update(at=round(now,6), frames=n, impact=round(now+offset(parts,anchor),6),
                 in_room=first-s['start']-.55, out_room=n/fps-offset(parts,tail)-.35,
                 fx_in='cut', fx_out='cut')
        cursor += n
    for i in range(1,len(segments)):
        a,b = segments[i-1:i+1]
        if min(a['out_room'], b['in_room']) < .18:
            continue
        kind = (opts.get('joins') or {}).get(a['token'],opts['effect'])
        if kind not in ('auto','blur','dip','cut','motion'):raise ValueError(tr('无效参数'))
        if kind == 'auto':
            kind = 'cut' if a['id']==b['id'] else ('dip' if i%3==0 else 'blur')
        a['fx_out'] = b['fx_in'] = kind
    for s in segments:
        del s['in_room'], s['out_room']
    for prev,nxt in zip(segments,segments[1:]):
        if prev['id']==nxt['id']:
            prev['right'] = min(prev['right'],nxt['start'])
    validate(selected, plan, ids)
    plan.update(engine=16,duration=cursor/fps, revision=revision(rows), options=opts, audio_track=cfg['audio_track'])
    return plan


def load_traces(work,rows,opts):
    traces={}
    if opts.get('speed')=='adaptive':
        for row in rows:
            if row['id'] not in opts['ids'] or row['key'] in traces:continue
            path=work/'detections'/(Path(row['key']).name+'.json')
            if path.is_file():
                traces[row['key']]=load(path).get('trace',[])
    return traces


def build(work, cfg, opts=None):
    if opts is None:opts = load(work/'montage.request.json')
    rows = load(work/'candidates.json')
    traces=load_traces(work,rows,opts)
    plan = compose(rows, opts, cfg, [],traces)
    if opts.get('music'):
        path = Path(opts['music'])
        if not path.is_absolute() or not path.is_file() or path.suffix.lower() not in ('.mp3','.wav','.flac','.m4a','.ogg','.aac'):
            raise ValueError(tr('请选择本机音频文件'))
        key = fingerprint(path)
        limit=math.ceil(plan['duration']+len(plan['segments'])*.52+1)
        align=opts.get('mix') in ('align','both')
        limit=max(limit,300) if align else limit
        stats=work/f'music-v3-{key}-{limit}.json'
        if stats.is_file():
            hits,duration,energy,patterns=load(stats)
        else:
            hits,duration,energy,patterns=accents(path,limit,True)
            save(stats,[hits,duration,energy,patterns])
        cue=music_cue(energy,duration,plan,rows) if align else 0.
        hits=[(round(t-cue,6),value) for t,value in hits if t>=cue]
        plan=compose(rows,opts,cfg,hits,traces)
        energy=energy[round(cue*4):round(cue*4)+math.ceil(plan['duration']*4)]
        plan.update(music_key=key,music_seconds=min(duration-cue,plan['duration']),
                    cue=cue,energy=energy,sections=sections(energy,patterns,cue),
                    accents=sum(t<plan['duration'] for t,_ in hits))
    if any(s['fx_out']=='motion' for s in plan['segments']):motion_edits(work,plan,rows)
    return plan


def produce(plan, output, cfg, preview, cache=None):
    if output.exists() or output.suffix.lower() != '.mp4':
        raise ValueError(tr('请指定尚不存在的 .mp4 输出路径'))
    output.parent.mkdir(parents=True, exist_ok=True)
    settings = dict(plan['settings'])
    if preview:
        w,h = (504,896) if plan['style']=='vertical' else (896,504)
        settings.update(width=w, height=h, cq=26)
    with TemporaryDirectory(dir=output.parent, prefix='valcut-mix-') as tmp:
        movie = Path(tmp)/'game.mov'
        cfg=dict(cfg,retime=True)
        if preview and cache is not None:
            preview_join(dict(plan,settings=settings),movie,cfg,cache)
        else:
            encode(dict(plan, settings=settings), movie, cfg, intermediate=True)
        checkpoint()
        target = Path(tmp)/'mix.mp4'
        args = ['-n','-i',movie]
        opts = plan['options']
        if opts.get('music'):
            d = plan['music_seconds']
            fade = min(1., d/3)
            # Game audio determines the clock. End short songs once, without looping them.
            mix = (f"[1:a:0]aresample=48000,aformat=channel_layouts=stereo,atrim=duration={d},"
                   f"asetpts=PTS-STARTPTS,volume={opts['level']/100},afade=t=in:d=0.15,"
                   f"afade=t=out:st={d-fade}:d={fade}[music];"
                   )
            if opts.get('mix') in ('duck','both'):
                # The original stereo game bus stays at unity. Its transients control only the music.
                mix+=("[0:a]asplit=2[game][key];"
                      "[music][key]sidechaincompress=threshold=0.045:ratio=5:attack=8:release=320:"
                      "detection=peak:link=maximum[bed];[game][bed]")
            else:
                mix+="[0:a][music]"
            mix+=("amix=inputs=2:duration=first:normalize=0,"
                  "alimiter=limit=0.97:level=0:latency=1[a]")
            args += ['-ss',plan.get('cue',0),'-i',opts['music'],'-filter_complex',mix,'-map','0:v','-map','[a]']
        else:
            args += ['-map','0:v','-map','0:a']
        run('ffmpeg', *args, '-c:v','copy','-c:a','aac','-b:a','256k','-movflags','+faststart',target)
        _finish(target,output,plan['duration'])


def clear_preview_cache(work):
    """Remove only intact generated preview pairs in this project's own cache."""
    import re
    folder=work/'preview-cache'
    if not folder.is_dir() or folder.resolve()!=work.resolve()/'preview-cache':
        return
    for file in folder.glob('*.mov'):
        checkpoint()
        if not re.fullmatch('[a-f0-9]{64}[.]mov',file.name):continue
        marker=file.with_suffix('.json')
        if file.is_symlink() or marker.is_symlink() or not marker.is_file():continue
        try:
            if load(marker)!=fingerprint(file):continue
        except (OSError,ValueError):
            continue
        file.unlink()
        marker.unlink()


def montage(work, cfg, output=None):
    draft = work/'montage.timeline.json'
    plan = build(work, cfg)
    preview = work/'montage.preview.mp4'
    if preview.is_file() and draft.is_file():
        try:
            matching = load(draft) == dict(plan, preview_key=fingerprint(preview))
        except (ValueError, OSError):
            matching = False
        if matching and output is None:
            return
    else:
        matching = False
    if output is None:
        with TemporaryDirectory(dir=work,prefix='montage-') as tmp:
            target = Path(tmp)/'preview.mp4'
            produce(plan, target, cfg, True, work/'preview-cache')
            checkpoint()
            target.replace(preview)
        plan['preview_key'] = fingerprint(preview)
        save(draft,plan)
    else:
        if not matching:
            raise ValueError(tr('剪辑已变化，请重新生成预览'))
        produce(plan, output, cfg, False)
        save(work/'montage.approved.json',dict(output=str(output),plan=plan))
