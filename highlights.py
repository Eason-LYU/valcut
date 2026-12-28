from localize import tr
import argparse,sys,time,subprocess
from media import ROOT,Path,ProxyBatch,previous_scans,load,save,probe,tool,inputs
from detect import Reader,detect_all
from review import build,publish,approve,revision,timeline
from render import render
from vlm import verify
from backends import local_config,model_files
from media import data_root,user_config,auto_workers

def scan_paths(source, manifest, include_edits=False):
    if manifest is not None:
        entries=load(manifest)
        if not isinstance(entries,list) or not entries:
            raise ValueError(tr('请勾选至少一段录像'))
        paths=[]
        seen=set()
        for name in entries:
            if not isinstance(name,str) or not Path(name).is_absolute():
                raise ValueError(tr('素材清单必须包含完整的录像路径'))
            p=Path(name).resolve()
            if not p.is_file() or p.suffix.lower() not in ('.mp4','.webm'):
                raise ValueError(tr('录像缺失或格式不支持  {}',p))
            if p not in seen:
                paths.append(p)
                seen.add(p)
        return paths
    paths=inputs(source)
    if source.is_dir() and not include_edits:
        originals={p.stem.lower() for p in paths}
        paths=[p for p in paths if not any(p.stem.lower().endswith(k) and p.stem[:-len(k)].lower() in originals for k in ['逐个','逐杀','多杀','-every','-multi'])]
    return paths

def main():
    p=argparse.ArgumentParser(description=tr('瓦片 VALCUT · 本地无畏契约集锦'))
    p.add_argument('--config',type=Path,default=user_config())
    p.add_argument('--work',type=Path,default=data_root()/'review')
    commands=p.add_subparsers(dest='command',required=True)
    commands.add_parser('doctor')
    scan=commands.add_parser('scan',help=tr('生成代理和候选，不自动批准'))
    source=scan.add_mutually_exclusive_group(required=True)
    source.add_argument('source',type=Path,nargs='?')
    source.add_argument('--sources-file',type=Path,help=tr('按顺序处理 JSON 清单中选中的录像'))
    scan.add_argument('--player',help=tr('仅在没有回放视角名且整段为同一玩家时填写'))
    scan.add_argument('--refresh',action='store_true')
    scan.add_argument('--workers',type=int,choices=[1,2,3],help=tr('并行制作分析代理的进程上限'))
    scan.add_argument('--input-mode',choices=['auto','replay','live'],default='auto')
    scan.add_argument('--include-edits',action='store_true')
    verify_p=commands.add_parser('verify',help=tr('仅复核候选，模型必须已安装在本机'))
    verify_p.add_argument('--ids',nargs='+')
    backend=verify_p.add_mutually_exclusive_group()
    backend.add_argument('--flash',action='store_true',help=tr('仅把指定候选的证据图及帧交给 Gemini Flash'))
    backend.add_argument('--local',choices=['qwen','gemma'],help=tr('指定本地模型'))
    verify_p.add_argument('--force',action='store_true',help=tr('忽略复核缓存'))
    verify_p.add_argument('--focus',action='store_true',help=tr('仅复核低置信度、警示、相邻击杀及 ACE'))
    app=commands.add_parser('approve',help=tr('明确批准，未列出的片段全部排除'))
    choose=app.add_mutually_exclusive_group(required=True)
    choose.add_argument('--selection',type=Path)
    choose.add_argument('--ids',nargs='+')
    app.add_argument('--style',choices=['clean','vertical','recap'])
    app.add_argument('--mode',choices=['multi','every'])
    app.add_argument('--quality',choices=['compact','standard','high'])
    app.add_argument('--cut',choices=['smart','continuous','classic'])
    commands.add_parser('render').add_argument('output',type=Path)
    ref=commands.add_parser('reference')
    choice=ref.add_mutually_exclusive_group(required=True)
    choice.add_argument('--video',type=Path)
    choice.add_argument('--template',type=Path)
    choice.add_argument('--library',action='store_true')
    ref.add_argument('--add',type=Path,action='append',default=[])
    ref.add_argument('--apply',action='store_true')
    ref.add_argument('--original',action='append',type=Path,default=[])
    director=commands.add_parser('director')
    director.add_argument('--preview',action='store_true')
    director.add_argument('--backend',choices=['rules','qwen','gemma'],default='rules')
    mix=commands.add_parser('montage')
    action=mix.add_mutually_exclusive_group()
    action.add_argument('--confirm-output',type=Path)
    action.add_argument('--layout',action='store_true')
    action.add_argument('--clear-preview-cache',action='store_true')
    args=p.parse_args()
    work=args.work.resolve()
    cfg=load(args.config)
    if args.command=='doctor':
        try:
            subprocess.run(['nvidia-smi','--query-gpu=name,memory.total,memory.free','--format=csv'],check=True)
        except (OSError,subprocess.CalledProcessError):
            print(tr('未检测到可用的 NVIDIA 驱动，使用 CPU 编码。'))
        for name in ['ffmpeg','ffprobe']:
            print(tool(name))
        Reader()
        print(tr('PP-OCRv5 CPU 可用，本地复核配置'),cfg['model']['name'],tr('（未加载）'))
        for kind in ['qwen','gemma']:
            m=local_config(cfg['model'],kind)
            print(m['name'],tr('已安装') if all(p.is_file() for p in model_files(m['backend'])) else tr('未安装'))
    elif args.command=='scan':
        cfg['input_mode']=args.input_mode
        if args.player:cfg['fixed_player']=args.player.strip()
        start=time.perf_counter()
        if not 2<=cfg['fps']<=12:raise ValueError(tr('代理帧率应在 2 到 12 之间'))
        paths=scan_paths(args.source,args.sources_file,args.include_edits)
        if work in [p.parent for p in paths]:raise ValueError(tr('工作目录请与原片目录分开'))
        if (work/'approved.json').exists():
            raise ValueError(tr('已有审核记录，请用 --work 指定新目录，以保护时间轴'))
        prior={} if args.refresh else previous_scans(work,paths,cfg['fps'])
        batch=ProxyBatch(paths,work,cfg['fps'],args.workers or auto_workers(cfg.get('proxy_workers',2)),prior)
        data=detect_all(batch,work,cfg,args.refresh)
        records,data=batch.ordered(data)
        u=time.perf_counter()
        rows=build(records,data,work,cfg)
        if (work/'candidates.json').exists():
            old=load(work/'candidates.json')
            if revision(rows)==revision(old):
                for new,prior in zip(rows,old):
                    if 'model' in prior:new['model']=prior['model']
        publish(work,rows)
        for mode in ('multi','every'):
            draft=timeline([dict(r,selected=True) for r in rows if r['eligible'] and (r['multi'] or mode=='every')],cfg['style'],dict(cfg,mode=mode))
            draft['status']='preview_only'
            save(work/('timeline.preview.json' if mode=='multi' else 'timeline.every.preview.json'),draft)
        stats=dict(files=len(records),source_seconds=sum(m['duration'] for m in records),
                   proxy_workers=batch.workers,proxy_ready_seconds=batch.ready_at-start,
                   proxy_wait_seconds=batch.wait_seconds,analysis_seconds=u-start,
                   detect_seconds=u-start-batch.wait_seconds,report_seconds=time.perf_counter()-u,
                   elapsed_seconds=time.perf_counter()-start,cached_proxies=sum(r['mode']=='cached' for r in records),
                   candidates=len(rows),quarantined=len(load(work/'quarantine.json')))
        save(work/'last-run.json',stats)
        print(stats,work/'index.html')
    elif args.command=='verify':
        model=local_config(cfg['model'],args.local)
        verify(work,dict(model,hud=cfg['hud']),args.ids,args.flash,args.force,args.focus)
    elif args.command=='approve':
        sel=load(args.selection) if args.selection else None
        for key in ('mode','quality','cut'):
            if getattr(args,key):cfg[key]=getattr(args,key)
        if sel and not args.mode and sel.get('mode') in ('multi','every'):cfg['mode']=sel['mode']
        approve(work,cfg,sel['ids'] if sel is not None else args.ids,args.style or cfg['style'],
                sel['revision'] if sel is not None else None)
        print(tr('已更新审核结果和时间轴'),work/'timeline.json')
    elif args.command=='reference':
        from reference import reference,style_library,with_recipe,read_style,split_elements
        if args.library:return style_library(work,args.add)
        if args.apply:
            if not args.template:raise ValueError(tr('无效参数'))
            result=with_recipe(load(work/'montage.request.json'),split_elements(read_style(args.template)))
            return save(work/'montage.proposal.json',result)
        reference(work,args.video,args.original,args.template)
    elif args.command=='director':
        if args.preview:
            from conversation import preview
            return preview(work,cfg)
        from director import direct
        direct(work,cfg,args.backend)
    elif args.command=='montage':
        from montage import montage,layout,clear_preview_cache
        if args.clear_preview_cache:return clear_preview_cache(work)
        if args.layout:return layout(work,cfg)
        montage(work,cfg,args.confirm_output.resolve() if args.confirm_output else None)
    elif args.command=='render':
        render(work,args.output.resolve(),cfg)

if __name__=='__main__':
    try:
        main()
    except (ValueError,RuntimeError,KeyError,IndexError,OSError,subprocess.SubprocessError) as e:
        print(tr('错误'),e,file=sys.stderr)
        sys.exit(2)
