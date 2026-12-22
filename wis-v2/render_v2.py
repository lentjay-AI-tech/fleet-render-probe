#!/usr/bin/env python3
"""Standalone v2 renderer: wis-plagues / wis-babylon.
Uses ~/workspace/whiteboard-forge-visuals/icons_biblical.py + existing
storyboard durations/narration + audio extracted from existing final.mp4.
Does NOT touch ~/workspace/whiteboard-forge.
1920x1080, PIL frames @8fps piped to ffmpeg, word-populate burned captions,
loudnorm I=-14 TP=-1.5, progress tracker, maps/timeline/diagrams.
"""
import json, math, os, re, subprocess, sys, textwrap
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from icons_biblical import draw_biblical_icon, pick_biblical_icon, draw_diagram, PLAGUES
from PIL import Image, ImageDraw, ImageFont

W,H,FPS=1920,1080,8
BG=(252,250,243); INK=(28,28,34); RED=(196,30,42); GOLD=(176,124,20); TEAL=(14,116,128); NAVY=(30,52,96); SAND=(244,232,205)
FB="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def f(sz,bold=True): return ImageFont.truetype(FB if bold else FR,int(sz))
BASE=Path(__file__).parent

HEAD={
"wis-plagues":["THE NILE TURNED TO BLOOD","PLAGUE 10: EVERY GOD FELL","THE PATTERN IN 10 STRIKES","ISRAEL CRIED UNDER SLAVERY","“LET MY PEOPLE GO”","PHARAOH'S FATAL QUESTION","“WHO IS THE LORD?”","GOD ANSWERED THE KING","ONE GOD AT A TIME","1 · BLOOD — THE STAFF OVER THE NILE","THE RIVER STANK OF DEATH","HAPI COULD NOT SAVE HIS RIVER","THE MAGICIANS COPIED IT","7 DAYS DIGGING FOR WATER","2 · FROGS IN EVERY BED","HEQET BECAME A CURSE","PHARAOH BROKE HIS PROMISE","3 · GNATS FROM THE DUST","THE MAGICIANS FAILED","“THIS IS THE FINGER OF GOD”","PHARAOH WOULD NOT LISTEN","4 · SWARMS OF FLIES","NO FLIES IN GOSHEN","GOD DREW A LINE","5 · LIVESTOCK DIED IN THE FIELDS","APIS COULD NOT PROTECT ONE HERD","ISRAEL'S ANIMALS: NONE DIED","6 · SOOT THROWN TO HEAVEN","BOILS ON MAN AND BEAST","MAGICIANS COULD NOT STAND","7 · HAIL WITH FIRE INSIDE","CROPS SHATTERED, TREES STRIPPED","“I HAVE SINNED”","HIS HEART HARDENED AGAIN","8 · LOCUSTS BLACKENED THE LAND","EVERY GREEN THING EATEN","HIS OWN SERVANTS BEGGED HIM","9 · DARKNESS YOU COULD FEEL","3 DAYS BLIND","RA WENT DARK","LIGHT IN ISRAEL'S HOMES","THE 10TH STRIKE WAS DIFFERENT","10 · FIRSTBORN — ONE NIGHT","BLOOD ON THE DOOR","JUDGMENT PASSED OVER","PHARAOH FINALLY BROKE","10 STRIKES · 10 GODS HUMBLED","NOT JUST STRONGER","EVERY FALSE GOD EXPOSED","MONEY · POWER · PRIDE — ALL FAIL","THE BLOOD POINTS TO A GREATER LAMB","NEXT: BABYLON'S FINAL NIGHT"],
"wis-babylon":["A HAND WROTE ON THE WALL","THAT NIGHT, AN EMPIRE FELL","4 WORDS THAT KILLED BABYLON","A FEAST FOR 1,000 NOBLES","ARMIES OUTSIDE THE WALLS","WINE AND GODS OF GOLD","HE CROSSED THE LINE","THE SACRED VESSELS TAKEN","MADE FOR WORSHIP, NOT PARTYING","DRANK, PRAISING IDOLS OF STONE","FINGERS IN THE LAMPLIGHT","WRITING ON THE PLASTER","HIS KNEES KNOCKED TOGETHER","“BRING THE WISE MEN!”","THIRD IN THE KINGDOM","NOT ONE WORD READ","THE QUEEN MOTHER REMEMBERED","“DANIEL HAS THE SPIRIT”","A CAPTIVE SINCE YOUTH","HE READ WHAT NO ONE COULD","NEAR 80, BEFORE THE KING","“KEEP YOUR GIFTS”","REMEMBER THE KING BEFORE YOU","NEBUCHADNEZZAR HUMBLED LIKE A BEAST","WITH WILD ANIMALS, UNTIL…","“YOU KNEW — AND STAYED PROUD”","LIFTED AGAINST HEAVEN","SO GOD SENT THE HAND","MENE — NUMBERED AND FINISHED","TEKEL — WEIGHED AND WANTING","PERES — DIVIDED AND GIVEN AWAY","MEDES AND PERSIANS, THAT NIGHT","PURPLE AND GOLD FOR DANIEL","PURPLE CANNOT STOP HEAVEN","THAT NIGHT, THE KING WAS KILLED","DARIUS, AGE 62, TOOK THE KINGDOM","DINNER TO DAWN: BABYLON FELL","NOT STRUCK FOR IGNORANCE","HE KNEW — AND MOCKED GOD","PRIDE, DEFINED","TREATING HOLY THINGS AS YOURS","THE SCALES STILL WEIGH EVERY HEART","MERCY BEFORE MIDNIGHT","HUMBLE YOURSELF NOW","NEXT: 10 PLAGUES BROKE EGYPT"],
}
# diagram assignment: idx -> (kind, highlight)
DIAG={
"wis-plagues":{0:("egypt_map",-1),1:("plague_timeline",9),2:("plague_timeline",-1),8:("plague_timeline",-1),
 9:("plague_timeline",0),11:("god_fall","nile"),14:("plague_timeline",1),15:("god_fall","frog"),
 17:("plague_timeline",2),21:("plague_timeline",3),22:("egypt_map",-1),24:("plague_timeline",4),
 25:("god_fall","cow"),27:("plague_timeline",5),30:("plague_timeline",6),34:("plague_timeline",7),
 37:("plague_timeline",8),39:("god_fall","darkness"),41:("plague_timeline",9),43:("doorpost",-1),
 44:("doorpost",-1),46:("plague_timeline",-1),50:("doorpost",-1)},
"wis-babylon":{0:("babylon_night",-1),1:("babylon_map",-1),2:("scales",-1),4:("babylon_map",-1),
 10:("babylon_night",-1),11:("babylon_night",-1),27:("babylon_night",-1),28:("scales",-1),
 29:("scales",-1),30:("scales",-1),31:("babylon_map",-1),34:("babylon_night",-1),
 36:("babylon_night",-1),41:("scales",-1),44:("babylon_night",-1)},
}
CHIPS={
"wis-plagues":[( "EXODUS 7–12","blood"),("EVERY GOD FELL","darkness")],
"wis-babylon":[("DANIEL 5","hand_writing"),("ONE NIGHT","moon_night")],
}
SECOND={"blood":"nile","frog":"house_light","gnat":"dust_soot","fly":"house_light","cow":"pyramid","boils":"magician","hail":"darkness","locust":"hail","darkness":"house_light","lamb":"doorpost","pharaoh":"stone_heart","staff":"nile","magician":"pharaoh","elder":"crown","feast":"wine_cup","gold_vessel":"temple","hand_writing":"lamp","scales":"crown","army":"city_wall","idol":"gold_vessel","wine_cup":"idol","purple_robe":"crown","lion":"crown","exodus":"staff","house_light":"darkness","stone_heart":"pharaoh","moon_night":"doorpost","ziggurat":"city_wall","scroll":"elder","tablet":"hand_writing","crown":"broken_crown","broken_crown":"moon_night","temple":"gold_vessel","city_wall":"army","lamp":"hand_writing","doorpost":"lamb","pyramid":"pharaoh","nile":"blood","dust_soot":"boils","ishtar_gate":"ziggurat"}

ICON_OVERRIDE={"wis-plagues":{12:"magician",26:"cow",32:"stone_heart",49:"crown"},
"wis-babylon":{6:"gold_vessel",12:"crown",23:"lion",37:"tablet",39:"stone_heart",42:"lamp"}}
SECOND_OVERRIDE={"wis-plagues":{12:"pharaoh",49:"idol"},
"wis-babylon":{6:"temple",12:"hand_writing",23:"crown",37:"elder",39:"crown",42:"scales"}}
def wrap(d,text,font,maxw):
    words=text.split(); lines=[]; cur=""
    for wd in words:
        t=(cur+" "+wd).strip()
        if d.textlength(t,font=font)<=maxw: cur=t
        else:
            if cur: lines.append(cur)
            cur=wd
    if cur: lines.append(cur)
    return lines

def base_frame(name,idx,total,prog):
    img=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(img,"RGBA")
    # faint grid + sand band
    for x in range(0,W,96): d.line([(x,0),(x,H)],fill=(232,226,210),width=1)
    for y in range(0,H,96): d.line([(0,y),(W,y)],fill=(232,226,210),width=1)
    d.rectangle([0,0,W,86],fill=NAVY)
    d.text((48,43),"WRITTEN IN SCRIPTURE",font=f(34),fill=(255,255,255),anchor="lm")
    label="10 PLAGUES · EVERY GOD FELL" if name=="wis-plagues" else "BABYLON · THE WRITING ON THE WALL"
    d.text((W-48,43),label,font=f(32),fill=(255,214,120),anchor="rm")
    # tracker bottom above captions
    if name=="wis-plagues":
        # plague progress: highlight by scene ranges
        starts=[9,14,17,21,24,27,30,34,37,41]
        cur=sum(1 for s in starts if idx>=s)-1
        for i,(ic,lbl) in enumerate(PLAGUES):
            x=210+i*168; y=922
            on=i<=cur
            d.ellipse([x-34,y-34,x+34,y+34],outline=RED if i==cur else (INK if on else (170,165,150)),width=5 if i==cur else 3,fill=(255,235,235) if i==cur else None)
            draw_biblical_icon(d,x,y,24,ic,INK if on else (170,165,150),RED)
            d.text((x,y+52),str(i+1),font=f(24),fill=RED if i==cur else INK,anchor="mm")
    else:
        steps=[("feast","FEAST"),("gold_vessel","CUPS"),("hand_writing","HAND"),("scales","WEIGHED"),("broken_crown","FELL")]
        bounds=[3,7,10,28,34]; cur=sum(1 for s in bounds if idx>=s)-1
        for i,(ic,lbl) in enumerate(steps):
            x=360+i*300; y=922; on=i<=cur
            if i<4: d.line([(x+44,y),(x+256,y)],fill=RED if i<cur else (190,185,170),width=5)
            d.ellipse([x-38,y-38,x+38,y+38],outline=RED if i==cur else (INK if on else (170,165,150)),width=5 if i==cur else 3,fill=(255,235,235) if i==cur else None)
            draw_biblical_icon(d,x,y,27,ic,INK if on else (170,165,150),RED)
            d.text((x,y+58),lbl,font=f(23),fill=RED if i==cur else INK,anchor="mm")
    # overall progress hairline
    d.rectangle([0,86,W,92],fill=(220,214,198)); d.rectangle([0,86,int(W*prog),92],fill=RED)
    return img,d

def caption(d,narration,frac):
    words=narration.split()
    # word populate proportional to word length (spoken pace approx)
    weights=[len(w)+2 for w in words]; tot=sum(weights); acc=0; shown=[]
    for w,wt in zip(words,weights):
        acc+=wt
        if frac*1.10>= (acc-wt)/tot: shown.append(w)
    if not shown: shown=[words[0]]
    text=" ".join(shown)
    sz=58
    while sz>30 and d.textlength(text,font=f(sz))>W-160: sz-=2
    font=f(sz); tw=d.textlength(text,font=font)
    d.rounded_rectangle([(W-tw)/2-26,H-78,(W+tw)/2+26,H-14],radius=14,fill=(18,18,24,235))
    d.text((W/2,H-46),text,font=font,fill=(255,255,255),anchor="mm")

def scene_frame(name,scene,frac,prog,total):
    idx=scene["idx"]; img,d=base_frame(name,idx,total,prog)
    head=HEAD[name][idx]
    diag=DIAG[name].get(idx)
    reveal=min(1.0,frac/0.45)  # draw-on first 45%
    if diag:
        kind,hl=diag
        # headline top
        sz=64
        while sz>36 and d.textlength(head,font=f(sz))>W-200: sz-=2
        d.text((W/2,158),head,font=f(sz),fill=INK,anchor="mm")
        d.rectangle([W/2-180,196,W/2+180,204],fill=RED)
        # diagram on overlay, reveal L->R
        ov=Image.new("RGBA",(W,H),(0,0,0,0)); od=ImageDraw.Draw(ov)
        if kind=="doorpost":
            draw_biblical_icon(od,W//2-430,560,240,"doorpost",INK,RED)
            draw_biblical_icon(od,W//2+360,600,185,"lamb",INK,RED)
            od.text((W//2,880),"THE BLOOD ON THE DOOR",font=f(56),fill=RED,anchor="mm")
        elif kind=="scales":
            draw_biblical_icon(od,W//2,500,215,"scales",INK,RED)
            for i,(w_,sub) in enumerate([("MENE","NUMBERED"),("TEKEL","WEIGHED"),("PERES","DIVIDED")]):
                x=W//2-520+i*520
                od.text((x,800),w_,font=f(64),fill=RED,anchor="mm")
                od.text((x,868),sub,font=f(36),fill=INK,anchor="mm")
        else:
            draw_diagram(od,kind,W,H,INK,RED,TEAL,p=max(.2,reveal),highlight=hl)
        # shift diagram up a bit by cropping paste offset -40
        cb=1080 if kind in ("plague_timeline","egypt_map","babylon_map") else 935
        crop=ov.crop((0,225,W,cb)).resize((1840,645))
        mask=Image.new("L",crop.size,0); md=ImageDraw.Draw(mask)
        md.rectangle([0,0,int(crop.size[0]*reveal),crop.size[1]],fill=255)
        img.paste(crop,(40,228),Image.composite(crop.split()[3],Image.new("L",crop.size,0),mask))
        d=ImageDraw.Draw(img,"RGBA")
    else:
        icon=ICON_OVERRIDE[name].get(idx,pick_biblical_icon(scene)); icon2=SECOND_OVERRIDE[name].get(idx,SECOND.get(icon,"scroll"))
        layout=idx%3
        if layout==0:  # hero left, text right
            cx,cy,r=520,520,int(300*(0.82+0.18*reveal))
            d.ellipse([cx-330,cy-330,cx+330,cy+330],fill=SAND,outline=GOLD,width=6)
            d.ellipse([cx-300,cy-300,cx+300,cy+300],outline=RED,width=3)
            draw_biblical_icon(d,cx,cy,r,icon,INK,RED)
            x=960
            lines=wrap(d,head,f(72),820)
            y=330
            for ln in lines: d.text((x,y),ln,font=f(72),fill=INK,anchor="lm"); y+=88
            d.rectangle([x,y-28,x+260,y-20],fill=RED); y+=36
            # supporting icon chip
            if reveal>0.45:
                d.rounded_rectangle([x,y,x+640,y+170],radius=22,fill=(255,255,255),outline=(205,198,180),width=3)
                draw_biblical_icon(d,x+95,y+85,62,icon2,INK,TEAL)
                d.text((x+185,y+85),icon2.replace("_"," ").upper(),font=f(40),fill=NAVY,anchor="lm")
        elif layout==1:  # vs / pair
            sz=66
            while sz>36 and d.textlength(head,font=f(sz))>W-200: sz-=2
            d.text((W/2,170),head,font=f(sz),fill=INK,anchor="mm")
            d.rectangle([W/2-180,208,W/2+180,216],fill=RED)
            for cx,ic,acc in [(560,icon,RED),(1360,icon2,TEAL)]:
                d.ellipse([cx-270,300,cx+270,840],fill=SAND,outline=GOLD,width=6)
                draw_biblical_icon(d,cx,570,int(215*(0.85+0.15*reveal)),ic,INK,acc)
                d.text((cx,878),ic.replace("_"," ").upper(),font=f(36),fill=NAVY,anchor="mm")
            if reveal>0.4:
                d.ellipse([W/2-58,512,W/2+58,628],fill=RED)
                d.text((W/2,570),"VS",font=f(48),fill=(255,255,255),anchor="mm")
                d.line([(830,570),(902,570)],fill=INK,width=7); d.line([(1018,570),(1090,570)],fill=INK,width=7)
        else:  # quote center, icon row
            draw_biblical_icon(d,W/2,360,int(150*(0.85+0.15*reveal)),icon,INK,RED)
            lines=wrap(d,head,f(80),1500); y=590
            for ln in lines: d.text((W/2,y),ln,font=f(80),fill=INK,anchor="mm"); y+=96
            d.rectangle([W/2-200,y-30,W/2+200,y-22],fill=RED)
            if reveal>0.5:
                for i,ic in enumerate([icon2,icon,SECOND.get(icon2,"scroll")]):
                    x=W/2-260+i*260
                    d.ellipse([x-72,y+18,x+72,y+162],outline=GOLD,width=4,fill=(255,255,255))
                    draw_biblical_icon(d,x,y+90,52,ic,INK,TEAL if i!=1 else RED)
    caption(d,scene["narration"],frac)
    return img

def render(name):
    sb=json.loads((BASE/name/"storyboard.json").read_text())
    scenes=sb["scenes"]; total=sum(s["duration"] for s in scenes)
    outdir=BASE/name; outdir.mkdir(parents=True,exist_ok=True)
    audio=outdir/"audio.m4a"
    final=outdir/"final-v2.mp4"
    # pass1 video pipe
    cmd=["ffmpeg","-nostdin","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),
         "-i","/dev/fd/3","-i",str(audio),"-map","0:v","-map","1:a",
         "-vf","fps=24,format=yuv420p","-c:v","libx264","-preset","ultrafast","-threads","2","-crf","20",
         "-af","loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000","-c:a","aac","-b:a","160k",
         "-t",str(total),"-movflags","+faststart",str(final)]
    import os; rfd,wfd=os.pipe(); log=open(outdir/"ffmpeg.log","wb"); p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stderr=log,pass_fds=(rfd,),preexec_fn=lambda: os.dup2(rfd,3)); os.close(rfd); pipe=os.fdopen(wfd,"wb")
    elapsed=0.0; frames=0
    for s in scenes:
        n=max(1,round(s["duration"]*FPS))
        for i in range(n):
            frac=(i+0.5)/n
            img=scene_frame(name,s,frac,(elapsed+frac*s["duration"])/total,len(scenes))
            pipe.write(img.tobytes()); frames+=1
        elapsed+=s["duration"]
        print(name,s["idx"],"done",flush=True)
    pipe.close(); p.wait()
    print(name,"frames",frames,"rc",p.returncode,final,final.stat().st_size)

if __name__=="__main__":
    for n in sys.argv[1:]: render(n)
