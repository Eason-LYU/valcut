"""Synthetic timing patterns only. Never touches the user's recordings."""
from tempfile import TemporaryDirectory
from media import *
from render import encode
from detect import scan,Reader
import numpy as np
import cv2 as cv

def check():
    cfg=load(ROOT/'config.json')
    with TemporaryDirectory(dir=ROOT) as td:
        work=Path(td)
        for fmt in ('mp4','webm'):
            run('ffmpeg','-f','lavfi','-i','color=c=black:s=640x360:r=60:d=3',
                '-f','lavfi','-i','color=c=white:s=640x360:r=60:d=3',
                '-f','lavfi','-i',r"aevalsrc=if(between(t\,1.5\,1.7)\,0.3*sin(2*PI*800*t)\,0):s=48000:d=3",
                '-filter_complex',"[0][1]overlay=enable='gte(t,1.5)'[out]",'-map','[out]','-map','2:a',
                '-c:v','libvpx-vp9' if fmt=='webm' else 'libx264','-threads','3',work/('test.'+fmt))
        recs=prepare(work,work,4)
        o=Reader()
        for rec in recs:
            assert not scan(rec,work,cfg,o)['events']
        for (style,base),quality in zip(cfg['styles'].items(),['standard','compact','high']):
            p=dict(base,**cfg['qualities'][quality])
            if style=='vertical':p['height'],p['width']=p['width'],p['height']
            fps=p['fps']
            path=work/(style+'.mp4')
            plan=dict(settings=p,segments=[dict(source=r['source'],start=.5,end=2.5,kills=2,ace=False) for r in recs])
            encode(plan,path,cfg)
            video=cv.VideoCapture(str(path))
            sound=np.frombuffer(run('ffmpeg','-i',path,'-vn','-ar','48000','-ac','1','-f','f32le','-'),np.float32)
            for sec in (1,3):
                video.set(1,sec*fps-fps//4)
                times=[]
                for i in range(30):
                    ok,im=video.read()
                    assert ok
                    if im[p['height']//2,p['width']//2].mean()>128:
                        times.append(sec+(i-fps//4)/fps)
                onset=np.where(abs(sound[(sec-1)*48000:sec*48000+12000])>.08)[0][0]/48000+sec-1
                print(style,'visual',times[0],'sound',onset,'delta_ms',round((times[0]-onset)*1000,2))
                assert abs(times[0]-onset)<.04
            video.release()
        path=work/'batch.mp4'
        p=dict(cfg['styles']['clean'],width=640,height=360,fps=60)
        segments=[dict(source=recs[i%2]['source'],start=1,end=2,kills=1,ace=False) for i in range(14)]
        encode(dict(settings=p,segments=segments),path,cfg)
        video=cv.VideoCapture(str(path))
        sound=np.frombuffer(run('ffmpeg','-i',path,'-vn','-ar','48000','-ac','1','-f','f32le','-'),np.float32)
        for i in range(14):
            frames=[video.read()[1][180,320].mean()>128 for _ in range(60)]
            picture=frames.index(True)/60
            audio=np.where(abs(sound[i*48000:(i+1)*48000])>.08)[0][0]/48000
            assert abs(picture-.5)<.02 and abs(picture-audio)<.04
        video.release()
        print('14 segments including batch boundary verified')

if __name__=='__main__':
    check()
