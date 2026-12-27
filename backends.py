"""Local llama.cpp lifecycle and explicitly requested Flash review."""
from localize import tr
import http.client, json, os, socket, subprocess, time, re, base64, secrets
from contextlib import contextmanager
from media import ROOT,checkpoint
from model_store import paths

GEMMA_NAME='Gemma 4 12B IT Q4_K_M'
QWEN_NAME='Qwen3-VL-8B-Instruct Q4_K_M'

def local_config(cfg,choice):
    if choice=='gemma':
        return dict(cfg,backend='gemma',name=GEMMA_NAME,audio=False)
    if choice=='qwen':
        return dict(cfg,backend='bundled',name=QWEN_NAME,audio=False)
    return cfg

def model_files(kind):
    return paths('gemma' if kind=='gemma' else 'qwen')

@contextmanager
def engine(cfg,work):
    if cfg['backend'] not in ('bundled','gemma'):
        yield cfg
        return
    gemma=cfg['backend']=='gemma'
    weights,vision=model_files(cfg['backend'])
    exe=ROOT/'tools'/'vlm'/'llama-server.exe'
    if not all(p.is_file() for p in (exe,weights,vision)):
        raise ValueError(tr('请在「模型管理」下载本地模型，或直接审核并导出。'))
    alias='pov-gemma' if gemma else 'pov-qwen'
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    cmd=[str(exe),'--offline','--no-webui','--host','127.0.0.1','--port',str(port),
         '-m',str(weights),'--mmproj',str(vision),'--alias',alias,
         '-c','6144','-np','1','-ngl',str(cfg.get('layers','auto')),'-t','5','--image-max-tokens','600']
    if gemma:
        cmd+=['--jinja','--reasoning','off','--fit-target','960']
    devices=subprocess.run([str(exe),'--list-devices'],capture_output=True,timeout=30)
    match=re.search(rb'(Vulkan\d+): NVIDIA',devices.stdout+devices.stderr)
    if match:cmd+=['--device',match[1].decode('ascii')]
    print(tr('正在装载本地视觉模型 ')+cfg['name']+'…',flush=True)
    with (work/'model-server.log').open('wb') as log:
        token=secrets.token_urlsafe(32)
        p=subprocess.Popen(cmd,stdout=log,stderr=log,stdin=subprocess.DEVNULL,
                           env=dict(os.environ,LLAMA_API_KEY=token),
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                checkpoint()
                if p.poll() is not None:
                    raise RuntimeError(tr('模型服务启动失败，详情见 model-server.log'))
                conn=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
                try:
                    conn.request('GET','/health',headers={'Authorization':'Bearer '+token})
                    if conn.getresponse().status==200:break
                except OSError:
                    pass
                finally:conn.close()
                time.sleep(.4)
            else:raise RuntimeError(tr('加载模型超时，详情见 model-server.log'))
            yield dict(cfg,backend='openai-local',port=port,alias=alias,local_token=token)
        finally:
            if p.poll() is None:
                p.terminate()
                try:p.wait(6)
                except subprocess.TimeoutExpired:p.kill();p.wait()

def flash(prompt,images,name):
    key=os.environ.get('GEMINI_API_KEY')
    if not key:raise ValueError(tr('没有配置 GEMINI_API_KEY，未向外发送任何帧。'))
    if not re.fullmatch(r'gemini-[a-z0-9.-]+',name) or not 1<=len(images)<=10:
        raise ValueError(tr('Flash 模型名或图片数量无效'))
    parts=[dict(text=prompt)]
    for im in images:
        if len(im)>1500000 or not im.startswith(b'\xff\xd8'):
            raise ValueError(tr('仅接受候选 JPEG 帧'))
        parts.append(dict(inlineData=dict(mimeType='image/jpeg',data=base64.b64encode(im).decode('ascii'))))
    body=dict(contents=[dict(role='user',parts=parts)],
              generationConfig=dict(temperature=0,responseMimeType='application/json'))
    conn=http.client.HTTPSConnection('generativelanguage.googleapis.com',timeout=120)
    try:
        conn.request('POST','/v1beta/models/'+name+':generateContent',json.dumps(body).encode(),
                     {'x-goog-api-key':key,'Content-Type':'application/json'})
        resp=conn.getresponse()
        if resp.status!=200:raise RuntimeError(tr('Flash 服务返回 HTTP {}，请检查模型名、额度和网络', resp.status))
        return json.loads(resp.read())['candidates'][0]['content']['parts'][-1]['text']
    finally:conn.close()
