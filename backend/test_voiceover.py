import base64
import json
import shutil
import subprocess
from unittest.mock import MagicMock,patch
from uuid import uuid4
import numpy as np
import pytest
from fastapi import HTTPException
import voiceover
import rendering

def tone(seconds):
    return (.2*np.sin(2*np.pi*220*np.arange(int(seconds*voiceover.RATE))/voiceover.RATE)).astype(np.float32)

def test_speech_disabled_without_model(monkeypatch):
    monkeypatch.delenv("GEMINI_TTS_MODEL",raising=False)
    with patch("voiceover.ai_enabled",return_value=True):
        assert not voiceover.speech_enabled("user")

def test_speech_requires_consent_before_any_render():
    brief=rendering.RenderBrief(product_id=uuid4(),image_ids=[uuid4()],narration="Discover this shoe.",authorized=True)
    with patch("rendering.enabled",return_value=True),patch("rendering.speech_enabled",return_value=True),patch("rendering.owned") as owned:
        with pytest.raises(HTTPException) as exc:
            rendering.create_video(brief,"user")
        assert exc.value.status_code==422
        owned.assert_not_called()

def test_gemini_pcm_decoding(monkeypatch):
    monkeypatch.setenv("GEMINI_TTS_MODEL","gemini-2.5-flash-preview-tts")
    monkeypatch.setenv("GEMINI_API_KEY","fake")
    pcm=(tone(1)*32767).astype("<i2").tobytes()
    r=MagicMock(status_code=200)
    r.json.return_value={"candidates":[{"content":{"parts":[{"inlineData":{"mimeType":"audio/L16;codec=pcm;rate=24000","data":base64.b64encode(pcm).decode()}}]}}]}
    with patch("voiceover.ai_enabled",return_value=True),patch("voiceover.limit_ai"),patch("voiceover.httpx.post",return_value=r) as post:
        result=voiceover.request_speech("Discover the collection.","English","warm","user")
        assert len(result)==voiceover.RATE
        assert post.call_args.kwargs["json"]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"]=="Kore"

def test_overlong_speech_rejected(tmp_path):
    with pytest.raises(HTTPException) as exc:
        voiceover.prepare_narration(tone(10),tmp_path,3)
    assert exc.value.status_code==422

def test_silent_speech_rejected(tmp_path):
    with pytest.raises(HTTPException):
        voiceover.prepare_narration(np.zeros(voiceover.RATE),tmp_path,3)

def test_voice_and_music_export(tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg required")
    source=tmp_path/"source.mp4"
    final=tmp_path/"final.mp4"
    subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i","color=c=black:s=320x240:r=24","-t","3","-an","-c:v","libx264","-pix_fmt","yuv420p",str(source)],check=True,timeout=20)
    voiceover.mix_voiceover(source,final,tone(1.8),3,"minimal",50)
    mix=voiceover.read_wav(tmp_path/"mixed-narration.wav")
    assert len(mix)==3*voiceover.RATE
    assert np.max(np.abs(mix))<=.91
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(final)]))
    assert {s["codec_name"] for s in probe["streams"]}=={"h264","aac"}
    assert abs(float(probe["format"]["duration"])-3)<.1
