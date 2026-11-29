"""CPU-only U2NETP foreground segmentation. Run in a short-lived subprocess."""
import hashlib
import sys
from pathlib import Path
from PIL import Image, ImageOps, ImageChops

MODEL=Path("/opt/studio-models/u2netp.onnx")

def fingerprint(image):
    # Identical decoded pixels, including alpha, are duplicates even across file formats.
    rgba=ImageOps.exif_transpose(image).convert("RGBA")
    h=hashlib.sha256(str(rgba.size).encode())
    h.update(rgba.tobytes())
    return h.hexdigest()

def existing_alpha(image):
    return image.getchannel("A").getextrema()[0]<240

def apply_mask(image,mask):
    image=image.convert("RGBA")
    mask=mask.convert("L").resize(image.size,Image.Resampling.LANCZOS)
    # Do not erase the whole product or pass an effectively empty foreground.
    hist=mask.histogram()
    coverage=sum(hist[128:])/max(1,image.width*image.height)
    if not 0.025<=coverage<=0.97:
        raise ValueError("Uncertain foreground mask")
    image.putalpha(ImageChops.multiply(image.getchannel("A"),mask))
    box=image.getchannel("A").point(lambda p:255 if p>=32 else 0).getbbox()
    if not box:
        raise ValueError("No foreground")
    return image.crop(box)

def isolate(image):
    import numpy as np
    import onnxruntime as ort
    image=image.convert("RGBA")
    if existing_alpha(image):
        box=image.getchannel("A").getbbox()
        if not box:
            raise ValueError("Empty transparent image")
        return image.crop(box)
    image.thumbnail((1600,1600),Image.Resampling.LANCZOS)
    rgb=np.asarray(image.convert("RGB").resize((320,320),Image.Resampling.LANCZOS),dtype=np.float32)
    rgb/=max(float(rgb.max()),1e-6)
    rgb=(rgb-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32)
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=2
    opts.inter_op_num_threads=1
    opts.enable_cpu_mem_arena=False
    session=ort.InferenceSession(str(MODEL),sess_options=opts,providers=["CPUExecutionProvider"])
    pred=session.run(None,{session.get_inputs()[0].name:rgb.transpose(2,0,1)[None]})[0][0,0]
    lo,hi=float(pred.min()),float(pred.max())
    if not np.isfinite(pred).all() or hi-lo<1e-5:
        raise ValueError("Uncertain foreground mask")
    mask=Image.fromarray(np.clip((pred-lo)/(hi-lo)*255,0,255).astype(np.uint8))
    return apply_mask(image,mask)

if __name__=="__main__":
    Image.MAX_IMAGE_PIXELS=24_000_000
    with Image.open(sys.argv[1]) as source:
        if source.width*source.height>24_000_000:
            raise ValueError("Image too large")
        result=isolate(ImageOps.exif_transpose(source))
        result.save(sys.argv[2],"PNG")
