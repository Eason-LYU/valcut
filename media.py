from localize import tr
from pathlib import Path
import hashlib, json, os, shutil, subprocess, time

ROOT = Path(__file__).resolve().parent

def data_root():
    if not (ROOT/'installed.flag').exists():
        return ROOT
    if os.environ.get('POV_STUDIO_HOME'):return Path(os.environ['POV_STUDIO_HOME'])
    base=Path(os.environ['LOCALAPPDATA'])
    return base/'POV-Studio' if (base/'POV-Studio').is_dir() else base/'VALCUT'

def user_config():
    home=data_root()
    path=home/'config.json'
    if home!=ROOT and not path.exists():
        home.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(ROOT/'config.json',path)
    return path

def checkpoint():
    marker=os.environ.get('POV_STUDIO_CANCEL')
    if marker and Path(marker).exists():
        raise InterruptedError(tr('操作已停止，已完成的本地缓存仍然保留'))

def read(path):
    return Path(path).read_text(encoding='utf-8-sig')

def load(path):
    return json.loads(read(path))

def save(path, obj):
    path = Path(path)
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf8')
    os.replace(tmp, path)

def tool(name):
    found = sorted((ROOT/'tools').rglob(name+'.exe'))
    if found:
        return str(found[-1])
    if shutil.which(name):
        return name
    raise RuntimeError(tr('找不到 {}，请重新安装瓦片', name))

def run(name, *args):
    cmd=[tool(name), '-v','error','-nostdin' if name=='ffmpeg' else '-hide_banner',*map(str,args)]
    if name=='ffmpeg' and os.environ.get('POV_STUDIO_CANCEL'):
        checkpoint()
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
            try:
                while True:
                    try:
                        out,err=proc.communicate(timeout=.5)
                        break
                    except subprocess.TimeoutExpired:
                        checkpoint()
            except BaseException:
                proc.terminate()
                proc.communicate()
                raise
            p=subprocess.CompletedProcess(cmd,proc.returncode,out,err)
    else:
        p=subprocess.run(cmd,capture_output=True)
    if p.returncode:
        raise RuntimeError(name+tr(' 失败 ')+p.stderr.decode('utf8','replace')[-1600:])
    return p.stdout

def probe(path):
    meta=json.loads(run('ffprobe','-show_streams','-show_format','-of','json',path))
    video=next((s for s in meta['streams'] if s['codec_type']=='video' and not s['disposition'].get('attached_pic')),None)
    if video is None:
        raise ValueError(tr('无视频流 {}', path))
    audio=[s for s in meta['streams'] if s['codec_type']=='audio']
    return dict(duration=float(video.get('duration') or meta['format']['duration']), width=video['width'],
                height=video['height'], fps=video['avg_frame_rate'], codec=video['codec_name'],
                audio=[s['codec_name'] for s in audio], start=meta['format'].get('start_time','0'))

def fingerprint(path):
    s=path.stat()
    return hashlib.sha256(f'{path.resolve()}|{s.st_size}|{s.st_mtime_ns}'.encode()).hexdigest()[:16]

def inputs(src):
    src=Path(src).resolve()
    paths=sorted(src.iterdir(),key=lambda p:p.name.lower()) if src.is_dir() else [src]
    files=[f for f in paths if f.is_file() and f.suffix.lower() in ['.mp4','.webm']]
    if not files:
        raise ValueError(tr('没有 MP4/WebM 文件 {}', src))
    return files

def active_crop(path,meta):
    """Only remove symmetric black letterboxing from the analysis proxy."""
    w,h=meta['width'],meta['height']
    content=round(w*9/32)*2
    border=(h-content)//2
    if border<8:return ''
    import cv2 as cv
    v=cv.VideoCapture(str(path))
    try:
        for f in (.21,.46,.73):
            v.set(1,int(v.get(7)*f))
            ok,im=v.read()
            if not ok or max(im[:border-3].mean(),im[-border+3:].mean())>7:return ''
        return f'crop={w}:{content}:0:{border},'
    finally:v.release()

def previous_scans(work,paths,fps):
    """Index only completed sibling desktop projects by source fingerprint."""
    root=Path(os.environ.get('VALCUT_PROJECTS') or data_root()/'projects').resolve()
    if work.parent.resolve()!=root:return {}
    indices={}
    wanted={fingerprint(p) for p in paths}
    if not work.parent.is_dir():return {}
    for sibling in sorted(work.parent.iterdir(),reverse=True):
        if not wanted:break
        if sibling==work or not (sibling/'candidates.json').is_file():continue
        try:
            records=load(sibling/'media.json')
            for item in records:
                key=item['key']
                if key not in wanted or item['rate']!=fps:continue
                if item['proxy'] not in (f'{key}-{fps}.mp4',f'{key}-{fps}-active.mp4'):continue
                proxy=sibling/'proxy'/item['proxy']
                if proxy.is_file():
                    indices[key]=proxy
                    wanted.remove(key)
        except (OSError,ValueError,TypeError,KeyError):continue
    return indices

def _prepare_one(i,path,count,folder,fps,prior):
    checkpoint()
    print(tr('生成分析代理   {}/{}   {}', i + 1, count, path.name),flush=True)
    t=time.perf_counter()
    key=fingerprint(path)
    proxy=folder/f'{key}-{fps}.mp4'
    meta=probe(path)
    crop=active_crop(path,meta)
    if crop:proxy=folder/f'{key}-{fps}-active.mp4'
    if not proxy.exists() and key in prior:
        old=prior[key]
        if old.name==proxy.name and old.is_file():
            tmp=proxy.with_suffix('.copying.mp4')
            try:
                shutil.copyfile(old,tmp)
                if abs(probe(tmp)['duration']-meta['duration'])<=max(1,2/fps):
                    tmp.replace(proxy)
                    # The detector checks settings and code signatures before reuse.
                    det=folder.parent/'detections'/(key+'.json')
                    prev=old.parent.parent/'detections'/det.name
                    if prev.is_file() and det.parent.is_dir() and not det.exists():
                        prior_data=load(prev)
                        if isinstance(prior_data,dict) and 'signature' in prior_data:
                            save(det,prior_data)
            except (OSError,RuntimeError,ValueError):
                pass
            finally:
                tmp.unlink(missing_ok=True)
    cached=proxy.exists()
    if not cached:
        tmp=proxy.with_suffix('.part.mp4')
        filters=f'fps={fps}:start_time=0,{crop}scale=1920:1080:flags=bicubic,format=yuv420p'
        for mode in ('gpu','cpu'):
            try:
                if mode=='gpu' and not crop:
                    run('ffmpeg','-y','-hwaccel','cuda','-hwaccel_output_format','cuda','-i',path,'-an',
                        '-vf',f'fps={fps}:start_time=0,scale_cuda=1920:1080:format=nv12',
                        '-c:v','h264_nvenc','-preset','p2','-cq','20','-b:v','0','-g',2*fps,tmp)
                elif mode=='gpu':
                    run('ffmpeg','-y','-hwaccel','cuda','-i',path,'-an','-vf',filters,
                        '-c:v','h264_nvenc','-preset','p2','-cq','18','-b:v','0','-g',2*fps,tmp)
                else:
                    run('ffmpeg','-y','-i',path,'-an','-vf',filters,'-c:v','libx264',
                        '-preset','veryfast','-crf','18','-g',2*fps,tmp)
                if abs(probe(tmp)['duration']-meta['duration'])>max(1,2/fps):
                    raise RuntimeError(tr('代理时长异常 {}', path.name))
                tmp.replace(proxy)
                break
            except RuntimeError as err:
                if mode=='cpu':
                    raise
                print(tr('代理改用 CPU'),err,flush=True)
    rec=dict(source=str(path),key=key,proxy=proxy.name,rate=fps,**meta,
             seconds=round(time.perf_counter()-t,3),mode='cached' if cached else mode)
    print(tr('代理完成   {}   {}   {} 秒', path.name, rec['mode'], rec['seconds']),flush=True)
    return rec,time.perf_counter()


def worker_cap(requested,cores,ram_mb,gpu_mb):
    limit = min(3,max(1,int(requested)))
    if cores <= 4 or ram_mb < 4096 or (gpu_mb is not None and gpu_mb < 2048):
        return 1
    if cores < 8 or ram_mb < 8192 or gpu_mb is None or gpu_mb < 4608:
        limit = min(limit,2)
    return limit


def auto_workers(requested):
    """Cap parallel proxy decoders using free memory at launch. Explicit CLI overrides win."""
    ram,gpu=0,None
    if os.name=='nt':
        import ctypes
        class Status(ctypes.Structure):
            _fields_=[('size',ctypes.c_uint32),('load',ctypes.c_uint32),('total',ctypes.c_uint64),
                      ('available',ctypes.c_uint64),('rest',ctypes.c_uint64*5)]
        mem=Status()
        mem.size=ctypes.sizeof(Status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            ram=mem.available//1048576
    if shutil.which('nvidia-smi'):
        try:
            values=subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],
                                           timeout=3,stderr=subprocess.DEVNULL)
            gpu=int(values.splitlines()[0])
        except (ValueError,IndexError,OSError,subprocess.SubprocessError):
            pass
    return worker_cap(requested,os.cpu_count() or 1,ram,gpu)


class ProxyBatch:
    """Keep decode ahead of OCR. Restore original order before round grouping."""
    def __init__(self,paths,work,fps,workers=1,prior=None):
        self.paths=paths
        self.work=work
        self.fps=fps
        self.records=[]
        self.workers=min(max(int(workers),1),3)
        self.prior=prior or {}
        self.ready_at=0
        self.wait_seconds=0

    def __len__(self):
        return len(self.paths)

    def ordered(self,data):
        if len(self.records)!=len(data) or len(data)!=len(self):raise RuntimeError(tr('部分文件未完成识别'))
        keyed={r['source']:(r,d) for r,d in zip(self.records,data)}
        result=[keyed[str(path)] for path in self.paths]
        return [r for r,_ in result],[d for _,d in result]

    def __iter__(self):
        from concurrent.futures import ThreadPoolExecutor,as_completed
        folder=self.work/'proxy'
        folder.mkdir(parents=True,exist_ok=True)
        pool=ThreadPoolExecutor(max_workers=self.workers)
        try:
            schedule=sorted(self.paths,key=lambda p:-p.stat().st_size) if self.workers>1 else self.paths
            tasks=[pool.submit(_prepare_one,i,p,len(self),folder,self.fps,self.prior)
                   for i,p in enumerate(schedule)]
            finished={}
            stream=as_completed(tasks) if self.workers>1 else iter(tasks)
            for _ in tasks:
                t=time.perf_counter()
                rec,ready=next(stream).result()
                self.wait_seconds+=time.perf_counter()-t
                self.ready_at=max(self.ready_at,ready)
                self.records.append(rec)
                finished[rec['source']]=rec
                save(self.work/'media.json',[finished[str(p)] for p in self.paths if str(p) in finished])
                yield rec
        finally:
            pool.shutdown(wait=True,cancel_futures=True)

def prepare(src,work,fps=4,paths=None):
    return list(ProxyBatch(paths or inputs(src),work,fps))
