import sys,tempfile,os,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()))
from localvoice import *
def vad(sr,nc):
    n=sr//100
    x=np.random.default_rng(42).normal(0,.01,(n,nc)).astype('f')
    e=Engine(sr,nc,True)
    p=params(defaults)
    dll.rnSetMix(e.handle,100,0)
    dll.rnSetVad(e.handle,1,100,20,0)
    for i in range(50):
        y=e.run(x,p)
        assert not np.any(y)
    dll.rnSetVad(e.handle,1,0,20,0)
    for i in range(10):y=e.run(x,p)
    assert np.any(y)
    dll.rnSetVad(e.handle,1,100,20,0)
    for i in range(21):
        e.run(x,p)
        assert bool(dll.rnVadStats(e.handle)&1024)==(i<20)
    dll.rnSetVad(e.handle,1,100,0,4)
    for i in range(6):e.run(x,p)
    dll.rnSetVad(e.handle,1,0,0,4)
    e.run(x,p)
    assert dll.rnVadStats(e.handle)&1024
    dll.rnSetVad(e.handle,1,100,0,4)
    for i in range(5):
        e.run(x,p)
        assert bool(dll.rnVadStats(e.handle)&1024)==(i<4)
    dll.rnSetMix(e.handle,0,0)
    for i in range(20):y=e.run(x,p)
    assert np.any(y) and not dll.rnVadStats(e.handle)&4096
    e.close()
def direct(rate):
    with tempfile.TemporaryDirectory() as tmp:
        assert C.windll.kernel32.SetEnvironmentVariableW('LOCALAPPDATA',tmp)
        f=Path(tmp)/'Focus Studio'/'Direct-v1.bin'
        f.parent.mkdir()
        dll.VSTPluginMain.restype=ptr
        dll.VSTPluginMain.argtypes=[ptr]
        dispatch=C.CFUNCTYPE(C.c_ssize_t,ptr,C.c_int,C.c_int,C.c_ssize_t,ptr,C.c_float)
        run=C.CFUNCTYPE(None,ptr,ptr,ptr,C.c_int)
        host=dispatch(lambda *args:2400)
        for src in range(4):
            f.write_bytes(struct.pack('<35d',1301,src,1,100,0,0,50,20,0,*params(defaults)))
            e=dll.VSTPluginMain(C.cast(host,ptr))
            assert C.c_int.from_address(e).value==0x56737450
            call=dispatch(ptr.from_address(e+8).value)
            process=run(ptr.from_address(e+120).value)
            for op,arg,val in [(0,0,0),(10,0,rate),(11,512,0),(12,1,0)]:call(e,op,0,arg,None,val)
            x=np.random.default_rng(42).normal(0,.01,(2,4800)).astype('f')
            y=np.zeros_like(x)
            def channels(a):return (ptr*2)(*(v.ctypes.data for v in a))
            process(e,channels(x),channels(y),4800)
            assert np.isfinite(y).all() and np.any(y)
            assert np.array_equal(y[0],y[1])==bool(src),src
            z=[x,x[:1],x[1:],x.mean(axis=0,keepdims=True)][src]
            a=Engine(rate,len(z),True)
            dll.rnSetMix(a.handle,100,0)
            assert np.allclose(a.run(z.T,params(defaults)).T,y)
            a.close()
            call(e,12,0,0,None,0);call(e,1,0,0,None,0)
for rate in (44100,48000):
    for nc in (1,2):vad(rate,nc)
    direct(rate)
    print(rate,'VAD closed, threshold, hold, retro, 0% bypass, VST host vs desktop OK')
