"""Original procedural instrumental beds. No sampled recordings or external music service."""
import wave
import subprocess
from pathlib import Path
import numpy as np

RATE=24000
STYLES={
    "luxury":{"bpm":88,"roots":[57,53,60,55],"quality":[0,1,0,0],"pulse":.20,"pad":.48,"drums":.07},
    "energetic":{"bpm":120,"roots":[57,60,53,55],"quality":[0,0,1,0],"pulse":.45,"pad":.24,"drums":.36},
    "minimal":{"bpm":96,"roots":[60,55,57,53],"quality":[0,0,0,1],"pulse":.23,"pad":.30,"drums":.12},
    "cinematic":{"bpm":76,"roots":[50,58,53,60],"quality":[1,0,1,0],"pulse":.17,"pad":.56,"drums":.16},
}

def hz(note):
    return 440*2**((note-69)/12)

def generate_bed(path,style,duration,volume=35):
    if style not in STYLES or not 1<=duration<=20 or not 0<=volume<=100:
        raise ValueError("Invalid music settings")
    p=STYLES[style]
    n=int(duration*RATE)
    signal=np.zeros(n,dtype=np.float32)
    beat=60/p["bpm"]
    rng=np.random.default_rng(183)
    def add(start,length,note,gain,kind):
        i=int(start*RATE)
        if i>=n or length<=0:
            return
        count=min(n-i,int(length*RATE))
        t=np.arange(count,dtype=np.float32)/RATE
        if kind=="pad":
            f=hz(note)
            tone=np.sin(2*np.pi*f*t)+.15*np.sin(2*np.pi*f*2*t)+.12*np.sin(2*np.pi*f*1.003*t)
            env=np.minimum(1,t/.18)*np.minimum(1,np.maximum(0,length-t)/.24)
        elif kind=="pluck":
            f=hz(note)
            tone=np.sin(2*np.pi*f*t)+.23*np.sin(2*np.pi*f*2*t)
            env=np.minimum(1,t/.012)*np.exp(-t/max(.08,length*.34))*np.minimum(1,np.maximum(0,length-t)/.04)
        elif kind=="kick":
            tone=np.sin(2*np.pi*(43*t+4*(1-np.exp(-t*20))))
            env=np.exp(-t*18)*np.minimum(1,t/.004)
        else:
            tone=rng.standard_normal(count).astype(np.float32)
            env=np.exp(-t*65)*np.minimum(1,t/.002)
        signal[i:i+count]+=gain*tone*env
    bars=int(np.ceil(duration/(4*beat)))
    for bar in range(bars):
        start=bar*4*beat
        root=p["roots"][bar%4]
        third=3 if p["quality"][bar%4] else 4
        chord=[root,root+third,root+7,root+12]
        for note in chord:
            add(start,4*beat,note,p["pad"]*.25,"pad")
        for j,offset in enumerate((0,.5,1.5,2,3,3.5)):
            add(start+offset*beat,beat*.7,chord[(j+bar)%4]+12,p["pulse"]*.27,"pluck")
        for j in (0,2):
            add(start+j*beat,beat*.65,root-12,p["pulse"]*.42,"pluck")
            add(start+j*beat,.23,0,p["drums"],"kick")
        for j in (1,1.5,3,3.5):
            add(start+j*beat,.07,0,p["drums"]*.12,"hat")
    # Peak headroom, user gain, and smooth edges. No clipping.
    peak=max(float(np.max(np.abs(signal))),1e-6)
    signal*=min(1,.72/peak)*(volume/100)
    fade=min(int(.45*RATE),n//2)
    signal[:fade]*=np.linspace(0,1,fade,dtype=np.float32)
    signal[-fade:]*=np.linspace(1,0,fade,dtype=np.float32)
    pcm=np.round(np.clip(signal,-1,1)*32767).astype("<i2")
    with wave.open(str(path),"wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())

def mux_music(video,output,style,duration,volume):
    wav=Path(output).with_name("studio-bed.wav")
    generate_bed(wav,style,duration,volume)
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",
                    "-i",str(video),"-i",str(wav),"-map","0:v:0","-map","1:a:0",
                    "-c:v","copy","-c:a","aac","-b:a","96k","-ar","48000",
                    "-t",str(duration),"-movflags","+faststart",str(output)],
                   check=True,timeout=20,capture_output=True)
    if not output.is_file() or not 0<output.stat().st_size<=100*1024**2:
        raise ValueError("Invalid audio export")
