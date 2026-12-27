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

def rhythm_check():
    from rhythm import mapping, offset
    from montage import produce
    cfg=load(ROOT/'config.json')
    with TemporaryDirectory(dir=ROOT) as td:
        work=Path(td)
        source=work/'pulses.mp4'
        bed=work/'level.wav'
        times=[.55,2.25,4.85,6.05,7.55]
        flags='+'.join('between(t,'+str(t)+','+str(t+.18)+')' for t in times)
        tone='aevalsrc=if('+flags.replace(',',r'\,')+r'\,0.7*sin(2*PI*850*t)\,0):s=48000:d=8'
        run('ffmpeg','-f','lavfi','-i','color=black:s=640x360:r=60:d=8','-f','lavfi','-i',tone,
            '-vf',"drawbox=x=0:y=0:w=iw:h=ih:c=white:t=fill:enable='"+flags+"'",
            '-c:v','libx264','-threads',3,'-pix_fmt','yuv420p','-c:a','aac',source)
        run('ffmpeg','-f','lavfi','-i','sine=frequency=2100:sample_rate=48000:duration=11',bed)
        parts=mapping(0,8,[(1.4,4.4,1.5),(5.7,6.75,.7)])
        frames=round(parts[-1][3]*60)
        seg=dict(source=str(source),start=0,end=8,map=parts,fx_in='sweep_h',fx_out='sweep_v',
                 frames=frames,id='test')
        plan=dict(segments=[seg],settings=dict(cfg['styles']['clean'],width=640,height=360),
                  duration=frames/60,music_seconds=frames/60,cue=1.5,style='clean',
                  options=dict(music=str(bed),level=45,mix='both'))
        path=work/'tempo.mp4'
        produce(plan,path,cfg,False)
        video=cv.VideoCapture(str(path))
        flashes=[]
        for i in range(frames):
            ok,im=video.read()
            assert ok
            flashes.append(im[180,320].mean()>160)
        video.release()
        onsets=np.flatnonzero(np.diff(np.r_[0,np.array(flashes,dtype=int)])>0)/60
        sound=np.frombuffer(run('ffmpeg','-i',path,'-vn','-ar','48000','-ac','1','-f','f32le','-'),np.float32)
        blocks=sound[:len(sound)//480*480].reshape(-1,480)
        energy=np.abs(np.fft.rfft(blocks,axis=1))
        game=energy[:,8:10].sum(axis=1)>20
        audio=np.flatnonzero(np.diff(np.r_[0,game.astype(int)])>0)/100
        expected=np.array([offset(parts,t) for t in times])
        print('Mapped clock / flashes / audio',expected,onsets,audio)
        assert len(onsets)==len(times) and len(audio)==len(times)
        assert max(abs(onsets-expected))<.035 and max(abs(onsets-audio))<.025
        bed_level=energy[:,21]
        print('Music while quiet / during pulse',np.median(bed_level[25:45]),np.median(bed_level[61:69]))
        assert np.median(bed_level[61:69]) < .60*np.median(bed_level[25:45])

if __name__=='__main__':
    check()
    rhythm_check()
