"""The fireworks of scene 6 as data for the soundtrack: replays the random show of scenes/scene_06_market_cafe.py without Blender.

    py -3 tools/firework_show.py        # -> core/firework_show.json [{i, f (scene frame of the burst), kind, I, big, c (position)}]

Prints "match True" when the frames are the same as in render/audio/motion_cues.json (every rocket starts 26 frames before its burst)."""
import sys
sys.path.insert(0, ".")
import re,json,numpy as np,types,sys,textwrap
src=open('scenes/scene_06_market_cafe.py',encoding='utf-8').read()
kinds=re.search(r'^FW_KINDS = .*$',src,re.M).group(0)
pal=re.search(r'^FW_COLORS = \[.*?\]\s*$',src,re.M|re.S).group(0)
show=re.search(r'^def fw_show\(.*?(?=^def )',src,re.M|re.S).group(0)
loop=re.search(r'^    frng = np\.random\.default_rng\(66\).*?(?=^    print\(f"\[S06\] fireworks)',src,re.M|re.S).group(0)
print(re.findall(r'^\s+last = .*$',src,re.M),file=sys.stderr)
ev=[];
class Tm: 
    def add_event(self,k,t,dur=None): pass
g=dict(np=np,fw_burst=lambda *a,**k:None,fw_rocket=lambda *a,**k:None,timing=Tm(),col_fx=None,last=1990)
exec(kinds,g);exec(pal,g);exec(show,g)
orig=g['fw_show']
def rec(col,rng,k,t,kind,c,I,big=False,rad_cap=None):
    ev.append(dict(i=k,f=int(t),kind=kind,I=round(I,3),big=bool(big),c=[round(v,2) for v in c])); return orig(col,rng,k,t,kind,c,I,big=big,rad_cap=rad_cap)
g['fw_show']=rec
exec("def run():\n"+loop,g); g['run']()
c=json.load(open('render/audio/motion_cues.json'))['06_Market_Cafe']
from core import timing
o=timing.master_start('06_Market_Cafe')-1
real=[int(e['frame'])-o for e in c['events'] if e['kind']=='firework']
print("match",[e['f'] for e in ev]==real,len(ev),len(real))
from collections import Counter;print(Counter(e['kind'] for e in ev),sum(e['big'] for e in ev))
json.dump(ev,open('core/firework_show.json','w'),indent=0)
