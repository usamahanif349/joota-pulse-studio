import json
import shutil
import subprocess
import wave
import numpy as np
import pytest
from audio_engine import generate_bed, mux_music, RATE, STYLES

def samples(path):
    with wave.open(str(path),"rb") as w:
        assert w.getframerate()==RATE
        assert w.getnchannels()==1
        return np.frombuffer(w.readframes(w.getnframes()),dtype="<i2")

@pytest.mark.parametrize("style",list(STYLES))
def test_music_duration_fades_and_headroom(tmp_path,style):
    path=tmp_path/"bed.wav"
    generate_bed(path,style,3,100)
    pcm=samples(path)
    assert len(pcm)==3*RATE
    assert pcm[0]==0 and pcm[-1]==0
    assert 0<np.max(np.abs(pcm.astype(np.int32)))<=24000

def test_gain_and_distinct_styles(tmp_path):
    a,b,c=map(lambda x:tmp_path/x,["a.wav","b.wav","c.wav"])
    generate_bed(a,"luxury",4,100)
    generate_bed(b,"luxury",4,25)
    generate_bed(c,"energetic",4,100)
    x,y,z=[samples(p).astype(float) for p in (a,b,c)]
    assert np.sqrt(np.mean(y*y))/np.sqrt(np.mean(x*x))==pytest.approx(.25,abs=.002)
    assert not np.array_equal(x,z)

def test_zero_volume_is_silent(tmp_path):
    path=tmp_path/"silent.wav"
    generate_bed(path,"minimal",3,0)
    assert not samples(path).any()

def test_mux_produces_synchronized_h264_aac(tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg required")
    video=tmp_path/"source.mp4"
    output=tmp_path/"final.mp4"
    subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i","color=c=black:s=320x240:r=24","-t","3","-an","-c:v","libx264","-pix_fmt","yuv420p",str(video)],check=True,timeout=20)
    mux_music(video,output,"cinematic",3,35)
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(output)]))
    assert {s["codec_name"] for s in probe["streams"]}=={"h264","aac"}
    assert abs(float(probe["format"]["duration"])-3)<.1
    assert all(abs(float(s["duration"])-3)<.1 for s in probe["streams"])
