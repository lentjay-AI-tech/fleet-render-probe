#!/usr/bin/env python3
# Fresh CFB Shorts build (Pat Flynn seat, 2026-12-24). No SFX. Captions FS110 middle-top.
import os, re, json, base64, subprocess, urllib.request, urllib.error, wave, struct, difflib, sys
PK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'packet')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out'); os.makedirs(OUT, exist_ok=True)
def run(cmd): print('+', ' '.join(cmd[:6]), flush=True); subprocess.run(cmd, check=True)
def dur(p): return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]))

keys = []
for line in os.environ.get('GEMINI_KEYS','').splitlines():
    line=line.strip()
    if not line or line.startswith('#') or '=' not in line: continue
    name,val = line.split('=',1)
    if 'OLDASS' in name.upper(): continue
    val=val.strip().strip('"').strip("'")
    if len(val)>20: keys.append((name.strip(),val))
print('key slots available:', len(keys))
assert keys, 'no gemini keys'

def tts_chunk(text, start_slot):
    body = json.dumps({"contents":[{"parts":[{"text":"Read this aloud exactly as written, plain factual documentary narration, natural human pacing with real breaths between sentences, no added words: "+text}]}],
      "generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Algenib"}}}}}).encode()
    last=None
    for i in range(len(keys)):
        name,key = keys[(start_slot+i)%len(keys)]
        req = urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent',
            data=body, headers={'Content-Type':'application/json','x-goog-api-key':key})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=300))
            data = r['candidates'][0]['content']['parts'][0]['inlineData']['data']
            print('TTS ok slot', (start_slot+i)%len(keys), name)
            return base64.b64decode(data), (start_slot+i)%len(keys)
        except urllib.error.HTTPError as e:
            last=e.code; print('TTS slot', (start_slot+i)%len(keys), name, 'HTTP', e.code)
    raise RuntimeError(f'TTS all slots failed last={last}')

def norm(w): return re.sub(r'[^a-z0-9]','',w.lower())

from faster_whisper import WhisperModel
whisper = WhisperModel('base', device='cpu', compute_type='int8')

meta = json.load(open(os.path.join(PK,'meta.json')))
slot = 0
for ep in ['ep45','ep46']:
    m = meta[ep]; script = open(os.path.join(PK,ep,'script.txt')).read().strip()
    words = script.split()
    sents = re.split(r'(?<=[.])\s+', script)
    chunks=[]; cur=''
    for s in sents:
        if len((cur+' '+s).split())>75 and cur: chunks.append(cur); cur=s
        else: cur=(cur+' '+s).strip()
    if cur: chunks.append(cur)
    pcm=b''
    for c in chunks:
        audio, slot = tts_chunk(c, slot); pcm += audio; slot += 1
    wav = os.path.join(OUT,ep+'-voice.wav')
    with wave.open(wav,'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    vd = dur(wav); print(ep,'voice dur',vd,'words',len(words))
    assert 60 <= vd <= 180, f'duration out of 1-3min: {vd}'
    # whisper word timings
    wav16=os.path.join(OUT,ep+'-voice16.wav')
    run(['ffmpeg','-y','-v','error','-i',wav,'-ar','16000','-ac','1',wav16])
    import numpy as np
    with wave.open(wav16) as wf: raw=wf.readframes(wf.getnframes())
    audio=np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768.0
    segs,_ = whisper.transcribe(audio, word_timestamps=True, language='en')
    wt=[]
    for s in segs:
        for w in (s.words or []): wt.append((w.word.strip(), w.start, w.end))
    transcript=' '.join(w[0] for w in wt)
    sim = difflib.SequenceMatcher(None, [norm(w) for w in words], [norm(w[0]) for w in wt]).ratio()
    print(ep,'whisper words',len(wt),'sim',round(sim,3))
    # align script words to whisper times sequentially by proportional index fallback
    times=[]
    if len(wt)>=len(words)*0.7:
        # difflib alignment
        sm=difflib.SequenceMatcher(None,[norm(w) for w in words],[norm(w[0]) for w in wt],autojunk=False)
        tmap={}
        for tag,i1,i2,j1,j2 in sm.get_opcodes():
            if tag=='equal':
                for k in range(i2-i1): tmap[i1+k]=(wt[j1+k][1],wt[j1+k][2])
        last=(0.0,0.3)
        for i in range(len(words)):
            if i in tmap: last=tmap[i]
            times.append(last)
        # fix non-monotonic / fill gaps by interpolation
        for i in range(len(times)):
            if i and times[i][0]<times[i-1][0]: times[i]=times[i-1]
    else:
        step=vd/len(words); times=[(i*step,(i+1)*step) for i in range(len(words))]
    # ASS captions: 2 words per chunk, FS110, middle-top (alignment 8, MarginV 430)
    def ts(t):
        h=int(t//3600); mi=int(t%3600//60); s=t%60; return f"{h}:{mi:02d}:{s:05.2f}"
    ass=["[Script Info]","ScriptType: v4.00+","PlayResX: 1080","PlayResY: 1920","","[V4+ Styles]",
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
      "Style: Cap,DejaVu Sans,110,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,8,2,8,60,60,430,1","","[Events]",
      "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    cap_words=[]
    for i in range(0,len(words),2):
        grp=words[i:i+2]; cap_words+=grp
        st=times[i][0]; en=times[min(i+1,len(words)-1)][1]
        if en<=st: en=st+0.4
        ass.append(f"Dialogue: 0,{ts(st)},{ts(en)},Cap,,0,0,0,,{' '.join(grp).upper()}")
    assp=os.path.join(OUT,ep+'.ass'); open(assp,'w').write('\n'.join(ass))
    assert cap_words==words, 'caption words != script'
    # video segments with zoompan + xfade 0.45s (transition gap, no SFX)
    imgs=m['images']; n=len(imgs); seg=vd/n; xf=0.45
    inputs=[]; filt=[]
    for i,im in enumerate(imgs):
        inputs+=['-loop','1','-t',str(seg+xf),'-i',os.path.join(PK,ep,im)]
        filt.append(f"[{i}:v]scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,zoompan=z='min(1+0.0009*on,1.12)':d={int((seg+xf)*30)}:s=1080x1920:fps=30,setsar=1[v{i}]")
    cur='v0'; off=seg
    for i in range(1,n):
        filt.append(f"[{cur}][v{i}]xfade=transition=fade:duration={xf}:offset={off:.2f}[x{i}]"); cur=f'x{i}'; off+=seg
    filt.append(f"[{cur}]ass={assp}[vout]")
    silent=os.path.join(OUT,ep+'-silent.mp4')
    run(['ffmpeg','-y','-v','error']+inputs+['-filter_complex',';'.join(filt),'-map','[vout]','-t',str(vd),'-c:v','libx264','-preset','medium','-crf','19','-pix_fmt','yuv420p',silent])
    # audio: voice + music bed low, loudnorm 2-pass -14 / TP -1
    mix=os.path.join(OUT,ep+'-mix.wav')
    run(['ffmpeg','-y','-v','error','-i',wav,'-stream_loop','-1','-i',os.path.join(PK,'music.mp3'),
         '-filter_complex',f"[1:a]volume=0.055,atrim=0:{vd},afade=t=out:st={vd-2}:d=2[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
         '-map','[a]','-ar','48000',mix])
    meas=subprocess.run(['ffmpeg','-i',mix,'-af','loudnorm=I=-14:TP=-1:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True)
    j=json.loads(meas.stderr[meas.stderr.rindex('{'):meas.stderr.rindex('}')+1])
    print(ep,'measured',j)
    final=os.path.join(OUT,ep+'-final.mp4')
    ln=(f"loudnorm=I=-14:TP=-1:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
        f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    run(['ffmpeg','-y','-v','error','-i',silent,'-i',mix,'-filter:a',ln,'-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-shortest',final])
    meas2=subprocess.run(['ffmpeg','-i',final,'-af','loudnorm=I=-14:TP=-1:print_format=json','-f','null','-'],capture_output=True,text=True)
    j2=json.loads(meas2.stderr[meas2.stderr.rindex('{'):meas2.stderr.rindex('}')+1])
    # thumbnail re-letter on proven base plate
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    base=Image.open(os.path.join(PK,ep,'thumb-base.jpg')).convert('RGB').resize((3840,2160))
    d=ImageDraw.Draw(base,'RGBA')
    side=m['thumb_side']
    # dark gradient panel over old hook area only (away from owner face/body)
    if side=='right': x0,x1=1750,3840
    else: x0,x1=0,2300
    panel=Image.new('RGBA',(x1-x0,760),(0,0,0,0)); pd=ImageDraw.Draw(panel)
    for y in range(760): pd.line([(0,y),(x1-x0,y)],fill=(8,8,12,int(215*(1-y/760))))
    base.paste(Image.alpha_composite(base.crop((x0,0,x1,760)).convert('RGBA'),panel).convert('RGB'),(x0,0))
    d=ImageDraw.Draw(base)
    def font(sz):
        for p in ['/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']:
            if os.path.exists(p): return ImageFont.truetype(p,sz)
    def draw_fit(text,y,color,maxw):
        sz=430
        while sz>120:
            f=font(sz)
            if d.textlength(text,font=f,stroke_width=14)<=maxw: break
            sz-=15
        x = x0+70 if side=='left' else x1-70-d.textlength(text,font=f,stroke_width=14)
        d.text((x,y),text,font=f,fill=color,stroke_width=14,stroke_fill=(0,0,0))
        return sz
    draw_fit(m['hook_top'],60,(255,255,255),x1-x0-140)
    draw_fit(m['hook_red'],500,(255,25,25),x1-x0-140)
    thumb=os.path.join(OUT,ep+'-thumb.jpg')
    q=88
    while True:
        base.save(thumb,quality=q)
        if os.path.getsize(thumb)<1950000 or q<55: break
        q-=6
    # contact sheet frames
    run(['ffmpeg','-y','-v','error','-i',final,'-vf','fps=1/12,scale=270:480,tile=4x3','-frames:v','1',os.path.join(OUT,ep+'-frames.jpg')])
    qc={'ep':ep,'title':m['title'],'duration_s':round(dur(final),2),'voice_s':round(vd,2),'words':len(words),
        'whisper_sim':round(sim,3),'transcript':transcript,'caption_words_match':cap_words==words,
        'caption_chunks':(len(words)+1)//2,'lufs':float(j2['input_i']),'true_peak':float(j2['input_tp']),
        'thumb_bytes':os.path.getsize(thumb),'thumb_size':[3840,2160],'sfx':False,'transition_s':xf}
    json.dump(qc,open(os.path.join(OUT,ep+'-qc.json'),'w'),indent=1)
    print(json.dumps({k:v for k,v in qc.items() if k!='transcript'}))
print('BUILD DONE')
