"""Explicit, resumable downloads. This module never reads media or project data."""
from localize import tr
import hashlib, json, os, shutil, sys, time, urllib.request, urllib.error, http.client
from contextlib import contextmanager
from media import ROOT, Path, data_root, load, checkpoint

CATALOG=load(ROOT/'catalog.json')
CHUNK=1024*1024

def directory():
    location=data_root()/'model-location.txt'
    if location.is_file():
        base=location.read_text(encoding='utf-8-sig').strip()
        if base and os.path.isabs(base):return Path(base)
    return data_root()/'models'

def paths(kind):
    model=CATALOG[kind]
    return tuple(directory()/model['folder']/entry[0] for entry in model['files'])

class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not newurl.lower().startswith('https://'):
            raise ValueError(tr('下载源未使用 HTTPS，已停止'))
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url,offset):
    req=urllib.request.Request(url,headers={'User-Agent':'VALCUT/1.1','Accept-Encoding':'identity'})
    if offset:req.add_header('Range',f'bytes={offset}-')
    return urllib.request.build_opener(SecureRedirect()).open(req,timeout=25)

def size(path):
    return path.stat().st_size if path.is_file() else 0

def matches(path,length,wanted):
    if size(path)!=length:return False
    h=hashlib.sha256()
    with path.open('rb') as stream:
        while block:=stream.read(CHUNK*4):
            checkpoint()
            h.update(block)
    return h.hexdigest()==wanted

def transfer(url,path,length,wanted,report):
    if size(path)==length:
        report(length,tr('校验已下载文件'))
        if matches(path,length,wanted):return
    tmp=path.with_suffix('.gguf.partial')
    if size(tmp)>length:raise ValueError(tr('临时文件大小异常，请移走 ')+str(tmp))
    for attempt in range(4):
        checkpoint()
        offset=size(tmp)
        if offset==length:break
        report(offset,tr('连接 ModelScope'))
        try:
            with fetch(url,offset) as resp:
                if resp.status==206:
                    cr=resp.headers.get('Content-Range','')
                    if not cr.startswith(f'bytes {offset}-') or not cr.endswith('/'+str(length)):
                        raise ValueError(tr('服务器返回的续传位置不正确，已保留进度'))
                elif resp.status==200:
                    offset=0
                else:raise ValueError(tr('下载失败 HTTP ')+str(resp.status))
                if shutil.disk_usage(path.parent).free<length-offset:
                    raise ValueError(tr('磁盘空间不足，请更换保存位置'))
                started=time.monotonic()
                current=offset
                last=0
                with tmp.open('ab' if offset else 'wb') as f:
                    while True:
                        checkpoint()
                        block=resp.read(CHUNK)
                        if not block:break
                        if current+len(block)>length:raise ValueError(tr('下载文件超出预期大小'))
                        f.write(block)
                        current+=len(block)
                        now=time.monotonic()
                        if now-last>.35:
                            report(current,f'{(current-offset)/1e6/max(.01,now-started):.1f} MB/s')
                            last=now
                if current!=length:raise ConnectionError(tr('连接提前关闭'))
                break
        except InterruptedError:raise
        except (urllib.error.URLError,TimeoutError,ConnectionError,http.client.HTTPException) as ex:
            if attempt==3:raise ValueError(tr('下载中断，进度已保存。请检查网络后继续下载。')) from ex
            report(size(tmp),tr('连接中断，正在重试'))
            for _ in range(5*(attempt+1)):
                checkpoint()
                time.sleep(.25)
    report(length,tr('校验 SHA-256'))
    if not matches(tmp,length,wanted):
        tmp.unlink(missing_ok=True)
        raise ValueError(tr('模型校验失败，已丢弃损坏的下载，请重新下载'))
    os.replace(tmp,path)

@contextmanager
def exclusive(folder):
    import msvcrt
    with (folder/'.download.lock').open('a+b') as lock:
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as ex:raise ValueError(tr('另一个窗口正在下载，请稍后再试')) from ex
        try:yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

def download(kind):
    model=CATALOG[kind]
    files=paths(kind)
    folder=files[0].parent
    folder.mkdir(parents=True,exist_ok=True)
    total=sum(row[1] for row in model['files'])
    finished=0
    with exclusive(folder):
        needed=sum(max(0,length-size(p.with_suffix('.gguf.partial'))) for p,(_,length,_) in zip(files,model['files']) if size(p)!=length)
        if shutil.disk_usage(folder).free<needed:
            raise ValueError(tr('磁盘空间不足，尚需 {:.2f} GB，请更换保存位置', needed / 1000000000.0))
        for path,(name,length,wanted) in zip(files,model['files']):
            def report(n,state):
                print(json.dumps(dict(done=finished+n,total=total,state=state,file=name),ensure_ascii=False),flush=True)
            url='https://modelscope.cn/models/unsloth/'+model['repo']+'/resolve/master/'+name
            transfer(url,path,length,wanted,report)
            finished+=length
    report_done=dict(done=total,total=total,state=tr('已完成校验'),file=model['name'])
    print(json.dumps(report_done,ensure_ascii=False),flush=True)

if __name__=='__main__':
    try:
        if len(sys.argv)!=2 or sys.argv[1] not in CATALOG:raise ValueError(tr('请选择 qwen 或 gemma'))
        download(sys.argv[1])
    except (ValueError,OSError) as ex:
        print(str(ex),file=sys.stderr)
        sys.exit(2)
