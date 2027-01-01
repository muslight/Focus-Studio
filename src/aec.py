"""Local voice echo cancellation using an excluded-process Windows render reference.
No audio is saved or transmitted. Adaptive partitioned filter is tested synthetically.
"""
import ctypes as C
from pathlib import Path
import numpy as np
B=480
class AdaptiveEcho:
    def __init__(self,channels=1,parts=16):
        self.channels=channels;self.parts=parts
        self.hist=np.zeros((parts,B+1),np.complex64)
        self.w=np.zeros((channels,parts,B+1),np.complex64)
        self.last=np.zeros(B,np.float32)
    def frame(self,mic,ref):
        ref=np.asarray(ref,dtype=np.float32)
        mic=np.asarray(mic,dtype=np.float32).reshape(B,self.channels)
        self.hist[1:]=self.hist[:-1].copy()
        self.hist[0]=np.fft.rfft(np.concatenate((self.last,ref)))
        self.last[:]=ref
        estimate=np.fft.irfft(np.einsum('cpk,pk->ck',self.w,self.hist),n=2*B)[:,B:].T
        err=mic-estimate
        far=float(np.mean(ref*ref))
        near=float(np.mean(mic*mic))
        pred=float(np.mean(estimate*estimate))
        if far>1e-8:
            denom=(np.sum(np.abs(self.hist)**2,axis=0)+.025)
            # When near-end is louder than predicted echo, slow down adaptation.
            step=.55 if near<=max(far*3,pred*6,.0001) else .02
            e=np.fft.rfft(np.concatenate((np.zeros((B,self.channels)),err),axis=0),axis=0).T
            self.w+=((step*e[:,None,:]*self.hist.conj()[None,:,:]/denom[None,None,:])).astype(np.complex64)
            # Causal partition constraint prevents circular-convolution artifacts.
            taps=np.fft.irfft(self.w,n=2*B,axis=-1);taps[:,:,B:]=0
            self.w=np.fft.rfft(taps,axis=-1).astype(np.complex64)
        return np.nan_to_num(err,nan=0.,posinf=0.,neginf=0.).clip(-1,1).astype(np.float32)
class MonitorAEC:
    def __init__(self,channels=1):
        self.channels=channels
        self.dll=C.CDLL(str(Path(__file__).resolve().with_name('FocusAEC.dll')))
        self.dll.aecRefCreate.restype=C.c_void_p
        self.dll.aecRefClose.argtypes=[C.c_void_p]
        self.dll.aecRefStatus.argtypes=[C.c_void_p];self.dll.aecRefStatus.restype=C.c_int
        self.dll.aecRefRead.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.c_uint];self.dll.aecRefRead.restype=C.c_uint
        self.handle=self.dll.aecRefCreate()
        if not self.handle:raise RuntimeError('AEC reference unavailable')
        self.filter=AdaptiveEcho(channels)
        self.pending=np.empty((0,channels),np.float32)
        self.output=np.zeros((B,channels),np.float32)
        self.ref=np.zeros(B,np.float32);self.processed=0
    @property
    def status(self):return self.dll.aecRefStatus(self.handle) if self.handle else -1
    def process(self,x):
        self.pending=np.concatenate((self.pending,np.asarray(x,dtype=np.float32)))
        frames=[]
        while len(self.pending)>=B:
            m=self.pending[:B];self.pending=self.pending[B:]
            n=self.dll.aecRefRead(self.handle,self.ref.ctypes.data_as(C.POINTER(C.c_float)),B)
            if n==B:
                frames.append(self.filter.frame(m,self.ref));self.processed+=1
            else:
                # Missing reference: preserve microphone instead of falsely suppressing it.
                frames.append(m.copy())
                self.filter.last.fill(0);self.filter.hist.fill(0)
        if frames:self.output=np.concatenate((self.output,*frames))
        count=len(x);y=self.output[:count].copy();self.output=self.output[count:]
        if len(y)<count:y=np.pad(y,((0,count-len(y)),(0,0)))
        return y
    def close(self):
        if self.handle:
            self.dll.aecRefClose(self.handle);self.handle=None
