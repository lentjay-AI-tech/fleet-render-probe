import hashlib,json,os,re,subprocess
def run(c): print("+"," ".join(c)[:130],flush=True); return subprocess.run(c,check=True,capture_output=True,text=True)
def sha(p):
 h=hashlib.sha256()
 with open(p,"rb") as f:
  for b in iter(lambda:f.read(1<<20),b""): h.update(b)
 return h.hexdigest()
def loud(p):
 r=subprocess.run(["ffmpeg","-i",p,"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True)
 return json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}",r.stderr,re.S).group(0))
def probe(p): return json.loads(run(["ffprobe","-v","quiet","-print_format","json","-show_format","-show_streams",p]).stdout)
os.makedirs("final",exist_ok=True)
files={"master":"TSF_Day101_3DarkRules_1080p.mp4","shrunk":"TSF_Day101_3DarkRules_1080p-shrunk.mp4","out4k":"TSF_Day101_3DarkRules_4K.mp4"}
results={}
for k,src in files.items():
 dst="final/"+os.path.basename(src)
 run(["ffmpeg","-y","-v","error","-i",src,"-map","0:v","-map","0:a","-c:v","copy","-af","volume=0.80dB,alimiter=limit=0.70:level=false","-c:a","libmp3lame","-b:a","192k","-movflags","+faststart",dst])
 for rnd in range(4):
  lm=loud(dst); ii,tp=float(lm["input_i"]),float(lm["input_tp"]); print(k,"loud",ii,tp,flush=True)
  if -14.4<=ii<=-13.6 and tp<=-1.3: break
  g=min(-14.0-ii,-1.5-tp) if tp>-1.3 else -14.0-ii
  tmp=dst+".tmp.mp4"
  run(["ffmpeg","-y","-v","error","-i",dst,"-map","0:v","-map","0:a","-c:v","copy","-af",f"volume={g:.2f}dB,alimiter=limit=0.70:level=false","-c:a","libmp3lame","-b:a","192k","-movflags","+faststart",tmp])
  os.replace(tmp,dst)
 pr=probe(dst); lm=loud(dst)
 results[k]={"path":dst,"sha256":sha(dst),"bytes":os.path.getsize(dst),"duration_s":float(pr["format"]["duration"]),"loudnorm":lm,
  "streams":[{x:s.get(x) for x in ("codec_type","codec_name","width","height")} for s in pr["streams"]]}
 print(k,results[k]["sha256"],results[k]["bytes"],results[k]["duration_s"],lm["input_i"],lm["input_tp"],flush=True)
credits=json.load(open("credits.json"))
chapters=['0:00 The Email That Steals Your Day','0:25 3 Drills, 1 Question','0:48 Drill 1: Look Down From Above','2:38 A Man Can Lose The Night',"3:01 Seneca's Evening Audit",'3:44 Drill 2: Write 3 Lines','4:56 Drill 3: Standards Without Scorekeeping',"5:39 Cicero's Archer",'6:44 The 2 Columns','7:42 See It At Its True Size']
def compact(c):
 title=re.sub(r"\.(jpg|jpeg|png)$","",re.sub(r"^File:","",c["title"]),flags=re.I)
 title=re.sub(r"\s+"," ",title).strip()[:18].rstrip()
 artist=re.sub(r"\s+"," ",c["artist"]).strip()[:11].rstrip()
 return f"{c['cue']+1} {title}·{artist}·{c['license']}" if artist else f"{c['cue']+1} {title}·{c['license']}"
credit_lines=[compact(c) for c in credits]
desc=("Seneca ended the midnight replay with 3 questions, and Marcus Aurelius shrank every insult by zooming out. Subscribe to The Stoic Frame for daily Stoic discipline that holds under real pressure.\n\n"
"Day 101. 3 drills in 1 session:\n1. The View from Above (Meditations 7.48, Discourses 1.14): zoom out until the problem is its true size.\n2. The Evening Audit (Seneca, On Anger 3.36; Enchiridion 16): close the day in 3 honest lines.\n3. Standards Without Scorekeeping (Cicero, De Finibus 3.22; Meditations 8.32): aim fully, release the wind.\n\n"
"Get The Inner Citadel, the 90-Day Stoic Action Workbook:\nStarter ($4.99): https://buy.stripe.com/8x2cMY9Jd4YqgaO2fy73G0R\nPro ($14.99): https://buy.stripe.com/aFa28k9JdaiK6AedYg73G0S\nVIP ($39.99): https://buy.stripe.com/6oU9AM1cHgH8f6K8DW73G0T\n\n"
"Recommended Stoic editions (Amazon Associates, tag=sovereignco05-20):\nhttps://www.amazon.com/s?k=Marcus+Aurelius+Meditations+Hays&tag=sovereignco05-20\n\nChapters:\n"+"\n".join(chapters)+
"\n\nVisual credits (Wikimedia Commons, 88 stills; full titles in pinned credits):\n"+"\n".join(credit_lines)+"\n\n#Stoicism #MarcusAurelius #Seneca #MensMentalHealth")
open("final/description.txt","w").write(desc)
print("desc chars",len(desc),"credits",len(credit_lines),flush=True)
assert len(desc)<=5000 and len(credit_lines)==88
# caption overlap proof from ass
ev=[]
for ln in open("captions.ass"):
 m=re.match(r"Dialogue: 0,(\d+):(\d+):([\d.]+),(\d+):(\d+):([\d.]+),Cap,,0,0,0,,(.*)",ln)
 if m:
  s=int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3)); e=int(m.group(4))*3600+int(m.group(5))*60+float(m.group(6))
  ev.append((s,e,m.group(7)))
overlaps=sum(1 for i in range(len(ev)-1) if ev[i][1]>ev[i+1][0]+0.011)
words=json.load(open("words.json")); gaps=[words[i+1]["s"]-words[i]["e"] for i in range(len(words)-1)]
r=subprocess.run(["ffmpeg","-i",results["master"]["path"],"-af","silencedetect=noise=-45dB:d=0.8","-f","null","-"],capture_output=True,text=True)
sils=re.findall(r"silence_duration: ([\d.]+)",r.stderr)
qc={"fix":"SEND_BACK87-finalize","source_run":51587802121,"chapters":chapters,"description_chars":len(desc),"credit_lines":len(credit_lines),
 "caption_events":len(ev),"caption_overlaps":overlaps,"caption_max_chars":max(len(e[2]) for e in ev),
 "words":len(words),"last_word_end":words[-1]["e"],"max_word_gap":round(max(gaps),3),
 "silences_over_0_8s_at_-45dB":[float(x) for x in sils],
 "distinct_assets":len({c['sha256'] for c in credits}),"credits_titles":[c["title"] for c in credits],
 "flagged":{str(i):credits[i]["title"] for i in (9,17,26,41,44,46,53,61,62,71)},**results}
json.dump(qc,open("final/qc.json","w"),indent=1)
for f in ("credits.json","captions.ass","words.json","asr.json","contact36.jpg","contact88.jpg","frame_5.jpg","frame_60.jpg","frame_180.jpg","frame_300.jpg","frame_420.jpg","frame_490.jpg","frame_caption.jpg","frame_last.jpg"):
 if os.path.exists(f): subprocess.run(["cp",f,"final/"+f])
print(json.dumps({k:qc[k] for k in ("description_chars","caption_overlaps","max_word_gap","silences_over_0_8s_at_-45dB","distinct_assets")},indent=1))
print("DONE_FINALIZE")
