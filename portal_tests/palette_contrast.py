"""Builds static/palettes.css (the portal's colour themes) and checks WCAG contrast.

Three collections of palettes: the 9 "Japanese gradient vol 1" ones, 20 more from a set of "textured gradients" and 4 from a
second set of textured gradients (zahragr8r's, Dec 2026). Separately, 25 textures (hatching, halftone, dither, bokeh and so on) that any palette can show behind the page, in the palette's own colours, or none (the
default). The texture layer is <div class="hub-texture"> in the portal pages; static/js/theme-boot.js sets the choices on <html>.

Run from the repository root: python portal_tests/palette_contrast.py [static/palettes.css]
Each palette retints the surfaces of style.css's dark and light schemes a little and works out an accent for each scheme that keeps
4.5:1 for accent text on every surface and for button text on the accent; body text keeps 7:1 and muted text 4.5:1. Under each palette a
texture is as strong as it can be while body and muted text still keep 7:1 and 4.5:1 on the page background with the palette's
brightest (dark scheme) or darkest (light scheme) colour fully under them, whichever texture it is; Subtle uses 70% of that. See-through
panels (html[data-glass], hub 1.77.0) let the page show through the sidebar, panels, tiles and pop-ups at three levels, each capped per
palette and scheme so that text on them keeps those targets (and second-level and status text 4.5:1) whatever is behind them. Exit status
1 if any pair falls below its target. The base surface and text colours below are style.css's; keep them in step if that file changes them."""
import sys
import colorsys
from functools import lru_cache
import random
LIGHT_BASE={'violet':1,'peach':0,'sakura':0,'lagoon':0,'sunflower':4,'bamboo':1,'camellia':3,'orchid':1,'star':1}
P = {  # id: (name, stops, accent-hue index, deep tint index, light tint index, wash indexes)
 'violet':  ('Violet Daybreak', ['#180D5A','#4E27B2','#C469CC','#F19D9C','#B22F68'], 2, 0, 2, (1,2,3)),
 'peach':   ('Peach Sunrise',   ['#C637A0','#FB81A2','#FFDAB0','#F79D67','#C6382A'], 1, 0, 3, (0,1,3)),
 'sakura':  ('Sakura Pond',     ['#F460A3','#FFAFC8','#FBEBEA','#7AD8BB','#13786E'], 0, 4, 1, (0,1,3)),
 'lagoon':  ('Lagoon Morning',  ['#2568CE','#6CCCED','#CBFAF0','#39CDC2','#004C8D'], 1, 4, 1, (0,1,3)),
 'sunflower':('Sunflower Noon', ['#FFF5CA','#FFE46D','#FFB924','#F27F01','#C34706'], 2, 4, 1, (1,2,3)),
 'bamboo':  ('Bamboo Light',    ['#015036','#539859','#DDE793','#7BBE50','#04463F'], 3, 4, 2, (1,2,3)),
 'camellia':('Camellia Dusk',   ['#9674C9','#EE77A4','#FF9B6D','#DC332F','#740024'], 1, 4, 2, (0,1,2)),
 'orchid':  ('Orchid Twilight', ['#440F6C','#9F0E99','#F34297','#FC8878','#612599'], 2, 0, 2, (1,2,3)),
 'star':    ('Star River',      ['#091131','#2C2C84','#ACA0E5','#3B4B95','#091741'], 2, 1, 2, (1,2,3)),
}
# More gradients: colours sampled from the 20 textured gradients (their textures are below, free to use with any palette).
LIGHT_BASE.update({'indigo':1,'cedar':2,'moonhaze':0,'kyoto':4,'harbor':1,'moss':2,'yuzu':4,'aurora':2,'sage':4,'kelp':1,'lowtide':2,
                   'fuji':4,'snow':3,'lantern':0,'tottori':4,'autumn':2,'persimmon':4,'plumember':1,'shrine':2,'redhorizon':2})
P.update({
 'indigo':    ('Indigo Hour',    ['#23284E','#403C6E','#826897','#DCA29E','#F4C99E'], 3, 0, 4, (1,2,3)),
 'cedar':     ('Cedar Smoke',    ['#1E1A17','#3A312A','#685C50','#A09486','#CEC6B9'], 3, 0, 4, (2,3,4)),
 'moonhaze':  ('Moon Haze',      ['#3A404E','#A19E99','#E1D8C7','#747883','#222836'], 2, 4, 2, (0,2,3)),
 'kyoto':     ('Kyoto Dusk',     ['#0B1634','#1E3C6E','#8294A8','#EBAE7F','#E76C28'], 4, 0, 3, (1,3,4)),
 'harbor':    ('Harbor Dawn',    ['#0F1A30','#253952','#61687B','#B18886','#D9AB9E'], 4, 0, 4, (1,3,4)),
 'moss':      ('Moss Light',     ['#DFE3D4','#A7B79C','#5E765E','#223225','#080D09'], 1, 3, 0, (0,1,2)),
 'yuzu':      ('Yuzu Grove',     ['#F3EFD2','#E8DEA1','#CEC76F','#99A455','#5C6E3C'], 2, 4, 1, (1,2,3)),
 'aurora':    ('Aurora Field',   ['#89AEDB','#9AC79E','#487F48','#0F271A','#060807'], 1, 3, 1, (0,1,2)),
 'sage':      ('Sage Horizon',   ['#0E1A32','#2B4872','#7CA0C4','#9DBB87','#6F9558'], 3, 0, 3, (1,2,3)),
 'kelp':      ('Kelp Forest',    ['#08130F','#15342F','#52664D','#A5A46E','#E3D7A3'], 3, 1, 4, (2,3,4)),
 'lowtide':   ('Low Tide',       ['#C9D5C7','#87B1AD','#3D767D','#173D4A','#091A24'], 1, 4, 0, (1,2,3)),
 'fuji':      ('Fuji Morning',   ['#F4EAE1','#ECC8B8','#C0B6BE','#7A89A8','#3E4F7A'], 1, 4, 1, (1,2,3)),
 'snow':      ('Snow Country',   ['#D6D9DE','#C6CDD5','#9BA2AC','#595F6B','#252932'], 1, 4, 0, (1,2,3)),
 'lantern':   ('Lantern Dusk',   ['#28334F','#656379','#C1AC99','#BEA6A4','#8F939E'], 2, 0, 2, (1,2,3)),
 'tottori':   ('Tottori Dunes',  ['#1A2B49','#486285','#B2B4AF','#CDA371','#A8733F'], 3, 0, 3, (1,3,4)),
 'autumn':    ('Autumn Ridge',   ['#24150E','#5D2E1C','#A45630','#D38D5C','#EAC18D'], 3, 0, 4, (2,3,4)),
 'persimmon': ('Persimmon Haze', ['#C3CCD3','#D3BFB8','#E0A690','#E28157','#D55530'], 3, 4, 1, (2,3,4)),
 'plumember': ('Plum Ember',     ['#290E15','#8F302A','#BC866C','#8CBBC3','#D9D3DD'], 2, 0, 4, (1,2,3)),
 'shrine':    ('Shrine Gate',    ['#10121E','#2D1827','#7C2D32','#C57B72','#E2D3CE'], 3, 1, 4, (1,2,3)),
 'redhorizon':('Red Horizon',    ['#0B0B0B','#7A2721','#D7585F','#EEB0BD','#C2C7CD'], 2, 1, 3, (1,2,3)),
})
# A second set of textured gradients: colours sampled from the pictures (approximate), dark to light. The other six in that set were
# left out as near copies of Moon Haze, Cedar Smoke, Kyoto Dusk, Harbor Dawn, Moss Light and Low Tide.
LIGHT_BASE.update({'ember':2,'bloom':1,'dune':1,'lilac':1})
P.update({
 'ember':     ('Ember Rain',     ['#110A12','#4A1831','#B23A3B','#F08A4A','#FFF9EF'], 3, 0, 3, (1,2,3)),
 'bloom':     ('Signal Bloom',   ['#101727','#3A3F90','#A05CA7','#F28FA1','#FFFAF5'], 3, 0, 3, (1,2,3)),
 'dune':      ('Satin Dune',     ['#2B1E16','#8C5B3D','#D9A27B','#F2DCC4','#FFFEFC'], 2, 0, 3, (1,2,3)),
 'lilac':     ('Lilac Tide',     ['#2A234F','#6C5BA9','#C69BC9','#F2C3A9','#FEF7EE'], 2, 0, 2, (1,2,3)),
})
# Least saturation for the accent's starting colour (dark scheme, light scheme), for palettes whose stops are close to grey, so that
# buttons and links don't read as disabled. The hue stays the palette's.
SAT={'cedar':(.35,.35),'moss':(.3,.3),'snow':(.3,.25),'lantern':(.45,0),'kelp':(.35,0),'lowtide':(.3,0),'moonhaze':(.2,0)}
# Default (no data-palette): the texture takes style.css's own accent greens.
DEFAULT_STOPS=['#0f2a1c','#166640','#1e7a4c','#a7e8c3','#c4f5d8']
def rgb(h): h=h.lstrip('#'); return tuple(int(h[i:i+2],16) for i in (0,2,4))
def hx(c): return '#%02x%02x%02x'%tuple(max(0,min(255,round(v))) for v in c)
@lru_cache(maxsize=None)
def mix(a,b,t): a,b=rgb(a),rgb(b); return hx(tuple(a[i]*(1-t)+b[i]*t for i in range(3)))
@lru_cache(maxsize=None)
def lum(h):
    def ch(v): v/=255; return v/12.92 if v<=.03928 else ((v+.055)/1.055)**2.4
    r,g,b=rgb(h); return .2126*ch(r)+.7152*ch(g)+.0722*ch(b)
@lru_cache(maxsize=None)
def cr(a,b): la,lb=sorted((lum(a),lum(b)),reverse=True); return (la+.05)/(lb+.05)
def shade(c,dl):
    r,g,b=(v/255 for v in rgb(c)); h,l,s=colorsys.rgb_to_hls(r,g,b); l=max(0,min(1,l+dl))
    return hx(tuple(v*255 for v in colorsys.hls_to_rgb(h,l,s)))
def sat(c,least):
    """c with its saturation raised to at least `least`, keeping hue and lightness."""
    r,g,b=(v/255 for v in rgb(c)); h,l,s=colorsys.rgb_to_hls(r,g,b)
    if s>=least: return c
    return hx(tuple(v*255 for v in colorsys.hls_to_rgb(h,l,least)))
def toward(c, target, need, against):
    """Lighten (target white) or darken (target black) c, keeping its hue and saturation, until its contrast with every colour in
    `against` is at least need."""
    sign=1 if target=='#ffffff' else -1
    for i in range(0,101):
        x=shade(c,sign*i/100)
        if all(cr(x,a)>=need for a in against): return x
    return target

# ---- Textures. Each is a mask (alpha only): an SVG tile, or a CSS gradient. The colour comes from the palette's gradient (--tx-ink), so
# every texture works with every palette. static/app.js lists the same ids, in the same order, with these names.
# Many are a tall tile that repeats across the page only: its marks shrink or thin out from the top down, so the pattern itself fades
# like a textured gradient, over TALL pixels.
TALL=640
def num(x):
    s=f'{x:.2f}'.rstrip('0').rstrip('.')
    if s in ('-0',''): s='0'
    return s.replace('0.','.',1) if s.startswith('0.') else s.replace('-0.','-.',1)
def tone(y): return .85*max(0.0,1-y/TALL)**.9
def svg(w,h,body): return f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}'>{body}</svg>"
def url(s): return 'url("data:image/svg+xml,'+s.replace('%','%25').replace('#','%23').replace('<','%3C').replace('>','%3E').replace('"','%22')+'")'
def tall(w,body): return url(svg(w,TALL,body)),f'{w}px {TALL}px','repeat-x'
def tile(w,h,body): return url(svg(w,h,body)),f'{w}px {h}px','repeat'
def by_level(rows):
    """[(level, path data)] -> {level: joined path data}, so marks of one size share one path."""
    g={}
    for k,d in rows: g.setdefault(k,[]).append(d)
    return {k:''.join(v) for k,v in g.items()}
def dots(rows):
    """Round dots as zero-length strokes with round caps: [(radius, x, y)]; one path per radius."""
    g=by_level([(round(r*4)/4,f'M{num(x)} {num(y)}h0') for r,x,y in rows if r>=.3])
    return "<g stroke='#000' stroke-linecap='round'>"+''.join(f"<path stroke-width='{num(2*r)}' d='{d}'/>" for r,d in g.items())+'</g>'
def hatching(p=11):
    a=''.join(f'M-1 {y+p+1}L{p+1} {y-1}' for y in range(0,TALL,p) if tone(y+p/2)>.03)
    b=''.join(f'M-1 {y-1}L{p+1} {y+p+1}' for y in range(0,TALL,p) if tone(y+p/2)>.5)
    return tall(p,f"<path d='{a}{b}' stroke='#000' stroke-width='1.1'/>")
def flow(p=12):
    g=by_level([(round(.3+1.3*tone(y),1),f'M0 {y}c16-5 32-5 48 0s32 5 48 0') for y in range(p//2,TALL,p) if tone(y)>.03])
    return tall(96,"<g fill='none' stroke='#000'>"+''.join(f"<path stroke-width='{num(w)}' d='{d}'/>" for w,d in g.items())+'</g>')
def grain():
    return tile(240,240,"<filter id='f' x='0' y='0' width='1' height='1'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' "
                "stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 2.4 -1'/></filter>"
                "<rect width='240' height='240' filter='url(#f)'/>")
def digits(p=10,cols=8):
    rnd=random.Random(4); ramp='1742359680'; rows=[]
    for y in range(0,TALL,p):
        t=tone(y+p/2); xs=[]; cs=''
        for c in range(cols):
            v=t*11-1+rnd.uniform(-1.6,1.6)
            if v>=0: xs.append(str(c*p+2)); cs+=ramp[min(9,int(v))]
        if cs: rows.append(f"<text x='{' '.join(xs)}' y='{y+8}'>{cs}</text>")
    return tall(p*cols,"<g font-family='monospace' font-size='9'>"+''.join(rows)+'</g>')
def rings(p=13):
    c=''.join(f"<circle cx='{num(p/2)}' cy='{num(y+p/2)}' r='{num(.6+5*tone(y+p/2))}'/>" for y in range(0,TALL,p) if tone(y+p/2)>.03)
    return tall(p,f"<g fill='none' stroke='#000' stroke-width='1.1'>{c}</g>")
def engraving(p=9):
    a=''.join(f'M0 {num(y+p/2)}h{p}' for y in range(0,TALL,p) if tone(y)>.03)
    b=''.join(f'M-1 {y+p+1}L{p+1} {y-1}' for y in range(0,TALL,p) if tone(y)>.35)
    c=''.join(f'M-1 {y-1}L{p+1} {y+p+1}' for y in range(0,TALL,p) if tone(y)>.62)
    return tall(p,f"<path d='{a}{b}{c}' stroke='#000' stroke-width='.75'/>")
def triangles(p=10):
    d=''
    for y in range(0,TALL,p):
        s=.8+7*tone(y+p/2); h=s*.866; cy=y+p/2
        if tone(y+p/2)>.03: d+=f'M{num(p/2-s/2)} {num(cy+h/3)}h{num(s)}l{num(-s/2)} {num(-h)}z'
    return tall(p,f"<path d='{d}'/>")
def led(p=13):
    r=''.join(f"<rect x='2' y='{y+2}' width='{p-4}' height='{p-4}' rx='2' fill-opacity='{num(tone(y+p/2)*.85)}'/>"
              for y in range(0,TALL,p) if tone(y+p/2)*.85>.05)
    return tall(p,r)
def hexdots(p=13):
    rows=[]; dy=p*.866; k=0; y=dy/2
    while y<TALL:
        r=.5+4.3*tone(y)
        if tone(y)>.03: rows+= [(r,p/2,y)] if k%2 else [(r,0,y),(r,p,y)]
        k+=1; y+=dy
    return tall(p,dots(rows))
def fluted(p=14):
    return ('linear-gradient(90deg,rgb(0 0 0/.12),#000 36%,rgb(0 0 0/.5) 50%,rgb(0 0 0/.04) 58%,rgb(0 0 0/.28))',f'{p}px 100%','repeat')
def waves(p=14):
    return tile(56,p,f"<path d='M0 {p/2:g}c7-5 21-5 28 0s21 5 28 0' fill='none' stroke='#000' stroke-width='1.1'/>")
def contours():
    return tile(900,900,"<filter id='f' x='0' y='0' width='1' height='1'><feTurbulence type='fractalNoise' baseFrequency='.0032' numOctaves='3' "
                "stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 3 -1'/><feComponentTransfer><feFuncA "
                "type='discrete' tableValues='"+' '.join(['0','0','0','0','0','1']*8)+"'/></feComponentTransfer></filter>"
                "<rect width='900' height='900' filter='url(#f)'/>")
def ascii_(pw=7,ph=12,cols=8):
    rnd=random.Random(13); ramp=' .:-=+*#%@'; rows=[]
    for y in range(0,TALL,ph):
        t=tone(y+ph/2); xs=[]; cs=''
        for c in range(cols):
            v=int(t*10.5+rnd.uniform(-1.4,1.4))
            if v>=1: xs.append(str(c*pw)); cs+=ramp[min(9,v)]
        if cs: rows.append(f"<text x='{' '.join(xs)}' y='{y+10}'>{cs}</text>")
    return tall(pw*cols,"<g font-family='monospace' font-size='11'>"+''.join(rows)+'</g>')
def braille(p=7):
    rnd=random.Random(21); rows=[]; cw,chh=2*p+6,4*p+6
    for y0 in range(0,TALL,chh):
        for c in range(3):
            for i in range(2):
                for j in range(4):
                    y=y0+3.5+j*p
                    if rnd.random()<tone(y)*1.05: rows.append((1.5,c*cw+3.5+i*p,y))
    return tall(3*cw,dots(rows))
def mezzotint():
    return tile(200,200,"<filter id='f' x='0' y='0' width='1' height='1'><feTurbulence type='fractalNoise' baseFrequency='.28' numOctaves='1' "
                "stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 7 -3.9'/></filter>"
                "<rect width='200' height='200' filter='url(#f)'/>")
def diamonds(p=13):
    d=''.join(f'M{num(p/2)} {num(y+p/2-s)}l{num(s)} {num(s)} {num(-s)} {num(s)} {num(-s)} {num(-s)}z'
              for y in range(0,TALL,p) for s in [.6+5.6*tone(y+p/2)] if tone(y+p/2)>.03)
    return tall(p,f"<path d='{d}'/>")
BAYER=[[0,32,8,40,2,34,10,42],[48,16,56,24,50,18,58,26],[12,44,4,36,14,46,6,38],[60,28,52,20,62,30,54,22],
       [3,35,11,43,1,33,9,41],[51,19,59,27,49,17,57,25],[15,47,7,39,13,45,5,37],[63,31,55,23,61,29,53,21]]
def cells(p,on):
    """Square cells as butt-capped strokes, runs merged: on(row, col) -> filled?"""
    d=''
    for r in range(TALL//p):
        c=0; cols=on.cols
        while c<cols:
            if on(r,c):
                e=c
                while e+1<cols and on(r,e+1): e+=1
                d+=f'M{c*p} {num(r*p+p/2)}h{(e-c+1)*p}'; c=e+1
            else: c+=1
    return f"<path d='{d}' stroke='#000' stroke-width='{p}'/>"
def bayer(p=5):
    def on(r,c): return (BAYER[r%8][c%8]+.5)/64<tone(r*p+p/2)*.8
    on.cols=8
    return tall(8*p,cells(p,on))
def pixels(p=10):
    rnd=random.Random(9); cols=6; grid=[[rnd.random() for _ in range(cols)] for _ in range(TALL//p)]
    def on(r,c): return grid[r][c]<(tone(r*p+p/2)*.75)**1.15
    on.cols=cols
    return tall(cols*p,cells(p,on))
def scanlines(p=10):
    return tile(p,4,"<rect x='.5' width='2.6' height='3'/><rect x='3.7' width='2.6' height='3' fill-opacity='.6'/>"
                "<rect x='6.9' width='2.6' height='3' fill-opacity='.8'/>")
def halftone(p=14):
    rows=[]; w=20; k=0
    for y in range(5,TALL,10):
        r=.4+6.8*tone(y)
        if tone(y)>.03: rows+= [(r,w/2,y)] if k%2 else [(r,0,y),(r,w,y)]
        k+=1
    return tall(w,dots(rows))
# From the second set of textured gradients, redrawn as our own masks.
def voronoi(w=192,cell=24):
    """Voronoi mosaic: cell outlines round jittered points, the lines thinning out from the top down. Points repeat a tile's width to
    each side, so the cells meet across the seam."""
    rnd=random.Random(31); pts=[]
    for y in range(cell//2,TALL+cell,cell):
        for x in range(cell//2,w,cell): pts.append((x+rnd.uniform(-.42,.42)*cell,y+rnd.uniform(-.42,.42)*cell))
    allp=[(x+dx,y) for x,y in pts for dx in (-w,0,w)]
    rows=[]
    for (px,py) in pts:
        t=tone(py)
        if t<=.03: continue
        poly=[(px-2*cell,py-2*cell),(px+2*cell,py-2*cell),(px+2*cell,py+2*cell),(px-2*cell,py+2*cell)]
        for (qx,qy) in allp:
            if (qx,qy)==(px,py) or abs(qx-px)>3*cell or abs(qy-py)>3*cell: continue
            # keep the side nearer p: (v-m).(q-p) <= 0, m the midpoint
            mx,my,nx,ny=(px+qx)/2,(py+qy)/2,qx-px,qy-py
            f=lambda v:(v[0]-mx)*nx+(v[1]-my)*ny
            new=[]
            for i,a in enumerate(poly):
                b=poly[(i+1)%len(poly)]; fa,fb=f(a),f(b)
                if fa<=0: new.append(a)
                if (fa<0)!=(fb<0) and fa!=fb:
                    k=fa/(fa-fb); new.append((a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k))
            poly=new
        if len(poly)>2: rows.append((round(.4+1.4*t,1),'M'+'L'.join(f'{round(x)} {round(y)}' for x,y in poly)+'z'))
    g=by_level(rows)
    return tall(w,"<g fill='none' stroke='#000' stroke-linejoin='round'>"+''.join(f"<path stroke-width='{num(k)}' d='{d}'/>" for k,d in g.items())+'</g>')
def bokeh(w=320):
    """Bokeh: soft out-of-focus discs, bigger and brighter near the top."""
    rnd=random.Random(17); rows=[]
    for _ in range(90):
        y=rnd.uniform(0,TALL); t=tone(y)
        if t<=.05: continue
        r=rnd.uniform(4,10)+16*t*rnd.random(); x=rnd.uniform(0,w)
        o=round(.25+.6*t*rnd.uniform(.5,1),2)
        for dx in (-w,0,w):
            if -r<x+dx<w+r: rows.append((o,f"<circle cx='{num(x+dx)}' cy='{num(y)}' r='{num(r)}'/>"))
    g={}
    for o,c in rows: g.setdefault(o,[]).append(c)
    return tall(w,''.join(f"<g fill-opacity='{num(o)}'>{''.join(c)}</g>" for o,c in sorted(g.items())))
def pixelsort(w=192,p=3):
    """Pixel sort: thin vertical streaks hanging from the top, of random length and strength."""
    rnd=random.Random(5); g={}
    for c in range(w//p):
        h=TALL*rnd.random()**1.6*.95; o=round(rnd.choice((.35,.55,.8,1)),2)
        if h>8: g.setdefault(o,[]).append(f'M{c*p+p/2:g} 0v{num(h)}')
    return tall(w,''.join(f"<path d='{''.join(d)}' stroke='#000' stroke-width='{p-1}' stroke-opacity='{num(o)}'/>" for o,d in sorted(g.items())))
def satin(w=360,h=140):
    """Satin folds: soft glossy ridges, a blurred band with a brighter line along its crest. The ridge is drawn again a tile away on
    every side, so the blur carries across the seams."""
    d=''.join(f'M{dx} {num(dy+h*.55)}C{num(dx+w/4)} {num(dy+h*.2)} {num(dx+w*3/4)} {num(dy+h*.9)} {dx+w} {num(dy+h*.55)}'
              for dx in (-w,0,w) for dy in (-h,0,h))
    f=f"filterUnits='userSpaceOnUse' x='{-w}' y='{-h}' width='{3*w}' height='{3*h}'"
    return tile(w,h,f"<filter id='b' {f}><feGaussianBlur stdDeviation='10'/></filter><filter id='s' {f}><feGaussianBlur stdDeviation='1.5'/></filter>"
                f"<g fill='none' stroke='#000'><path d='{d}' stroke-width='30' stroke-opacity='.5' filter='url(#b)'/>"
                f"<path d='{d}' stroke-width='3' filter='url(#s)'/></g>")
def stepped(w=320,p=28,a=15):
    """Stepped bands: wavy bands down the page, each a flat step lighter than the one above, with a thin line along each edge."""
    def fwd(y): return f'M0 {y}C{w/4:g} {y-a} {w*3/4:g} {y+a} {w} {y}'
    def back(y): return f'C{w*3/4:g} {y+a} {w/4:g} {y-a} 0 {y}'
    bands=''; lines=''
    for y in range(0,TALL,p):
        t=tone(y+p/2)
        if t<=.03: break
        top=f'M0 0H{w}' if y==0 else fwd(y)
        bands+=f"<path d='{top}V{y+p}{back(y+p)}z' fill-opacity='{num(.75*t)}'/>"
        lines+=f"<path d='{fwd(y+p)}' stroke-opacity='{num(min(1,1.2*t))}'/>"
    return tall(w,bands+f"<g fill='none' stroke='#000' stroke-width='1'>{lines}</g>")
EFFECTS={'hatching':('Hatching',hatching),'flow':('Flow lines',flow),'grain':('Film grain',grain),'digits':('Digits',digits),
         'rings':('Rings',rings),'engraving':('Engraving',engraving),'triangles':('Triangles',triangles),'led':('LED dots',led),
         'hexdots':('Hex dots',hexdots),'fluted':('Fluted glass',fluted),'waves':('Waves',waves),'contours':('Contours',contours),
         'ascii':('ASCII',ascii_),'braille':('Braille',braille),'mezzotint':('Mezzotint',mezzotint),'diamonds':('Diamonds',diamonds),
         'bayer':('Bayer dither',bayer),'pixels':('Pixel dither',pixels),'scanlines':('Scanlines',scanlines),'halftone':('Halftone',halftone),
         'voronoi':('Voronoi mosaic',voronoi),'bokeh':('Bokeh',bokeh),'pixelsort':('Pixel sort',pixelsort),'satin':('Satin folds',satin),
         'stepped':('Stepped bands',stepped)}
def ramp(st,extreme):
    """The palette's stops and the colours between them, to find the brightest or darkest colour a texture can show."""
    cs=[mix(a,b,k/12) for a,b in zip(st,st[1:]) for k in range(13)]
    return extreme(cs,key=lum)
def texture_cap(bg,t,ink):
    """Largest alpha for `ink` over `bg` that still leaves body text 7:1 and muted text 4.5:1."""
    best=0
    for i in range(0,61):
        c=mix(bg,ink,i/200)
        if cr(t['text'],c)>=7 and cr(t['muted'],c)>=4.5: best=i/200
        else: break
    return best
def ink(st,scheme):
    """The palette's gradient for the texture, turned so that its most visible end (bright on dark, dark on light) is on the right."""
    s=list(st)
    if (lum(s[0])>lum(s[-1]))==(scheme=='dark'): s.reverse()
    return 'linear-gradient(100deg,'+','.join(s)+')'

DARK={'bg':'#0e1014','bg-side':'#121519','surface':'#171b21','surface-2':'#1d222a','surface-3':'#252b35','sunken':'#0b0d10','line':'#262c35','line-2':'#363e4a','line-3':'#4a5361'}
LIGHT={'bg':'#f5f6f8','bg-side':'#eceff3','surface':'#ffffff','surface-2':'#f4f6f9','surface-3':'#e9edf2','sunken':'#f2f4f7','line':'#dfe3e9','line-2':'#cdd3dc','line-3':'#b3bbc7'}
DT={'text':'#e9eef4','muted':'#98a4b4','faint':'#909baa'}; LT={'text':'#14181e','muted':'#555f6c','faint':'#5f6874'}
TD={'bg':.10,'bg-side':.12,'surface':.08,'surface-2':.08,'surface-3':.08,'sunken':.06,'line':.12,'line-2':.12,'line-3':.10}
TL={'bg':.07,'bg-side':.10,'surface':.025,'surface-2':.05,'surface-3':.07,'sunken':.05,'line':.10,'line-2':.10,'line-3':.08}
out=['/* Colour themes and textures (static/palettes.css). Linked in the <head> of the portal pages and of the sign-in pages, where',
     '   static/js/theme-boot.js sets, before the page is drawn: html[data-palette] (the chosen palette), html[data-scheme] (dark or light, as',
     '   the page shows it), html[data-texture] (a texture id, or none) and html[data-texture-strength] (subtle or bold); kept in this browser.',
     '   Each palette retints the accent and the surfaces for both schemes, keeping WCAG AA contrast (4.5:1 for accent and muted text, 7:1 for',
     '   body text). Any texture can go with any palette: it is drawn behind the page (.hub-texture) in the palette\'s colours, no stronger than',
     '   keeps those targets for text on the page background. See-through panels (html[data-glass], off by default) let the page show through',
     '   the sidebar, panels, tiles and pop-ups, each palette no more than keeps those targets for text on them.',
     '   Generated by portal_tests/palette_contrast.py, which also checks the contrast: change that file and rerun it, not the numbers here. */']
report=[]
def strength(pid,st,d,l):
    """Texture colour and strength for one palette in both schemes: Bold is the strongest the text checks allow (at most .3), Subtle 70%."""
    for v,t,scheme,ext in ((d,DT,'dark',max),(l,LT,'light',min)):
        worst=ramp(st,ext); cap=min(.3,texture_cap(v['bg'],t,worst))
        v.update({'tx-ink':ink(st,scheme),'tx-subtle':num(cap*.7),'tx-bold':num(cap)})
        under=mix(v['bg'],worst,cap)
        for tk,need in (('text',7),('muted',4.5)):
            c=cr(t[tk],under); report.append((pid,scheme,tk+'/texture',round(c,2),c>=need))
# ---- See-through panels (hub 1.77.0): html[data-glass] light, medium or strong lets the page show through the sidebar, panels, tiles and
# pop-ups, as far as each palette allows. For each palette and scheme the levels below are capped so that, with the brightest (dark scheme)
# or darkest (light scheme) thing that can be behind a panel and no blur at all, body text keeps 7:1 and second-level, muted, accent and status
# text keep 4.5:1 (or what they had on the solid surface, if that was less). Behind a page panel: the page background with the palette's
# washes and the texture at Bold. Behind a pop-up: anything on the page (text, the accent, surfaces) under the dialog backdrop.
GLASS_LEVELS=(('light',.15),('medium',.3),('strong',.45))   # the most of the background each level lets through
GLASS_KEYS=tuple('glass-'+k+l for k in ('','pop-') for l,_ in GLASS_LEVELS)
WASH_ALPHA={'dark':(.16,.10,.12),'light':(.20,.14,.16)}       # --wash-a, -b, -c below
BACKDROP=('#040609',.62)                                        # dialog::backdrop in style.css
INKS={'dark':{'text-2':'#c3ccd7','success':'#86e0ad','warn':'#f1c66e','danger':'#ff9b9b','info':'#93c2f7'},
      'light':{'text-2':'#323a45','success':'#17723f','warn':'#8a5600','danger':'#b4231b','info':'#1d5fae'}}
def behind_page(v,st,scheme,washes):
    """Every colour that can sit right behind a page panel: the background, each wash and all three together, with or without the
    texture at Bold in the palette's brightest or darkest colour."""
    bases=[v['bg']]
    if washes:
        al=WASH_ALPHA[scheme]
        bases+=[mix(v['bg'],c,a) for c,a in zip(washes,al)]
        allw=v['bg']
        for c,a in zip(washes,al): allw=mix(allw,c,a)
        bases.append(allw)
    cap=float(v['tx-bold'] or 0)
    out_=list(bases)
    for b in bases:
        for ext in (max,min): out_.append(mix(b,ramp(st,ext),cap))
    return out_
def behind_pop(v,t,page):
    """What can be behind a pop-up: anything on the page, darkened by the dialog backdrop."""
    stuff=page+[v[k] for k in ('surface','surface-2','surface-3','sunken','accent','accent-strong','on-accent')]+[t['text'],t['muted']]
    return [mix(c,BACKDROP[0],BACKDROP[1]) for c in stuff]
def glass_pairs(v,t,scheme):
    """Text colours and their targets on a see-through surface: (name, colour, target)."""
    pairs=[('text',t['text'],7),('muted',t['muted'],4.5),('accent-ink',v['accent-ink'],4.5)]
    return pairs+[(k,c,4.5) for k,c in INKS[scheme].items()]
def glass_cap(surfaces,behinds,pairs):
    """The most of the background (0 to .6, in steps of .01) that may show through every surface, keeping every pair at its target (or at
    what it had on the solid surface, if less)."""
    best=0
    for i in range(1,61):
        x=i/100
        if all(cr(c,mix(s,b,x))>=min(need,cr(c,s)-.005) for s in surfaces for b in behinds for _,c,need in pairs): best=x
        else: break
    return best
def glass(pid,st,v,t,scheme,washes):
    """Adds --glass-<level> (page panels) and --glass-pop-<level> (pop-ups) to v: the solid share of the surface, as a percentage."""
    page=behind_page(v,st,scheme,washes); pop=behind_pop(v,t,page); pairs=glass_pairs(v,t,scheme)
    caps={'':glass_cap([v['surface'],v['bg-side']],page,pairs),'pop-':glass_cap([v['surface'],v['surface-2']],pop,pairs)}
    for kind,cap in caps.items():
        for level,most in GLASS_LEVELS:
            x=min(most,cap); v['glass-'+kind+level]=num(round(100-x*100))+'%'
            sur=[v['surface'],v['bg-side']] if not kind else [v['surface'],v['surface-2']]
            for s in sur:
                for nm,c,need in pairs:
                    worst=min(cr(c,mix(s,b,x)) for b in (pop if kind else page))
                    report.append((pid,scheme,f'{nm}/glass-{kind}{level}',round(worst,2),worst>=min(need,cr(c,s)-.005)))
glass_out=[]
for pid,(name,st,ai,di,li,wash) in P.items():
    least=SAT.get(pid,(0,0))
    base=sat(st[ai],least[0])
    # Dark scheme: tinted surfaces, an accent light enough for text on every surface (>= 4.5) and for the dark on-accent text.
    deep=st[di]
    sd={k:mix(v,deep,TD[k]) for k,v in DARK.items()}
    acc=toward(base,'#ffffff',4.5,[sd['surface'],sd['surface-2'],sd['surface-3'],sd['bg']])
    ink_=toward(acc,'#ffffff',5.2,[sd['surface'],sd['surface-2'],sd['surface-3'],sd['bg'],sd['sunken']])
    strong=mix(acc,'#ffffff',.18)
    on=toward(mix(st[di],'#000000',.55),'#000000',7,[acc]) if cr(mix(st[di],'#000000',.55),acc)<7 else mix(st[di],'#000000',.55)
    if cr(on,strong)<4.5: on=toward(on,'#000000',4.5,[strong])
    r,g,b=rgb(acc)
    d=dict(sd); d.update({'accent':acc,'accent-strong':strong,'on-accent':on,'accent-ink':ink_,'accent-soft':f'rgb({r} {g} {b}/.13)','accent-line':f'rgb({r} {g} {b}/.34)'})
    # Light scheme: tinted surfaces, an accent dark enough for white button text and for text on every surface.
    lt=st[li]
    sl={k:mix(v,lt,TL[k]) for k,v in LIGHT.items()}
    lacc=toward(sat(st[LIGHT_BASE[pid]],least[1]),'#000000',4.6,['#ffffff',sl['surface'],sl['surface-2']])
    lstrong=shade(lacc,-.06)
    link=toward(lacc,'#000000',5.2,[sl['surface'],sl['surface-2'],sl['surface-3'],sl['bg'],sl['sunken']])
    r2,g2,b2=rgb(lacc)
    l=dict(sl); l.update({'accent':lacc,'accent-strong':lstrong,'on-accent':'#ffffff','accent-ink':link,'accent-soft':f'rgb({r2} {g2} {b2}/.09)','accent-line':f'rgb({r2} {g2} {b2}/.3)'})
    strength(pid,st,d,l)
    # Checks: body text and muted text on the tinted surfaces, accent text, button text.
    for scheme,v,t in (('dark',d,DT),('light',l,LT)):
        for surf in ('bg','surface','surface-2','surface-3','sunken'):
            for tk,need in (('text',7),('muted',4.5)):
                c=cr(t[tk],v[surf]); report.append((pid,scheme,tk+'/'+surf,round(c,2),c>=need))
            report.append((pid,scheme,'accent-ink/'+surf,round(cr(v['accent-ink'],v[surf]),2),cr(v['accent-ink'],v[surf])>=4.5))
        report.append((pid,scheme,'on-accent/accent',round(cr(v['on-accent'],v['accent']),2),cr(v['on-accent'],v['accent'])>=4.5))
        report.append((pid,scheme,'on-accent/accent-strong',round(cr(v['on-accent'],v['accent-strong']),2),cr(v['on-accent'],v['accent-strong'])>=4.5))
    washes=[st[i] for i in wash]
    glass(pid,st,d,DT,'dark',washes); glass(pid,st,l,LT,'light',washes)
    def block(sel,v): return sel+'{'+';'.join(f'--{k}:{x}' for k,x in v.items() if k not in GLASS_KEYS)+'}'
    for scheme,v in (('dark',d),('light',l)):   # the see-through levels go on lines of their own, after the palettes
        glass_out.append(f':root[data-palette={pid}][data-scheme={scheme}]{{'+';'.join(f'--{k}:{v[k]}' for k in GLASS_KEYS)+'}')
    out.append(f'/* {name}: '+' '.join(st)+' */')
    out.append(block(f':root[data-palette={pid}][data-scheme=dark]',d))
    out.append(block(f':root[data-palette={pid}][data-scheme=light]',l))
    a,b_,c_=(rgb(st[i]) for i in wash)
    out.append(f':root[data-palette={pid}] body{{background-image:radial-gradient(1100px 460px at 105% -12%,rgb({a[0]} {a[1]} {a[2]}/var(--wash-a)),transparent 70%),radial-gradient(900px 420px at 40% -22%,rgb({b_[0]} {b_[1]} {b_[2]}/var(--wash-b)),transparent 70%),radial-gradient(800px 400px at -8% -14%,rgb({c_[0]} {c_[1]} {c_[2]}/var(--wash-c)),transparent 70%);background-repeat:no-repeat}}')
    out.append(f'.pal-swatch.pal-{pid}{{background:linear-gradient(90deg,{",".join(st)})}}')
# Default palette (no data-palette): style.css's own surfaces; its texture takes the accent greens.
dd,ll=dict(DARK),dict(LIGHT); strength('default',DEFAULT_STOPS,dd,ll)
dd.update({'accent':'#a7e8c3','accent-strong':'#c4f5d8','on-accent':'#0f2a1c','accent-ink':'#a7e8c3'})   # style.css's own
ll.update({'accent':'#1e7a4c','accent-strong':'#166640','on-accent':'#ffffff','accent-ink':'#17683f'})
glass('default',DEFAULT_STOPS,dd,DT,'dark',[]); glass('default',DEFAULT_STOPS,ll,LT,'light',[])
out.append('/* Default: the texture only (style.css keeps its own colours) */')
for scheme,v in (('dark',dd),('light',ll)):
    out.append(f':root:not([data-palette])[data-scheme={scheme}]{{'+';'.join(f'--{k}:{v[k]}' for k in ('tx-ink','tx-subtle','tx-bold')+GLASS_KEYS)+'}')
out.append('/* See-through levels for each palette: the solid share of a panel at Light, Medium and Strong (see-through panels below). */')
out.extend(glass_out)
out.append(':root[data-scheme=dark]{--wash-a:.16;--wash-b:.10;--wash-c:.12}')
out.append(':root[data-scheme=light]{--wash-a:.20;--wash-b:.14;--wash-c:.16}')
out.append(':root[data-palette] aside{background-image:linear-gradient(180deg,var(--accent-soft),transparent 320px)}')
out.append('.pal-swatch.pal-default{background:linear-gradient(90deg,#0e1014,#171b21 40%,#a7e8c3 70%,#1e7a4c)}')
out.append('/* Textures: the mask for each texture id, on <html> (for the page layer and the palette swatches) and on its own swatch in the dialog. */')
for tid,(tname,make) in EFFECTS.items():
    m,size,rep_=make()
    out.append(f'/* {tname} */')
    out.append(f':root[data-texture={tid}],.tex-swatch.tex-{tid}{{--tx-mask:{m};--tx-size:{size};--tx-repeat:{rep_}}}')
shown=','.join(f':root[data-texture={t}] .hub-texture' for t in EFFECTS)
swatches=','.join(f':root[data-texture={t}] .pal-swatch::after' for t in EFFECTS)
out.append(f'''
/* The texture layer (<div class="hub-texture" aria-hidden="true"><i></i></div>, first in <body>): fixed behind the page, coloured by the
   palette's gradient through the chosen texture's mask; Subtle is strongest at the top right and fades down, Bold covers the page.
   Panels and cards keep their own surfaces. Shown only for a known texture id, so a stale choice shows nothing. */
.hub-texture{{display:none;position:fixed;inset:0;z-index:-1;pointer-events:none;opacity:var(--tx-subtle);-webkit-mask-image:var(--tx-fade);mask-image:var(--tx-fade)}}
.hub-texture>i{{position:absolute;inset:0;background:var(--tx-ink)}}
.hub-texture>i,.pal-swatch::after,.tex-swatch::after{{-webkit-mask-image:var(--tx-mask);mask-image:var(--tx-mask);-webkit-mask-size:var(--tx-size);mask-size:var(--tx-size);-webkit-mask-repeat:var(--tx-repeat);mask-repeat:var(--tx-repeat)}}
:root{{--tx-fade:radial-gradient(130% 80% at 100% 0,#000,rgb(0 0 0/.6) 45%,transparent 88%)}}
:root[data-texture-strength=bold]{{--tx-fade:linear-gradient(200deg,#000 10%,rgb(0 0 0/.7) 55%,rgb(0 0 0/.35))}}
:root[data-texture-strength=bold] .hub-texture{{opacity:var(--tx-bold)}}
{shown}{{display:block}}
@media (prefers-contrast:more),(forced-colors:active),print{{.hub-texture{{display:none!important}}}}
/* In the Colours dialog: each palette swatch shows the chosen texture; each texture swatch shows its texture in the palette's colours. */
.pal-swatch,.tex-swatch{{position:relative;overflow:hidden}}
.pal-swatch::after{{content:"";display:none;position:absolute;inset:0;background:var(--bg);opacity:.55;-webkit-mask-position:0 -150px;mask-position:0 -150px}}
{swatches}{{display:block}}
.tex-swatch{{display:block;flex:none;height:36px;border-radius:6px;border:1px solid rgb(127 127 127/.25);background:var(--surface-3)}}
.tex-swatch::after{{content:"";position:absolute;inset:0;background:var(--tx-ink,var(--accent));-webkit-mask-position:0 -110px;mask-position:0 -110px}}
.tex-swatch.tex-satin::after{{-webkit-mask-position:0 -60px;mask-position:0 -60px}}
.tex-swatch.tex-none::after{{display:none}}
''')
out.append('''
/* The Colours button and dialog (static/app.js). */
#palette-toggle{margin-left:6px;color:var(--muted)}
#palette-dialog{width:min(640px,calc(100vw - 32px))}
.palette-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));grid-auto-rows:max-content;align-content:start;gap:8px;margin:var(--s3) 0 0;overflow-y:auto;min-height:0;padding:3px}
.palette-pick{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:6px;height:auto;padding:8px;text-align:left;white-space:normal;background:var(--surface-2)}
.palette-pick[aria-pressed=true]{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
/* The swatches are empty boxes in a column: without flex:none and the max-content rows, a list taller than the dialog squeezed them
   to a thin line instead of scrolling. */
.pal-swatch{display:block;flex:none;height:36px;border-radius:6px;border:1px solid rgb(127 127 127/.25)}
.palette-group{grid-column:1/-1;margin:8px 2px 0;font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}
.palette-group:first-child{margin-top:0}
.palette-pick span:last-child,.texture-pick span:last-child{font-size:12.5px;font-weight:550;color:var(--text)}
.texture-pick{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:6px;height:auto;padding:8px;text-align:left;white-space:normal;background:var(--surface-2)}
.texture-pick[aria-pressed=true]{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.strength-row{grid-column:1/-1;display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:2px 2px 4px}
.strength-row>span{font-size:12.5px;font-weight:550;color:var(--text);margin-right:4px}
.choice-row{grid-column:1/-1;display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:2px 2px 4px}
.choice-row>span{font-size:12.5px;font-weight:550;color:var(--text);margin-right:4px;min-width:6.5em}
.glass-note{grid-column:1/-1;margin:0 2px}
''')
G=':root:is([data-glass=light],[data-glass=medium],[data-glass=strong])'
out.append(f'''
/* See-through panels (hub 1.77.0; off by default): html[data-glass] light, medium or strong, set by static/js/theme-boot.js from this browser's
   aihub-glass, lets the page (its washes and texture) show through the sidebar, panels and tiles, and pop-ups over their backdrop.
   --glass and --glass-pop are each palette's solid share of the surface for the chosen level, capped above so text keeps its contrast with no
   blur at all; html[data-glass-blur=off] (aihub-glass-blur) drops the blur. Inputs, buttons and the boxes inside a panel stay solid.
   A system that asks for less transparency or more contrast, forced colours and print get solid panels whatever the choice. */
:root{{--glass:100%;--glass-pop:100%;--glass-blur:saturate(1.25) blur(14px)}}
:root[data-glass-blur=off]{{--glass-blur:none}}
'''+'\n'.join(f':root[data-glass={lv}]{{--glass:var(--glass-{lv});--glass-pop:var(--glass-pop-{lv})}}' for lv,_ in GLASS_LEVELS)+f'''
{G} aside{{background-color:color-mix(in srgb,var(--bg-side) var(--glass),transparent);-webkit-backdrop-filter:var(--glass-blur);backdrop-filter:var(--glass-blur)}}
{G} :is(.panel:not(dialog .panel),.card:not(.is-archived),.glance-tile,.newest-card:not(:hover),.stats-lg .stat:not(.bad),.file-pane){{background-color:color-mix(in srgb,var(--surface) var(--glass),transparent);-webkit-backdrop-filter:var(--glass-blur);backdrop-filter:var(--glass-blur)}}
{G} dialog{{background-color:color-mix(in srgb,var(--surface) var(--glass-pop),transparent);-webkit-backdrop-filter:var(--glass-blur);backdrop-filter:var(--glass-blur)}}
{G} :is(dialog.wide>.actions,.cmdk-foot){{background-color:color-mix(in srgb,var(--surface-2) var(--glass-pop),transparent)}}
@media (prefers-reduced-transparency:reduce),(prefers-contrast:more),(forced-colors:active),print{{:root[data-glass]{{--glass:100%!important;--glass-pop:100%!important;--glass-blur:none!important}}}}
''')
out.append('''
/* The Settings menu at the bottom of the sidebar (static/index.html, also served as /classic, and static/app.js): one button that opens a small
   panel above it holding Theme, Colours, Look and Motion. The id selectors beat the older margin rules for each switch. */
.aside-bottom .settings{position:relative;flex:1 1 100%}
#settings-toggle{display:flex;width:100%;justify-content:flex-start;gap:10px;margin:0;color:var(--muted)}
#settings-toggle[aria-expanded=true]{color:var(--text);background:var(--surface-2);border-color:var(--line)}
#settings-menu{position:absolute;left:0;right:0;bottom:calc(100% + 6px);z-index:30;display:grid;gap:2px;padding:6px;background:var(--surface);border:1px solid var(--line-2);border-radius:var(--r-md);box-shadow:var(--sh-3)}
#settings-menu[hidden]{display:none}
#settings-menu>button{display:flex;width:100%;justify-content:flex-start;margin:0;color:var(--text-2);white-space:normal;text-align:left}
#settings-menu>button:hover{color:var(--text)}
''')
open(sys.argv[1] if len(sys.argv)>1 else 'static/palettes.css','w').write('\n'.join(out)+'\n')
bad=[r for r in report if not r[4]]
print(len(report),'checks,',len(bad),'below target')
for r in bad: print(r)
sys.exit(1 if bad else 0)
