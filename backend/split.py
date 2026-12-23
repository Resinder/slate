"""Slate Studio — takes the voices out of a sound. Runs in ComfyUI's Python, which has torch (dub.py starts it):

    python split.py weights.ckpt in.f32 out.f32        both raw 32-bit float stereo at 44100 Hz; out gets only the voices

What is behind the voices is in minus out, so the two together are the original, sample by sample.
The network is Mel-Band RoFormer, written down again for this one model (weights: Kimberley Jensen, MIT) after
https://github.com/lucidrains/BS-RoFormer (MIT, Copyright (c) 2023 Phil Wang) and
https://github.com/ZFTurbo/Music-Source-Separation-Training (MIT, Copyright (c) 2024 Roman Solovyev)."""
import sys
import numpy as np, torch
import torch.nn.functional as F

RATE, FFT, HOP, BANDS, HEADS = 44100, 2048, 441, 60, 8
PIECE = 8*RATE  # what the model was trained on

def bands():
    """Which frequencies belong to which of the 60 mel bands (Slaney's scale); they overlap."""
    hz=lambda m: np.where(m<15,m*200/3,1000*np.exp((m-15)*np.log(6.4)/27))
    edge=hz(np.linspace(0,15+27*np.log(RATE/2000)/np.log(6.4),BANDS+2)); f=np.arange(FFT//2+1)*RATE/FFT
    b=(f>edge[:-2,None])&(f<edge[2:,None]); b[0,0]=b[-1,-1]=True; return b

class Net:
    def __init__(self, weights, dev):
        self.w={k:v.to(dev) for k,v in weights.items()}; b=bands(); self.dev=dev
        at=np.nonzero(b)[1]; self.at=torch.tensor(np.stack([at*2,at*2+1],1).ravel(),device=dev)  # left and right of each frequency
        self.sizes=[int(n)*4 for n in b.sum(1)]; self.per=torch.tensor(b.sum(0).repeat(2),device=dev).view(-1,1)
        self.window=torch.hann_window(FFT,device=dev)
    def lin(self, x, k): return F.linear(x,self.w[k+".weight"],self.w.get(k+".bias"))
    def norm(self, x, k): return F.normalize(x,dim=-1)*x.shape[-1]**.5*self.w[k+".gamma"]
    def turn(self, x, k):
        """Rotary positions."""
        a=torch.outer(torch.arange(x.shape[-2],device=self.dev,dtype=torch.float32),self.w[k+".rotary_embed.freqs"]).repeat_interleave(2,-1)
        return x*a.cos()+torch.stack((-x[...,1::2],x[...,::2]),-1).flatten(-2)*a.sin()
    def block(self, x, k):
        a=k+".layers.0.0"; n,t,_=x.shape; y=self.norm(x,a+".norm")
        q,key,v=self.lin(y,a+".to_qkv").view(n,t,3,HEADS,-1).permute(2,0,3,1,4)
        o=F.scaled_dot_product_attention(self.turn(q,a),self.turn(key,a),v)*self.lin(y,a+".to_gates").sigmoid().transpose(1,2)[...,None]
        x=x+self.lin(o.transpose(1,2).reshape(n,t,-1),a+".to_out.0"); f=k+".layers.0.1.net"
        return self.norm(x+self.lin(F.gelu(self.lin(self.norm(x,f+".0"),f+".1")),f+".4"),k+".norm")
    def __call__(self, sound):
        """The voices in (2, samples)."""
        s=torch.stft(sound,FFT,HOP,window=self.window,return_complex=True); T=s.shape[-1]; s=s.transpose(0,1).reshape(-1,T)
        x=torch.view_as_real(s[self.at]).permute(1,0,2).reshape(T,-1).split(self.sizes,-1)
        x=torch.stack([self.lin(self.norm(p,f"band_split.to_features.{i}.0"),f"band_split.to_features.{i}.1") for i,p in enumerate(x)])  # band, time, features
        for i in range(6): x=self.block(self.block(x,f"layers.{i}.0").transpose(0,1),f"layers.{i}.1").transpose(0,1)
        out=[]
        for i,p in enumerate(x):
            k=f"mask_estimators.0.to_freqs.{i}.0"; out.append(F.glu(self.lin(torch.tanh(self.lin(torch.tanh(self.lin(p,k+".0")),k+".2")),k+".4"),dim=-1))
        m=torch.view_as_complex(torch.cat(out,-1).view(T,-1,2).contiguous()).transpose(0,1)
        s=s*torch.zeros_like(s).index_add_(0,self.at,m)/self.per
        return torch.istft(s.view(-1,2,T).transpose(0,1),FFT,HOP,window=self.window,length=sound.shape[-1])

@torch.inference_mode()
def main(weights, src, out):
    dev="cuda" if torch.cuda.is_available() else "cpu"
    net=Net(torch.load(weights,map_location="cpu",weights_only=True),dev)  # weights_only: a .ckpt can hold code, and this never runs it
    a=np.memmap(src,np.float32,"r").reshape(-1,2); n=len(a); o=np.memmap(out,np.float32,"w+",shape=(n,2)); half=PIECE//2
    fade=torch.minimum(torch.arange(PIECE)+.5,PIECE-.5-torch.arange(PIECE)).to(dev)/half  # the pieces overlap by half: together they weigh 1
    starts=range(-half,n,half)
    for i,at in enumerate(starts):
        x=np.zeros((PIECE,2),np.float32); lo,hi=max(0,at),min(n,at+PIECE); x[lo-at:hi-at]=a[lo:hi]
        y=(net(torch.from_numpy(x.T).to(dev))*fade).T.float().cpu().numpy(); o[lo:hi]+=y[lo-at:hi-at]
        print((i+1)/len(starts),flush=True)
    o.flush()
    if dev=="cuda": print("vram",torch.cuda.max_memory_reserved(),file=sys.stderr)

if __name__=="__main__": main(*sys.argv[1:])
