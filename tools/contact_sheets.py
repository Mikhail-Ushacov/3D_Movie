"""Contact sheets (4x3 stills with frame number + shot name) from a folder of rc.py renders.

    blender -b film_copy.blend --python tools/rc.py -- OUT 640x360 02:13,243,483 ...      # one still per frame (names NN_FFFFF.png)
    py -3 tools/contact_sheets.py OUT                                                       # -> OUT/../sheet_NN_P.jpg
"""
import sys, glob, os, json
from PIL import Image, ImageDraw
D=sys.argv[1]
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cues=json.load(open(os.path.join(ROOT,"render","audio","motion_cues.json")))
names={s[:2]:dict((int(a),b) for a,b in v['markers']) for s,v in cues.items()}
for pre in sorted({os.path.basename(p)[:2] for p in glob.glob(D+"/*.png") if os.path.basename(p)[2]=="_" and os.path.basename(p)[:2].isdigit()}):
    fs=sorted(glob.glob(f"{D}/{pre}_*.png"))
    per=12
    for pg in range(0,len(fs),per):
        part=fs[pg:pg+per]
        W,H=480,270
        sheet=Image.new("RGB",(W*4,H*3),(20,20,20))
        for i,p in enumerate(part):
            im=Image.open(p).convert("RGB").resize((W,H))
            fr=int(os.path.basename(p)[3:8])
            d=ImageDraw.Draw(im)
            m=[(a,b) for a,b in names[pre].items() if a<=fr]
            nm=max(m)[1] if m else ""
            d.rectangle([0,0,W,18],fill=(0,0,0))
            d.text((4,3),f"S{pre} f{fr}  {nm}",fill=(255,255,0))
            sheet.paste(im,((i%4)*W,(i//4)*H))
        out=f"{D}/../sheet_{pre}_{pg//per+1}.jpg"
        sheet.save(out,quality=82); print(out)
