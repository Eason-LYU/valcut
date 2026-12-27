"""Offline PP-OCRv5 mobile via ONNX Runtime. Coordinates in the normalized HUD."""
from localize import tr
import cv2 as cv
import numpy as np
import onnxruntime as ort
from media import ROOT
cv.setNumThreads(1)

def normalize(im):
    return (im.astype(np.float32)/127.5-1).transpose(2,0,1)

class Reader:
    def __init__(self):
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=3
        opts.inter_op_num_threads=1
        opts.add_session_config_entry('session.intra_op.allow_spinning','0')
        def model(name):
            path=ROOT/'models'/(name+'.onnx')
            if not path.is_file():
                raise ValueError(tr('缺少 PP-OCRv5 模型，请重新安装瓦片'))
            m=ort.InferenceSession(str(path),opts,providers=['CPUExecutionProvider'])
            return lambda x:m.run(None,{m.get_inputs()[0].name:x})[0],m
        self.detect,_=model('det')
        self.rec,m=model('rec')
        self.keys=['']+m.get_modelmeta().custom_metadata_map['character'].splitlines()+[' ']

    def recognize(self,im):
        h,w=im.shape[:2]
        width=min(640,max(16,round(48*w/h)))
        batch=np.zeros((1,3,48,max(64,(width+15)//16*16)),np.float32)
        batch[0,:,:,:width]=normalize(cv.resize(im,(width,48)))
        prob=self.rec(batch)[0]
        ids=prob.argmax(1)
        keep=(ids!=0)&(ids!=np.r_[-1,ids[:-1]])
        text=''.join(self.keys[k] for k in ids[keep]).strip()
        return text,round(float(prob.max(1)[keep].mean()),3) if np.any(keep) else 0

    def boxes(self,im,scale=1):
        h,w=im.shape[:2]
        size=tuple(max(32,round(v*scale/32)*32) for v in (w,h))
        mask=self.detect(normalize(cv.resize(im,size))[None])[0,0]
        mask=cv.resize(mask,(w,h))
        boxes=[]
        for cont in cv.findContours((mask>.29).astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,a,b=cv.boundingRect(cont)
            if b>=4 and a>=5:
                pad=int(b*.66)
                boxes.append((max(0,x-pad),max(0,y-pad),min(w,x+a+pad),min(h,y+b+pad)))
        return sorted(boxes)
