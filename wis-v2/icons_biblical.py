#!/usr/bin/env python3
"""WhiteboardForge biblical visuals library v2 — original code.
Drop-in: from icons_biblical import draw_biblical_icon, pick_biblical_icon, draw_diagram
Signature matches forge draw_icon(d,cx,cy,r,kind,ink,acc,wob,rng).
No generic star/box fallback: every keyword maps to a story-specific glyph;
unknown -> open scroll. Diagrams: egypt_map, babylon_map, plague_timeline,
babylon_night, scales, doorpost, god_fall.
"""
import math, re
from PIL import ImageFont
FONT_B="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def _f(sz): return ImageFont.truetype(FONT_B,max(10,int(sz)))
def _line(d,pts,ink,w=6): d.line(pts,fill=ink,width=w,joint="curve")
def _circ(d,cx,cy,r,ink,w=6,fill=None): d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=ink,width=w,fill=fill)
def _eye(d,x,y,r,ink): _circ(d,x,y,r,ink,4); d.ellipse([x-r*.35,y-r*.35,x+r*.35,y+r*.35],fill=ink)
def _cross_out(d,cx,cy,r,acc,w=9):
    _line(d,[(cx-r,cy-r),(cx+r,cy+r)],acc,w); _line(d,[(cx+r,cy-r),(cx-r,cy+r)],acc,w)
def _waves(d,cx,cy,r,ink,acc,n=3):
    for i in range(n):
        y=cy-r*.5+i*r*.5; pts=[(cx-r+2*r*t/20, y+math.sin(t*1.4+i)*r*.12) for t in range(21)]
        _line(d,pts,acc if i==1 else ink,6)

def draw_biblical_icon(d,cx,cy,r,kind,ink,acc,wob=2.0,rng=None):
    k=kind
    if k=="nile":  # river bend + reeds + sun
        _waves(d,cx,cy+r*.25,r,ink,acc); _circ(d,cx+r*.55,cy-r*.6,r*.3,acc,6)
        for dx in (-.75,-.45,.75):
            _line(d,[(cx+dx*r,cy+r*.7),(cx+dx*r,cy-r*.55)],ink,5)
            d.polygon([(cx+dx*r,cy-r*.85),(cx+dx*r-10,cy-r*.5),(cx+dx*r+10,cy-r*.5)],fill=ink)
    elif k=="blood":  # drop over river
        d.polygon([(cx,cy-r),(cx-r*.55,cy+r*.25),(cx+r*.55,cy+r*.25)],fill=acc)
        d.pieslice([cx-r*.55,cy-r*.3,cx+r*.55,cy+r*.8],0,180,fill=acc); _waves(d,cx,cy+r*.75,r*.8,ink,ink,1)
    elif k=="frog":
        d.ellipse([cx-r,cy-r*.35,cx+r,cy+r*.75],outline=ink,width=6)
        for dx in (-.45,.45): _circ(d,cx+dx*r,cy-r*.5,r*.28,ink,5); _eye(d,cx+dx*r,cy-r*.5,r*.12,ink)
        d.arc([cx-r*.5,cy-r*.05,cx+r*.5,cy+r*.55],15,165,fill=acc,width=6)
        for dx in (-.95,.95): _line(d,[(cx+dx*r,cy+r*.55),(cx+dx*r*1.15,cy+r*.9)],ink,6)
    elif k in ("gnat","fly"):
        d.ellipse([cx-r*.35,cy-r*.2,cx+r*.35,cy+r*.75],outline=ink,width=6)
        _circ(d,cx,cy-r*.45,r*.32,ink,5); _eye(d,cx-r*.14,cy-r*.5,r*.09,acc); _eye(d,cx+r*.14,cy-r*.5,r*.09,acc)
        for s in (-1,1):
            d.ellipse([cx+s*r*.15,cy-r*.75,cx+s*r*1.05,cy-r*.05] if s>0 else [cx-r*1.05,cy-r*.75,cx-r*.15,cy-r*.05],outline=acc,width=5)
            for i in range(3): _line(d,[(cx+s*r*.3,cy+r*(.05+i*.25)),(cx+s*r*.95,cy+r*(.35+i*.25))],ink,4)
        if k=="gnat":
            for dx,dy in ((-1,-1),(1,-.9),(-.9,.7),(1,.8)): _circ(d,cx+dx*r*.95,cy+dy*r*.8,7,acc,4,acc)
    elif k=="locust":
        d.ellipse([cx-r,cy-r*.25,cx+r*.55,cy+r*.45],outline=ink,width=6); _circ(d,cx+r*.72,cy-r*.05,r*.34,ink,5)
        _eye(d,cx+r*.8,cy-r*.15,r*.1,acc)
        d.polygon([(cx-r*.8,cy-r*.2),(cx+r*.25,cy-r*1.0),(cx+r*.45,cy-r*.15)],outline=acc,width=5)
        _line(d,[(cx-r*.2,cy+r*.4),(cx-r*.55,cy-r*.35),(cx-r*1.05,cy+r*.85)],ink,7)  # jumping leg
        _line(d,[(cx+r*.25,cy+r*.4),(cx+r*.6,cy+r*.9)],ink,5)
        _line(d,[(cx+r*.85,cy-r*.35),(cx+r*1.2,cy-r*.9)],ink,4)
    elif k=="cow":  # Apis bull head + sun disk between horns
        _circ(d,cx,cy-r*.72,r*.26,acc,6)
        for s in (-1,1): d.arc([cx+s*r*.15-(r*.75 if s<0 else 0),cy-r*1.05,cx+s*r*.15+(0 if s<0 else r*.75),cy-r*.15],200 if s<0 else 290,340 if s<0 else 70,fill=ink,width=7)
        d.ellipse([cx-r*.55,cy-r*.55,cx+r*.55,cy+r*.95],outline=ink,width=6)
        _eye(d,cx-r*.28,cy-r*.05,r*.1,ink); _eye(d,cx+r*.28,cy-r*.05,r*.1,ink)
        d.ellipse([cx-r*.38,cy+r*.42,cx+r*.38,cy+r*.9],outline=acc,width=5)
        for dx in (-.18,.18): _circ(d,cx+dx*r,cy+r*.66,7,ink,4,ink)
    elif k=="boils":
        d.ellipse([cx-r*.8,cy-r*.9,cx+r*.8,cy+r*.9],outline=ink,width=6)  # arm/body oval
        for dx,dy,rr in ((-.4,-.45,.2),(.35,-.2,.26),(-.15,.25,.3),(.45,.55,.18),(-.5,.6,.16)):
            _circ(d,cx+dx*r,cy+dy*r,r*rr,acc,5); _circ(d,cx+dx*r,cy+dy*r,6,acc,3,acc)
    elif k=="hail":
        d.ellipse([cx-r,cy-r*.85,cx+r*.2,cy+r*.05],outline=ink,width=6)
        d.ellipse([cx-r*.25,cy-r*1.0,cx+r,cy+r*.05],outline=ink,width=6)
        for dx in (-.65,-.2,.25,.7):
            _line(d,[(cx+dx*r,cy+r*.2),(cx+dx*r-r*.12,cy+r*.95)],acc,6); _circ(d,cx+dx*r,cy+r*.2,r*.13,acc,4)
        _line(d,[(cx+r*.05,cy+r*.1),(cx-r*.2,cy+r*.6),(cx+r*.12,cy+r*.55),(cx-r*.15,cy+r)],acc,7)  # fire in hail
    elif k=="darkness":  # eclipsed Ra sun
        _circ(d,cx,cy,r*.72,acc,7); d.ellipse([cx-r*.55,cy-r*.85,cx+r*.85,cy+r*.55],fill=ink)
        for a in range(0,360,30):
            x1,y1=cx+math.cos(math.radians(a))*r*.88,cy+math.sin(math.radians(a))*r*.88
            x2,y2=cx+math.cos(math.radians(a))*r*1.12,cy+math.sin(math.radians(a))*r*1.12
            _line(d,[(x1,y1),(x2,y2)],acc,5)
    elif k=="lamb":
        d.ellipse([cx-r,cy-r*.45,cx+r*.55,cy+r*.55],outline=ink,width=6)
        for dx in (-.7,-.3,.1): _circ(d,cx+dx*r,cy-r*.45,r*.28,ink,4)
        _circ(d,cx+r*.78,cy-r*.25,r*.34,ink,6); _eye(d,cx+r*.86,cy-r*.32,r*.08,ink)
        d.ellipse([cx+r*.42,cy-r*.72,cx+r*.78,cy-r*.42],outline=ink,width=4)  # ear
        for dx in (-.65,.3): _line(d,[(cx+dx*r,cy+r*.5),(cx+dx*r,cy+r)],ink,6)
    elif k=="doorpost":
        d.rectangle([cx-r*.75,cy-r,cx+r*.75,cy+r],outline=ink,width=7)
        _line(d,[(cx-r*.75,cy-r),(cx+r*.75,cy-r)],acc,16)
        _line(d,[(cx-r*.75,cy-r),(cx-r*.75,cy+r)],acc,14); _line(d,[(cx+r*.75,cy-r),(cx+r*.75,cy+r)],acc,14)
        _circ(d,cx+r*.42,cy,r*.1,ink,4,ink)
    elif k=="staff":
        _line(d,[(cx-r*.35,cy+r),(cx+r*.1,cy-r*.6)],ink,9)
        d.arc([cx-r*.25,cy-r*1.1,cx+r*.55,cy-r*.3],180,360,fill=acc,width=9)
        _line(d,[(cx+r*.55,cy-r*.7),(cx+r*.55,cy-r*.3)],acc,9)
        _waves(d,cx-r*.1,cy+r*.75,r*.75,ink,acc,1)
    elif k=="pharaoh":  # nemes headdress + uraeus
        d.polygon([(cx-r*.85,cy+r),(cx-r*.6,cy-r*.75),(cx+r*.6,cy-r*.75),(cx+r*.85,cy+r),(cx+r*.42,cy+r),(cx+r*.42,cy-r*.05),(cx-r*.42,cy-r*.05),(cx-r*.42,cy+r)],outline=ink,width=6)
        for i in range(3): _line(d,[(cx-r*(.62-i*.07),cy-r*(.45-i*.35)),(cx+r*(.62-i*.07),cy-r*(.45-i*.35))],acc,5)
        _circ(d,cx,cy-r*.92,r*.16,acc,5); _line(d,[(cx,cy-r*.78),(cx,cy-r*.55)],acc,5)
        _eye(d,cx-r*.2,cy+r*.32,r*.09,ink); _eye(d,cx+r*.2,cy+r*.32,r*.09,ink)
        _line(d,[(cx-r*.2,cy+r*.68),(cx+r*.2,cy+r*.68)],ink,5)
    elif k=="pyramid":
        d.polygon([(cx,cy-r),(cx+r,cy+r*.85),(cx-r,cy+r*.85)],outline=ink,width=6)
        _line(d,[(cx,cy-r),(cx+r*.25,cy+r*.85)],ink,5)
        for i in range(1,4):
            y=cy-r+i*r*.46; half=r*(i*.46/1.85); _line(d,[(cx-half,y),(cx+half,y)],acc,4)
        _circ(d,cx+r*.72,cy-r*.72,r*.24,acc,5)
    elif k=="temple":
        d.polygon([(cx-r,cy-r*.45),(cx,cy-r),(cx+r,cy-r*.45)],outline=ink,width=6)
        for dx in (-.75,-.38,0,.38,.75): _line(d,[(cx+dx*r,cy-r*.35),(cx+dx*r,cy+r*.7)],ink,7)
        _line(d,[(cx-r,cy+r*.85),(cx+r,cy+r*.85)],acc,8); _line(d,[(cx-r,cy-r*.35),(cx+r,cy-r*.35)],ink,6)
    elif k=="ziggurat":
        for i,w in enumerate((1.0,.72,.45)):
            y0=cy+r*.85-i*r*.58; d.rectangle([cx-w*r,y0-r*.58,cx+w*r,y0],outline=ink,width=6)
        _line(d,[(cx-r*.22,cy+r*.85),(cx-r*.22,cy-r*.85)],acc,6); _line(d,[(cx+r*.22,cy+r*.85),(cx+r*.22,cy-r*.85)],acc,6)
        for i in range(4): _line(d,[(cx-r*.22,cy+r*(.55-i*.42)),(cx+r*.22,cy+r*(.55-i*.42))],acc,4)
        _circ(d,cx,cy-r*1.02,r*.14,acc,5)
    elif k=="ishtar_gate":
        d.rectangle([cx-r*.8,cy-r*.55,cx+r*.8,cy+r],outline=ink,width=6)
        d.pieslice([cx-r*.42,cy-r*.15,cx+r*.42,cy+r*.7],180,360,outline=acc,width=7)
        _line(d,[(cx-r*.42,cy+r*.28),(cx-r*.42,cy+r)],acc,7); _line(d,[(cx+r*.42,cy+r*.28),(cx+r*.42,cy+r)],acc,7)
        for dx in (-.62,.62):
            d.rectangle([cx+dx*r-r*.18,cy-r,cx+dx*r+r*.18,cy+r],outline=ink,width=5)
            for i in range(3): _circ(d,cx+dx*r,cy-r*(.55-i*.5),r*.09,acc,4)
        for i in range(4): _circ(d,cx-r*.6+i*r*.4,cy-r*.72,r*.08,acc,4)
    elif k=="city_wall":
        d.rectangle([cx-r,cy-r*.35,cx+r,cy+r*.85],outline=ink,width=6)
        for i in range(5): d.rectangle([cx-r+i*r*.42,cy-r*.75,cx-r+i*r*.42+r*.26,cy-r*.35],outline=ink,width=5)
        d.pieslice([cx-r*.3,cy+r*.05,cx+r*.3,cy+r*.65],180,360,outline=acc,width=6)
        _line(d,[(cx-r*.3,cy+r*.35),(cx-r*.3,cy+r*.85)],acc,6); _line(d,[(cx+r*.3,cy+r*.35),(cx+r*.3,cy+r*.85)],acc,6)
        for y in (-.05,.3): _line(d,[(cx-r,cy+y*r),(cx+r,cy+y*r)],ink,3)
    elif k=="hand_writing":  # fingers + quill strokes on wall lines
        for i,dx in enumerate((-.55,-.2,.15,.5)):
            h=r*(.95-.12*abs(i-1.5)); d.rectangle([cx+dx*r-r*.13,cy-h,cx+dx*r+r*.13,cy+r*.25],outline=ink,width=6); d.ellipse([cx+dx*r-r*.13,cy-h-r*.13,cx+dx*r+r*.13,cy-h+r*.13],outline=ink,width=6)
        d.ellipse([cx-r*.75,cy+r*.05,cx+r*.75,cy+r*.95],outline=ink,width=6)
        _line(d,[(cx+r*.72,cy+r*.35),(cx+r*1.12,cy+r*.75)],ink,8)  # thumb
        for i in range(3): _line(d,[(cx-r*1.05,cy+r*(.55+i*.3)),(cx-r*.25,cy+r*(.55+i*.3))],acc,6)
    elif k=="scales":
        _line(d,[(cx,cy-r),(cx,cy+r*.75)],ink,8); _line(d,[(cx-r,cy-r*.72),(cx+r,cy-r*.72)],ink,8)
        _circ(d,cx,cy-r*.72,r*.13,acc,5,acc)
        for s in (-1,1):
            x=cx+s*r*.82; _line(d,[(x,cy-r*.72),(x-r*.34,cy+r*.18)],ink,4); _line(d,[(x,cy-r*.72),(x+r*.34,cy+r*.18)],ink,4)
            d.arc([x-r*.42,cy-r*.05,x+r*.42,cy+r*.55],0,180,fill=acc,width=7)
        _line(d,[(cx-r*.45,cy+r*.92),(cx+r*.45,cy+r*.92)],ink,8)
        d.polygon([(cx-r*.18,cy+r*.92),(cx+r*.18,cy+r*.92),(cx,cy+r*.55)],outline=ink,width=5)
    elif k in ("wine_cup","gold_vessel"):
        d.pieslice([cx-r*.75,cy-r*.85,cx+r*.75,cy+r*.35],0,180,outline=ink,width=6)
        _line(d,[(cx-r*.75,cy-r*.25),(cx+r*.75,cy-r*.25)],acc,7)
        _line(d,[(cx,cy+r*.32),(cx,cy+r*.78)],ink,7); _line(d,[(cx-r*.45,cy+r*.92),(cx+r*.45,cy+r*.92)],ink,8)
        for dx in (-.4,0,.4): _circ(d,cx+dx*r,cy-r*.02,r*.09,acc,4)
        if k=="gold_vessel": _line(d,[(cx-r*.75,cy-r*.55),(cx-r*1.05,cy-r*.1)],ink,6); _line(d,[(cx+r*.75,cy-r*.55),(cx+r*1.05,cy-r*.1)],ink,6)
    elif k=="feast":
        _line(d,[(cx-r,cy+r*.35),(cx+r,cy+r*.35)],ink,8)
        for dx in (-.8,.8): _line(d,[(cx+dx*r,cy+r*.35),(cx+dx*r,cy+r*.95)],ink,6)
        draw_biblical_icon(d,cx-r*.45,cy-r*.25,r*.5,"wine_cup",ink,acc,wob,rng)
        draw_biblical_icon(d,cx+r*.5,cy-r*.3,r*.42,"gold_vessel",ink,acc,wob,rng)
        _circ(d,cx+r*.05,cy+r*.08,r*.22,acc,5)
    elif k=="lamp":
        d.pieslice([cx-r*.85,cy-r*.1,cx+r*.85,cy+r*.75],0,180,outline=ink,width=6)
        _line(d,[(cx-r*.85,cy+r*.32),(cx+r*.85,cy+r*.32)],ink,5)
        d.polygon([(cx+r*.55,cy-r*.75),(cx+r*.32,cy-r*.05),(cx+r*.78,cy-r*.05)],fill=acc)
        _line(d,[(cx-r*.85,cy+r*.3),(cx-r*1.1,cy-r*.05)],ink,6)
    elif k=="crown":
        d.polygon([(cx-r,cy+r*.65),(cx-r,cy-r*.45),(cx-r*.45,cy+r*.05),(cx,cy-r*.85),(cx+r*.45,cy+r*.05),(cx+r,cy-r*.45),(cx+r,cy+r*.65)],outline=ink,width=6)
        _line(d,[(cx-r,cy+r*.65),(cx+r,cy+r*.65)],acc,9)
        for dx in (-.55,0,.55): _circ(d,cx+dx*r,cy+r*.32,r*.12,acc,4)
    elif k=="broken_crown":
        draw_biblical_icon(d,cx-r*.18,cy,r*.92,"crown",ink,acc,wob,rng)
        _line(d,[(cx+r*.1,cy-r*.95),(cx-r*.15,cy-r*.25),(cx+r*.28,cy+r*.15),(cx,cy+r*.85)],acc,9)
    elif k=="idol":
        _circ(d,cx,cy-r*.62,r*.36,ink,6); _eye(d,cx-r*.14,cy-r*.66,r*.07,ink); _eye(d,cx+r*.14,cy-r*.66,r*.07,ink)
        d.rectangle([cx-r*.48,cy-r*.25,cx+r*.48,cy+r*.62],outline=ink,width=6)
        for s in (-1,1): _line(d,[(cx+s*r*.48,cy-r*.05),(cx+s*r*.9,cy+r*.45)],ink,7)
        _line(d,[(cx-r*.62,cy+r*.88),(cx+r*.62,cy+r*.88)],acc,9)
        _circ(d,cx,cy+r*.18,r*.18,acc,5)
    elif k=="elder":  # Daniel: beard + robe
        _circ(d,cx,cy-r*.58,r*.38,ink,6)
        d.polygon([(cx-r*.34,cy-r*.38),(cx+r*.34,cy-r*.38),(cx+r*.16,cy+r*.35),(cx-r*.16,cy+r*.35)],outline=ink,width=5)
        for dx in (-.18,0,.18): _line(d,[(cx+dx*r,cy-r*.3),(cx+dx*r*.6,cy+r*.25)],acc,4)
        d.polygon([(cx-r*.62,cy+r),(cx-r*.34,cy+r*.2),(cx+r*.34,cy+r*.2),(cx+r*.62,cy+r)],outline=ink,width=6)
        _eye(d,cx-r*.15,cy-r*.64,r*.07,ink); _eye(d,cx+r*.15,cy-r*.64,r*.07,ink)
    elif k=="stone_heart":
        _circ(d,cx-r*.42,cy-r*.38,r*.48,ink,6); _circ(d,cx+r*.42,cy-r*.38,r*.48,ink,6)
        d.polygon([(cx-r*.86,cy-r*.18),(cx+r*.86,cy-r*.18),(cx,cy+r*.95)],outline=ink,width=6)
        _line(d,[(cx-r*.7,cy-r*.2),(cx+r*.7,cy-r*.2)],(252,252,248),10)
        _line(d,[(cx-r*.1,cy-r*.35),(cx+r*.15,cy+r*.05),(cx-r*.12,cy+r*.42),(cx+r*.05,cy+r*.85)],acc,6)
        for dx,dy in ((-.45,-.25),(.42,.1),(-.3,.35)): _circ(d,cx+dx*r,cy+dy*r,6,ink,3,ink)
    elif k=="house_light":  # Goshen home with light vs dark
        d.polygon([(cx-r,cy-r*.25),(cx,cy-r),(cx+r,cy-r*.25)],outline=ink,width=6)
        d.rectangle([cx-r*.75,cy-r*.25,cx+r*.75,cy+r*.9],outline=ink,width=6)
        d.rectangle([cx-r*.42,cy+r*.05,cx+r*.42,cy+r*.62],fill=acc)
        _line(d,[(cx,cy+r*.05),(cx,cy+r*.62)],ink,4); _line(d,[(cx-r*.42,cy+r*.33),(cx+r*.42,cy+r*.33)],ink,4)
    elif k=="exodus":  # people walking + staff, sun
        _circ(d,cx+r*.68,cy-r*.68,r*.26,acc,5)
        for dx,s in ((-.55,1),(0,1.15),(.5,.9)):
            x,y=cx+dx*r,cy+r*.15; _circ(d,x,y-r*.62*s,r*.2*s,ink,5)
            _line(d,[(x,y-r*.42*s),(x,y+r*.25*s)],ink,6)
            _line(d,[(x,y+r*.25*s),(x-r*.28*s,y+r*.85*s)],ink,6); _line(d,[(x,y+r*.25*s),(x+r*.3*s,y+r*.8*s)],ink,6)
            _line(d,[(x,y-r*.2*s),(x+r*.34*s,y+r*.05*s)],ink,5)
    elif k=="army":
        for dx in (-.62,0,.62):
            x=cx+dx*r; d.arc([x-r*.3,cy-r*.95,x+r*.3,cy-r*.2],180,360,fill=ink,width=7)
            _line(d,[(x,cy-r*.95),(x,cy-r*1.18)],acc,6)
            d.rectangle([x-r*.34,cy-r*.28,x+r*.34,cy+r*.72],outline=ink,width=5)
            _line(d,[(x+r*.42,cy+r*.8),(x+r*.42,cy-r*.75)],ink,5)
            d.polygon([(x+r*.42,cy-r*1.05),(x+r*.28,cy-r*.72),(x+r*.56,cy-r*.72)],fill=acc)
    elif k=="lion":
        _circ(d,cx,cy,r*.62,ink,6)
        for a in range(0,360,24):
            x1,y1=cx+math.cos(math.radians(a))*r*.68,cy+math.sin(math.radians(a))*r*.68
            x2,y2=cx+math.cos(math.radians(a))*r*1.02,cy+math.sin(math.radians(a))*r*1.02
            _line(d,[(x1,y1),(x2,y2)],acc,6)
        _eye(d,cx-r*.24,cy-r*.12,r*.09,ink); _eye(d,cx+r*.24,cy-r*.12,r*.09,ink)
        d.polygon([(cx-r*.14,cy+r*.18),(cx+r*.14,cy+r*.18),(cx,cy+r*.38)],fill=ink)
        _line(d,[(cx,cy+r*.38),(cx,cy+r*.55)],ink,4)
    elif k=="moon_night":
        d.pieslice([cx-r*.8,cy-r*.85,cx+r*.8,cy+r*.85],100,300,fill=acc)
        d.pieslice([cx-r*.35,cy-r*.85,cx+r*1.05,cy+r*.85],100,300,fill=(252,252,248))
        for dx,dy in ((.65,-.6),(.85,.05),(.55,.62)): _circ(d,cx+dx*r,cy+dy*r,7,ink,3,ink)
    elif k=="dust_soot":
        for dx,dy,rr in ((0,-.55,.32),(-.5,-.05,.26),(.5,-.02,.28),(-.28,.48,.24),(.32,.5,.22),(0,.12,.3)):
            _circ(d,cx+dx*r,cy+dy*r,r*rr,ink,4)
        for dx,dy in ((-.85,-.7),(.9,-.65),(-.9,.75),(.92,.8)): _circ(d,cx+dx*r,cy+dy*r,7,acc,3,acc)
    elif k=="scroll":
        d.rectangle([cx-r*.72,cy-r*.62,cx+r*.72,cy+r*.62],outline=ink,width=6)
        for s in (-1,1): d.ellipse([cx+s*r*.72-r*.2,cy-r*.82,cx+s*r*.72+r*.2,cy+r*.82],outline=acc,width=6)
        for i in range(4): _line(d,[(cx-r*.45,cy-r*(.35-i*.23)),(cx+r*.45,cy-r*(.35-i*.23))],ink,4)
    elif k=="tablet":  # commandments / writing
        d.rounded_rectangle([cx-r*.62,cy-r,cx+r*.62,cy+r],radius=int(r*.32),outline=ink,width=6)
        for i in range(4): _line(d,[(cx-r*.36,cy-r*(.5-i*.34)),(cx+r*.36,cy-r*(.5-i*.34))],acc,6)
    elif k=="magician":
        d.polygon([(cx,cy-r),(cx-r*.62,cy+r*.05),(cx+r*.62,cy+r*.05)],outline=ink,width=6)
        _line(d,[(cx-r*.85,cy+r*.12),(cx+r*.85,cy+r*.12)],acc,8)
        _circ(d,cx,cy+r*.48,r*.34,ink,5); _eye(d,cx-r*.13,cy+r*.44,r*.07,ink); _eye(d,cx+r*.13,cy+r*.44,r*.07,ink)
        _line(d,[(cx+r*.55,cy+r*.95),(cx+r*.95,cy+r*.25)],acc,6); _circ(d,cx+r*.98,cy+r*.2,r*.11,acc,4,acc)
    elif k=="purple_robe":
        d.polygon([(cx-r*.35,cy-r*.85),(cx+r*.35,cy-r*.85),(cx+r*.78,cy+r),(cx-r*.78,cy+r)],outline=ink,width=6)
        _line(d,[(cx-r*.35,cy-r*.85),(cx,cy-r*.15),(cx+r*.35,cy-r*.85)],acc,7)
        _line(d,[(cx-r*.58,cy+r*.25),(cx+r*.58,cy+r*.25)],acc,7)
        _circ(d,cx,cy-r*.98,r*.17,ink,5)
    elif k=="river_city":  # Euphrates through Babylon
        _waves(d,cx,cy+r*.55,r,ink,acc,2)
        draw_biblical_icon(d,cx-r*.45,cy-r*.35,r*.55,"ziggurat",ink,acc,wob,rng)
        draw_biblical_icon(d,cx+r*.55,cy-r*.25,r*.5,"ishtar_gate",ink,acc,wob,rng)
    else:  # scroll, never star
        draw_biblical_icon(d,cx,cy,r,"scroll",ink,acc,wob,rng)

# ordered: most story-specific first
ICON_MAP=[
 (r"hand|fingers|wrote|writing on|plaster","hand_writing"),
 (r"scales|weigh|wanting|mene|tekel|peres|numbered|divided","scales"),(r"blood.*door|door.*blood|pass over|passed over|doorpost","doorpost"),
 (r"lamb","lamb"),(r"frog|heqet","frog"),(r"gnat|dust.*bit|finger of god","gnat"),
 (r"locust","locust"),(r"flies|swarm","fly"),(r"hail|thunder|storm","hail"),
 (r"darkness|dark|sun god|ra\b|blind","darkness"),(r"boil|soot","boils"),
 (r"livestock|cattle|herd|apis|bull|animals.*died","cow"),
 (r"nile|river.*blood|water turned|fish died","blood"),
 (r"river|nile","nile"),(r"pharaoh|king.*egypt","pharaoh"),
 (r"moses|staff|stretched","staff"),(r"magician","magician"),
 (r"goshen|light in.*home|no flies","house_light"),(r"firstborn|that night|midnight|one night","moon_night"),
 (r"exodus|drove.*out|let my people|slavery|israel.*out","exodus"),
 (r"egypt|pyramid","pyramid"),(r"hardened|heart.*hard|proud|pride","stone_heart"),
 (r"belshazzar|feast|nobles|party|drank wine|dinner","feast"),
 (r"sacred vessels|gold cups|vessels|temple.*jerusalem","gold_vessel"),
 (r"wine|drank","wine_cup"),(r"idol|gods of gold|gods of stone|praised gods","idol"),
 (r"daniel|old man|queen mother|eighty","elder"),(r"wise men|wisest","scroll"),
 (r"purple|gold chain|third in the kingdom","purple_robe"),
 (r"nebuchadnezzar|beast|wild animals","lion"),(r"medes|persians|enemy armies|armies|darius","army"),
 (r"babylon.*wall|walls|outside the walls","city_wall"),(r"babylon|empire|kingdom.*fell|golden empire","ziggurat"),
 (r"gate","ishtar_gate"),(r"temple|worship|holy","temple"),(r"lamp|lamplight","lamp"),
 (r"king|kingdom|crown|rule","crown"),(r"dust","dust_soot"),
 (r"god|lord|heaven|judgment|mercy|humble","tablet"),(r"people|israel|egyptians|servants","exodus"),
]
def pick_biblical_icon(scene):
    t=(scene.get("narration","")+" "+" ".join(scene.get("keywords",[]))).lower()
    for pat,k in ICON_MAP:
        if re.search(pat,t): return k
    return "scroll"

PLAGUES=[("blood","1 BLOOD"),("frog","2 FROGS"),("gnat","3 GNATS"),("fly","4 FLIES"),("cow","5 LIVESTOCK"),
         ("boils","6 BOILS"),("hail","7 HAIL"),("locust","8 LOCUSTS"),("darkness","9 DARKNESS"),("lamb","10 FIRSTBORN")]
def draw_diagram(d,kind,W,H,ink,acc,acc2,p=1.0,highlight=-1):
    """Full-frame diagram in central band (y ~300..H-220). p=draw-on 0..1."""
    cy=H//2+40
    if kind=="plague_timeline":
        d.text((W//2,300),"10 PLAGUES  •  EVERY GOD FELL",font=_f(52),fill=ink,anchor="mm")
        _line(d,[(180,cy-150),(W-180,cy-150)],acc,7)
        for i,(ic,lbl) in enumerate(PLAGUES):
            if p<.15+i*.08: break
            row,col=i//5,i%5; x=300+col*((W-600)//4); y=cy-20+row*300
            hl=(i==highlight)
            if hl: d.ellipse([x-118,y-118,x+118,y+118],fill=acc+(45,) if len(acc)==3 else acc)
            d.ellipse([x-105,y-105,x+105,y+105],outline=acc if hl else ink,width=8 if hl else 5)
            draw_biblical_icon(d,x,y-8,72,ic,ink,acc)
            d.text((x,y+142),lbl,font=_f(34),fill=acc if hl else ink,anchor="mm")
            if row==0: _circ(d,x,cy-150,16,acc,4,acc)
    elif kind in ("egypt_map","babylon_map"):
        egypt=kind=="egypt_map"
        d.text((W//2,290),"EGYPT  •  THE NILE" if egypt else "BABYLON  •  THE EUPHRATES",font=_f(54),fill=ink,anchor="mm")
        # landmass
        d.polygon([(360,370),(W-460,350),(W-340,H-240),(560,H-210),(320,720)],outline=ink,width=6)
        # river: Nile south->delta north / Euphrates diagonal
        if egypt:
            pts=[(940,H-240),(950,760),(930,560),(800,420)]; pts2=[(930,560),(1090,420)]
            _line(d,pts,acc2,14); _line(d,pts2,acc2,12)
            for x,y,lbl,ic in [(660,540,"GOSHEN","house_light"),(1220,600,"MEMPHIS","pyramid"),(760,735,"THEBES","temple")]:
                draw_biblical_icon(d,x,y,72,ic,ink,acc); d.text((x,y+105),lbl,font=_f(36),fill=ink,anchor="mm")
            d.text((W-430,520),"RED\nSEA",font=_f(40),fill=acc2,anchor="mm")
            draw_biblical_icon(d,1300,745,72,"pharaoh",ink,acc); d.text((1300,848),"PHARAOH",font=_f(34),fill=ink,anchor="mm")
        else:
            _line(d,[(380,430),(760,620),(1050,760),(W-380,H-320)],acc2,14)
            for x,y,lbl,ic in [(820,570,"ISHTAR GATE","ishtar_gate"),(1180,540,"PALACE","feast"),(700,780,"ZIGGURAT","ziggurat")]:
                draw_biblical_icon(d,x,y,78,ic,ink,acc); d.text((x,y+112),lbl,font=_f(34),fill=ink,anchor="mm")
            d.rounded_rectangle([520,400,W-520,H-330],radius=60,outline=acc,width=7)
            d.text((W//2,425),"CITY WALLS",font=_f(34),fill=acc,anchor="mm")
            for x,y in [(300,700),(W-300,660)]:
                draw_biblical_icon(d,x,y,72,"army",ink,acc)
            d.text((300,820),"MEDES",font=_f(34),fill=ink,anchor="mm")
            d.text((W-300,780),"PERSIANS",font=_f(34),fill=ink,anchor="mm")
    elif kind=="babylon_night":
        steps=[("feast","FEAST"),("gold_vessel","HOLY CUPS"),("hand_writing","THE HAND"),("scales","WEIGHED"),("broken_crown","FELL")]
        d.text((W//2,300),"ONE NIGHT  •  DINNER TO DAWN",font=_f(54),fill=ink,anchor="mm")
        for i in range(4): _line(d,[(425+i*((W-600)//4),cy),(175+(i+1)*((W-600)//4),cy)],acc,8)
        for i,(ic,lbl) in enumerate(steps):
            if p<.15+i*.17: break
            x=300+i*((W-600)//4)
            d.ellipse([x-125,cy-125,x+125,cy+125],outline=ink,width=6)
            draw_biblical_icon(d,x,cy-10,82,ic,ink,acc)
            d.text((x,cy+172),lbl,font=_f(36),fill=ink,anchor="mm")
            d.text((x,cy-172),str(i+1),font=_f(44),fill=acc,anchor="mm")
    elif kind=="scales":
        draw_biblical_icon(d,W//2,cy-40,240,"scales",ink,acc)
        for i,(w,sub) in enumerate([("MENE","NUMBERED"),("TEKEL","WEIGHED"),("PERES","DIVIDED")]):
            x=W//2-520+i*520
            d.text((x,H-330),w,font=_f(64),fill=acc,anchor="mm")
            d.text((x,H-262),sub,font=_f(36),fill=ink,anchor="mm")
    elif kind=="doorpost":
        draw_biblical_icon(d,W//2-420,cy,230,"doorpost",ink,acc)
        draw_biblical_icon(d,W//2+330,cy+40,180,"lamb",ink,acc)
        d.text((W//2,H-300),"THE BLOOD ON THE DOOR",font=_f(56),fill=acc,anchor="mm")
    elif kind=="god_fall":
        # Egyptian god glyph crossed out, labelled by scene title upstream
        draw_biblical_icon(d,W//2,cy,230,highlight if isinstance(highlight,str) else "idol",ink,acc)
        _cross_out(d,W//2,cy,265,acc,14)
    else:
        draw_biblical_icon(d,W//2,cy,220,"scroll",ink,acc)
