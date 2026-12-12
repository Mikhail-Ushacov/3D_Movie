import sys, glob, os
from PIL import Image
d, cols = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2
fs = sorted(f for f in glob.glob(d + '/*.png') if 'sheet' not in f)
ims = [Image.open(f) for f in fs]
w, h = 480, 270
rows = (len(ims) + cols - 1) // cols
W = Image.new('RGB', (w * cols, h * rows))
for i, im in enumerate(ims):
    W.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
W.save(d + '/sheet.png')
