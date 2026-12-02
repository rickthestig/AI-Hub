"""The installable app's icons (server.py's app manifest lists them, static/sw.js shows one on each alert): the tab icon's design
(static/favicon.svg, three spokes from a hub on a rounded green square) drawn as PNGs the first time each is asked for, then kept for the
life of the process. Drawn here instead of kept as image files, with no imaging library: anti-aliased signed distances, about a second for
each large one."""
import math, struct, zlib
from functools import lru_cache
GREEN=(0x1e,0x7a,0x4c); WHITE=(255,255,255)
SPOKES=(((16,18.4),(16,8.9)),((16,18.4),(24.2,23.1)),((16,18.4),(7.8,23.1)))   # favicon.svg's 32-unit grid
DOTS=(((16,18.4),4),((16,8.9),3.2),((24.2,23.1),3.2),((7.8,23.1),3.2))
ICONS={'icon-192.png':(192,False),'icon-512.png':(512,False),'icon-maskable-512.png':(512,True)}   # name: (size, maskable: green to the edges, the hub inside the safe circle)

def _spoke(px,py,a,b):
 ax,ay=a; bx,by=b; dx,dy=bx-ax,by-ay
 t=max(0,min(1,((px-ax)*dx+(py-ay)*dy)/(dx*dx+dy*dy)))
 return math.hypot(px-ax-t*dx,py-ay-t*dy)-1.2

def _hub(px,py):
 """Distance from (px,py) to the white hub shape: negative inside."""
 d=min(_spoke(px,py,a,b) for a,b in SPOKES)
 return min(d,min(math.hypot(px-cx,py-cy)-r for (cx,cy),r in DOTS))

def _square(px,py,r=8):
 """Distance to the rounded square that fills the grid: negative inside."""
 qx=abs(px-16)-(16-r); qy=abs(py-16)-(16-r)
 return math.hypot(max(qx,0),max(qy,0))+min(max(qx,qy),0)-r

def _chunk(kind,data): return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)

@lru_cache(maxsize=None)
def app_icon(name):
 """The PNG bytes of one icon in ICONS (KeyError for any other name)."""
 size,maskable=ICONS[name]; unit=32/size; scale=0.75 if maskable else 1.0; rows=[]
 for y in range(size):
  row=bytearray(b'\0')
  for x in range(size):
   px,py=(x+.5)*unit,(y+.5)*unit
   cover=1.0 if maskable else max(0,min(1,.5-_square(px,py)/unit))
   white=max(0,min(1,.5-_hub(16+(px-16)/scale,16+(py-16)/scale)*scale/unit)) if cover else 0
   row+=bytes([round(g*(1-white)+w*white) for g,w in zip(GREEN,WHITE)]+[round(255*cover)])
  rows.append(bytes(row))
 return (b'\x89PNG\r\n\x1a\n'+_chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,6,0,0,0))+_chunk(b'IDAT',zlib.compress(b''.join(rows),9))
         +_chunk(b'IEND',b''))
