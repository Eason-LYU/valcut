"""Bound the number of open decoders, preserve the source clock, encode AAC once."""
from localize import tr
from tempfile import TemporaryDirectory
import json,math,os,shutil
from pathlib import Path
from media import run,load,probe
from review import revision, validate

def render(work,output,config):
    if not (work/'approved.json').exists():
        raise ValueError(tr('尚未批准，请先在审核页选片并执行 approve'))
    approval=load(work/'approved.json')
    rows=load(work/'candidates.json')
    if revision(rows)!=approval['revision']:
        raise ValueError(tr('候选已更新，需要重新审核'))
    plan=load(work/'timeline.json')
    if plan.get('mode','legacy')!=approval.get('mode','legacy'):
        raise ValueError(tr('剪辑模式变化，请重新确认'))
    validate(rows,plan,approval['ids'])
    encode(plan,output,config)

def encode(plan,output,config,*,intermediate=False):
    if output.exists() or output.suffix.lower()!=('.mov' if intermediate else '.mp4'):
        raise ValueError(tr('请指定尚不存在的 .mp4 输出路径'))
    output.parent.mkdir(exist_ok=True,parents=True)
    use_gpu=config.get('encoder','auto')!='cpu' and bool(shutil.which('nvidia-smi'))
    if use_gpu:
        try:
            run('ffmpeg','-f','lavfi','-i','color=size=320x240:rate=1','-frames:v',1,
                '-c:v','h264_nvenc','-f','null','-')
        except RuntimeError:
            use_gpu=False
    config=dict(config,use_gpu=use_gpu)
    print(tr('使用 NVENC 编码') if use_gpu else tr('使用 CPU 编码，耗时可能更长'),flush=True)
    progress=output.with_suffix('.progress.txt')
    if progress.exists():
        raise ValueError(tr('同名进度文件已存在，请更换输出名'))
    try:
        if len(plan['segments'])<=12:
            return _batch(plan,output,config,progress)
        # Avoid opening dozens of high-resolution inputs simultaneously and
        # exceeding Windows argument limits. Intermediate audio stays PCM.
        temp=output.with_suffix('.part'+output.suffix)
        if temp.exists():raise ValueError(tr('同名临时视频已存在，请更换输出名'))
        with TemporaryDirectory(dir=output.parent,prefix='pov-') as folder:
            folder=Path(folder)
            files=[]
            total=0
            for i in range(0,len(plan['segments']),12):
                movie=folder/f'{i}.mov'
                print(tr('正在分批处理片段'),i+1,'/',len(plan['segments']),flush=True)
                total+=_batch(dict(plan,segments=plan['segments'][i:i+12]),movie,config,folder/'local.txt')
                progress.write_text(f'out_time_us={round(total*1000000)}\n',encoding='ascii')
                files.append('file '+movie.name)
            manifest=folder/'join.txt'
            manifest.write_text('\n'.join(files)+'\n',encoding='ascii')
            run('ffmpeg','-n','-f','concat','-safe','1','-i',manifest,'-map','0:v','-map','0:a',
                '-c:v','copy',*(['-c:a','pcm_s16le'] if output.suffix=='.mov' else
                ['-c:a','aac','-b:a','256k']),'-movflags','+faststart',temp)
            _finish(temp,output,total)
    finally:
        progress.unlink(missing_ok=True)

def _finish(tmp,output,total):
    streams=json.loads(run('ffprobe','-show_streams','-of','json',tmp))['streams']
    lengths=[float(s['duration']) for s in streams]
    if len(lengths)!=2 or max(abs(x-total) for x in lengths)>.08 or abs(lengths[0]-lengths[1])>.05:
        raise ValueError(tr('输出音视频时长异常 {}, 预期 {:.3f}', lengths, total))
    tmp.rename(output)
    print(tr('已写入 {}，视频及音频时长 {}', output, lengths),flush=True)

def _batch(plan,output,config,progress):
    p=plan['settings']
    w,h,fps=[int(p[k]) for k in ('width','height','fps')]
    if min(w,h)<320 or w%2 or h%2 or not 1<=fps<=240:
        raise ValueError(tr('请使用偶数宽高及有效帧率'))
    audio=int(config['audio_track'])
    args=['-n','-filter_complex_threads','3']
    filters=[]
    joins=[]
    total=0
    metadata={}
    for i,s in enumerate(plan['segments']):
        if s['source'] not in metadata:metadata[s['source']]=probe(s['source'])
        info=metadata[s['source']]
        if not 0<=audio<len(info['audio']):
            raise ValueError(tr('音轨 {} 不存在，无法保留原声 {}', audio, s['source']))
        frames=math.floor((s['end']-s['start'])*fps+1e-6)
        if frames<=0: raise ValueError(tr('片段长度不足'))
        dur=frames/fps
        total+=dur
        args+=['-threads','2','-ss',s['start'],'-t',f'{dur:.8f}','-i',s['source']]
        margin=round(h*.09/2)*2 if p['label'] else 0
        vf=(f'[{i}:v:0]fps={fps}:start_time=0:round=near,trim=end_frame={frames},'
            f'scale={w}:{h-2*margin}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
            f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x0d1319,setsar=1,format=yuv420p')
        if margin:
            text='ACE  /  5K' if s['ace'] else f"{s['kills']}K"
            vf+=(f",drawtext=font='Arial':text='{text}':fontsize={margin//2}:fontcolor=white:"
                 f"x=(w-tw)/2:y=({margin}-th)/2")
        # Montage transitions affect only verified free handles. No overlap or clock drift.
        for side,offset in [('in',0),('out',max(0,dur-.15))]:
            effect=s.get('fx_'+side,'cut')
            if effect=='dip':
                vf+=f',fade=t={side}:st={offset}:d=0.15'
            elif effect=='blur':
                vf+=f",gblur=sigma={max(3,w//180)}:enable='between(t,{offset},{offset+.15})'"
        filters.append(vf+f'[v{i}]')
        filters.append(f'[{i}:a:{audio}]aresample=48000:async=1:first_pts=0,'
                       f'aformat=channel_layouts=stereo,apad,atrim=end_sample={round(48000*dur)}[a{i}]')
        joins.append(f'[v{i}][a{i}]')
    filters.append(''.join(joins)+f'concat=n={len(joins)}:v=1:a=1[v][a]')
    tmp=output.with_name(output.stem+'.part'+output.suffix)
    if tmp.exists(): raise ValueError(tr('临时文件已存在，请检查后更换输出名 {}', tmp))
    graph=output.with_suffix('.filters.txt')
    if graph.exists(): raise ValueError(tr('临时滤镜文件已存在，请更换输出名'))
    graph.write_text(';\n'.join(filters),encoding='utf8')
    try:
        codec=['-c:a','pcm_s16le'] if output.suffix=='.mov' else ['-c:a','aac','-b:a','256k']
        q=int(p.get('cq',config['cq']))
        video=(['-c:v','h264_nvenc','-preset','p5','-cq',q,'-b:v','0'] if config['use_gpu']
               else ['-c:v','libx264','-preset','veryfast','-crf',q,'-threads','6'])
        run('ffmpeg','-progress',progress,'-stats_period','3',*args,'-/filter_complex',graph,'-map','[v]','-map','[a]',
            *video,
            '-r',fps,*codec,'-movflags','+faststart',tmp)
        _finish(tmp,output,total)
        return total
    finally:
        graph.unlink(missing_ok=True)
