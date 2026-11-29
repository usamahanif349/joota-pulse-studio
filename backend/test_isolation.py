from PIL import Image, ImageDraw
import pytest
from isolation import fingerprint, apply_mask, isolate

def test_duplicate_pixels_across_file_encodings(tmp_path):
    image=Image.new("RGB",(80,60),"white")
    ImageDraw.Draw(image).rectangle((15,20,60,40),fill="black")
    a,b=tmp_path/"a.png",tmp_path/"b.bmp"
    image.save(a)
    image.save(b)
    with Image.open(a) as x,Image.open(b) as y:
        assert fingerprint(x)==fingerprint(y)
    image.putpixel((0,0),(0,0,0))
    with Image.open(a) as x:
        assert fingerprint(x)!=fingerprint(image)

def test_mask_preserves_foreground_and_crops():
    image=Image.new("RGB",(100,100),"red")
    mask=Image.new("L",(100,100),0)
    ImageDraw.Draw(mask).rectangle((20,25,79,74),fill=255)
    out=apply_mask(image,mask)
    assert out.size==(60,50)
    assert out.getpixel((20,20))==(255,0,0,255)

@pytest.mark.parametrize("value",[0,255])
def test_uncertain_masks_rejected(value):
    with pytest.raises(ValueError):
        apply_mask(Image.new("RGB",(100,100)),Image.new("L",(100,100),value))

def test_existing_alpha_preserved_without_inference():
    image=Image.new("RGBA",(100,100))
    ImageDraw.Draw(image).rectangle((20,25,79,74),fill=(10,20,30,255))
    out=isolate(image)
    assert out.size==(60,50)
    assert out.getpixel((20,20))==(10,20,30,255)
