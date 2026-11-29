"""Opt-in Gemini speech pilot, bounded PCM decoding and narration mixing."""
import os
import re
import base64
import wave
import subprocess
from pathlib import Path
import httpx
import numpy as np
from fastapi import HTTPException
from content import ai_enabled, limit_ai
from audio_engine import generate_bed, RATE

VOICES={"warm":"Kore","deep":"Charon"}

def speech_enabled(user):
    return ai_enabled(user) and bool(re.fullmatch(r"gemini-[a-zA-Z0-9.-]+tts[a-zA-Z0-9.-]*",os.getenv("GEMINI_TTS_MODEL","")))

def request_speech(script,language,voice,user):
    if not speech_enabled(user):
        raise HTTPException(403,"Speech generation is not enabled for this account")
    if voice not in VOICES or language not in ("English","Urdu") or not script.strip() or len(script)>300:
        raise HTTPException(422,"Invalid narration settings")
    limit_ai(user)
    payload={"contents":[{"parts":[{"text":f"Read only the transcript below verbatim in {language}, with a natural, clear advertising delivery. Do not add words or commentary.\nTranscript:\n{script}"}]}],
             "generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":VOICES[voice]}}}}}
    try:
        r=httpx.post("https://generativelanguage.googleapis.com/v1beta/models/"+os.environ["GEMINI_TTS_MODEL"]+":generateContent",headers={"x-goog-api-key":os.environ["GEMINI_API_KEY"]},json=payload,timeout=35)
        if r.status_code==429:
            raise HTTPException(429,"Speech provider quota reached")
        if r.status_code!=200:
            raise HTTPException(502,"Speech provider unavailable for this model or account")
        parts=r.json()["candidates"][0]["content"]["parts"]
        data=[p["inlineData"] for p in parts if "inlineData" in p]
        if len(data)!=1: raise ValueError("Unexpected audio response")
        mime=data[0].get("mimeType","").lower().replace(" ","")
        if not mime.startswith("audio/l16") or "rate=24000" not in mime:
            raise ValueError("Unsupported audio format")
        encoded=data[0]["data"]
        if len(encoded)>4_000_000: raise ValueError("Audio too large")
        pcm=base64.b64decode(encoded,validate=True)
        if not pcm or len(pcm)%2 or len(pcm)>60*RATE*2: raise ValueError("Invalid PCM")
        samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
        if np.max(np.abs(samples))<.002: raise ValueError("Silent narration")
        return samples
    except HTTPException:
        raise
    except (httpx.RequestError,ValueError,KeyError,IndexError,TypeError):
        raise HTTPException(502,"Speech generation returned no usable audio")

def write_wav(path,samples):
    with wave.open(str(path),"wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.round(np.clip(samples,-1,1)*32767).astype("<i2").tobytes())

def read_wav(path):
    with wave.open(str(path),"rb") as w:
        if w.getframerate()!=RATE or w.getnchannels()!=1 or w.getsampwidth()!=2:
            raise ValueError("Unexpected WAV format")
        return np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(np.float32)/32768

def prepare_narration(samples,root,duration):
    # Remove leading/trailing digital silence only; never truncate spoken words.
    active=np.flatnonzero(np.abs(samples)>.002)
    if not len(active): raise HTTPException(422,"Narration is silent")
    pad=int(.08*RATE)
    samples=samples[max(0,int(active[0])-pad):min(len(samples),int(active[-1])+pad+1)]
    available=int((duration-.5)*RATE)
    ratio=len(samples)/available
    if ratio>1.25:
        raise HTTPException(422,"Narration is too long. Shorten the script or extend the video.")
    if ratio>1:
        raw=root/"speech-raw.wav"
        paced=root/"speech-paced.wav"
        write_wav(raw,samples)
        subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-i",str(raw),"-af",f"atempo={min(1.25,ratio*1.02):.5f}","-ar",str(RATE),"-ac","1",str(paced)],check=True,timeout=15,capture_output=True)
        samples=read_wav(paced)
    if len(samples)>available:
        raise HTTPException(422,"Narration does not fit. Shorten the script.")
    peak=max(float(np.max(np.abs(samples))),1e-6)
    samples=samples*(.72/peak)
    edge=min(int(.02*RATE),len(samples)//2)
    if edge:
        samples[:edge]*=np.linspace(0,1,edge)
        samples[-edge:]*=np.linspace(1,0,edge)
    return samples

def mix_voiceover(video,output,samples,duration,music,volume):
    root=Path(output).parent
    narration=prepare_narration(samples,root,duration)
    count=int(duration*RATE)
    offset=int(.2*RATE)
    voice=np.zeros(count,dtype=np.float32)
    voice[offset:offset+len(narration)]=narration
    if music!="silent" and volume>0:
        bed=root/"voiceover-bed.wav"
        generate_bed(bed,music,duration,volume)
        background=read_wav(bed)
        # Duck the bed during the narration window, with short gain ramps.
        gain=np.ones(count,dtype=np.float32)
        end=offset+len(narration)
        gain[offset:end]=.25
        gain[:offset]=np.linspace(1,.25,offset)
        release=min(int(.3*RATE),count-end)
        if release:
            gain[end:end+release]=np.linspace(.25,1,release)
        voice+=background*gain
    peak=max(float(np.max(np.abs(voice))),1e-6)
    voice*=min(1,.90/peak)
    wav=root/"mixed-narration.wav"
    write_wav(wav,voice)
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-i",str(video),"-i",str(wav),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","128k","-ar","48000","-t",str(duration),"-movflags","+faststart",str(output)],check=True,timeout=20,capture_output=True)
    if not output.is_file() or not 0<output.stat().st_size<=100*1024**2:
        raise ValueError("Invalid narration export")
