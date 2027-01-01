import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()))
import numpy as np
from aec import AdaptiveEcho,B
rng=np.random.default_rng(42);n=B*240
ref=rng.normal(0,.15,n).astype('f')
delay=173
echo=np.zeros(n,'f');echo[delay:]=ref[:-delay]*.55;echo[delay+23:]+=ref[:-(delay+23)]*.20
near=np.zeros(n,'f')
near[B*180:]=.04*np.sin(np.arange(n-B*180)*.09)
mic=(echo+near).reshape(n,1)
a=AdaptiveEcho();out=np.concatenate([a.frame(mic[i:i+B],ref[i:i+B]) for i in range(0,n,B)])
start=B*140;end=B*175
improvement=10*np.log10(np.mean(echo[start:end]**2)/max(1e-12,np.mean(out[start:end,0]**2)))
print(f'Echo attenuation on synthetic signal: {improvement:.1f} dB')
assert improvement>12
# Near-end should survive simultaneous reference audio.
truth=near[B*200:];y=out[B*200:,0]
assert np.dot(truth,y)/np.dot(truth,truth)>.65
silence=np.zeros(B,'f');voice=rng.normal(0,.03,(B,1)).astype('f')
b=AdaptiveEcho();assert np.max(np.abs(b.frame(voice,silence)-voice))<1e-6
print('PASS: echo attenuation, double-talk voice retained, reference-free voice unchanged')
