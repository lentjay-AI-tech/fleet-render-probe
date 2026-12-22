#!/usr/bin/env python3
import json,os,re,subprocess,hashlib,sys,urllib.parse,html
W=os.getcwd(); V3=os.path.join(W,'v3'); os.makedirs('out',exist_ok=True); os.makedirs('footage3',exist_ok=True)
def run(cmd,check=True):
 print('+',' '.join(str(c)[:90] for c in cmd[:6]),flush=True)
 r=subprocess.run(cmd,capture_output=True,text=True)
 if check and r.returncode: print(r.stdout[-1500:],r.stderr[-2500:]); sys.exit(1)
 return r
def probe(f):
 r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration,size','-of','csv=p=0',f],capture_output=True,text=True)
 d,s=r.stdout.strip().split(','); return float(d),int(s)
def sha(f):
 h=hashlib.sha256()
 with open(f,'rb') as fh:
  for c in iter(lambda:fh.read(1<<20),b''): h.update(c)
 return h.hexdigest()
cuts=json.load(open(f'{V3}/cuts.json')); TCUTS=[tuple(x) for x in cuts['truths_cuts']]; MCUTS=[tuple(x) for x in cuts['money_extra_cuts_v2']]
EDL=[tuple(x) for x in json.load(open('money-cut-edl.json'))['cuts']]
def shift(t,cs):
 s=0.0
 for a,b in cs:
  if t>=b: s+=b-a
  elif t>a: return a-s
 return t-s
def keeps(cs,end):
 out=[];prev=0.0
 for a,b in sorted(cs):
  if a>prev: out.append((prev,min(a,end)))
  prev=max(prev,b)
 if prev<end: out.append((prev,end))
 return [(a,b) for a,b in out if b-a>0.05]
def build_audio(src,cs,end,out):
 ks=keeps(cs,end)
 fc=';'.join(f'[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}]' for i,(a,b) in enumerate(ks))
 fc+=';'+''.join(f'[a{i}]' for i in range(len(ks)))+f'concat=n={len(ks)}:v=0:a=1[aout]'
 run(['ffmpeg','-v','error','-y','-i',src,'-filter_complex',fc,'-map','[aout]','-c:a','aac','-b:a','192k','-ar','48000',out])
 print(out,probe(out),'keeps',len(ks)); return ks
# captions
def parse_srt(p):
 txt=open(p).read().strip(); out=[]
 for blk in re.split(r'\n\s*\n',txt):
  ls=blk.strip().splitlines()
  if len(ls)<3: continue
  m=re.match(r'(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)',ls[1])
  if not m: continue
  a=int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3).replace(',','.'))
  b=int(m.group(4))*3600+int(m.group(5))*60+float(m.group(6).replace(',','.'))
  out.append([a,b,' '.join(ls[2:]).strip()])
 return out
FIXES={'3 to 5 seconds.':'Three to five seconds.','Starr':'Star','at shelf':'itself'}
def clamp(cues,max_end):
 out=[[a,min(b,max_end),t] for a,b,t in cues if a<max_end]
 assert out and out[-1][1]<=max_end+0.001,out[-1]
 return out
def retime(cues,cs):
 out=[]
 for a,b,t in cues:
  if any(x in t.lower() for x in ['welcome to this explainer','wrap up this explainer','dive right into section one','in the next explainer']): continue
  if any(a>=x and b<=y for x,y in cs): continue
  # clamp overlaps
  for x,y in cs:
   if a<x<b<=y: b=x
   if x<=a<y<b: a=y
  if b-a<0.08: continue
  t=re.sub(r'\s+',' ',t).strip()
  for k,v in FIXES.items(): t=t.replace(k,v)
  out.append([shift(a,cs),shift(b,cs),t])
 return out
def split_cue(a,b,t,maxlen=44):
 words=t.split(); 
 if len(t)<=maxlen: return [[a,b,t]]
 groups=[];cur=''
 for w in words:
  if len(cur)+len(w)+1>maxlen and cur: groups.append(cur);cur=w
  else: cur=(cur+' '+w).strip()
 if cur: groups.append(cur)
 tot=sum(len(g) for g in groups); out=[];s=a
 for g in groups:
  e=s+(b-a)*len(g)/tot; out.append([s,e,g]);s=e
 out[-1][1]=b; return out
def ass_time(t):
 h=int(t//3600);m=int(t%3600//60);s=t%60; return f'{h}:{m:02d}:{s:05.2f}'
def build_ass(cues,path):
 lines=['[Script Info]','ScriptType: v4.00+','PlayResX: 1920','PlayResY: 1080','WrapStyle: 2','[V4+ Styles]',
 'Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding',
 'Style: Cap,DejaVu Sans,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,4,0,1,4,2,2,80,80,48,1',
 '[Events]','Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text']
 events=0;maxlen=0
 for a,b,t in cues:
  for sa,sb,st in split_cue(a,b,t):
   words=st.split(); weights=[len(w)+1 for w in words]; tot=sum(weights); s=sa
   for i,w in enumerate(words):
    e=sb if i==len(words)-1 else s+(sb-sa)*weights[i]/tot
    txt=' '.join(words[:i+1]); maxlen=max(maxlen,len(txt))
    assert txt.count(' ')==i, txt
    lines.append(f'Dialogue: 0,{ass_time(s)},{ass_time(max(e,s+0.04))},Cap,,0,0,0,,{txt}'); events+=1; s=e
 open(path,'w').write('\n'.join(lines)+'\n')
 return {'cues':len(cues),'events':events,'max_line_chars':maxlen,'space_gate':'PASS assert spaces=words-1 every event'}
def write_srt(cues,path):
 def ts(t):
  h=int(t//3600);m=int(t%3600//60);s=t%60; return f'{h:02d}:{m:02d}:{s:06.3f}'.replace('.',',')
 with open(path,'w') as f:
  for i,(a,b,t) in enumerate(cues,1): f.write(f'{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n')
# footage sourcing
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36'
used=set(); cache={}
BAD=('bikers','motorcycle','online-payment','budget-planning','boat','candlestick','stock-market','stock-chart','crypto','capsule','pills','jacket','clothing','store-assistant','laboratory','scientist','gamer','headphones','youtuber','video-editor','editing-a-video','audiovisual','data-center','server','matrix-with','code','green-text','heap-of-old-money','coins','plaid','counting-a-wad','blurry','police-car','hud','temp-','strobe','flashing','premium','vr-','vr-headset','crypto','euro','popcorn','barista','toilet','nft','printer','extension-cord','electric-fan','garbage','shoveling-trash','coins-in-a-jar','watching-tv','video-game','playing-video','dog-','beach','reading','park','eyeliner','makeup','fisherman','vacuum','boots','cashier','ultrasound','gopro','air-lines','tv-remote','movie','funny-video','laughing','relax','serene','tranquil','seaside','solitude','cozy','festive','clothes','clothing','ground-floor','shadows-on')
def coverr(query):
 if query in cache: return cache[query]
 r=subprocess.run(['curl','-s','-L','--max-time','30','-A',UA,'https://coverr.co/s?q='+urllib.parse.quote(query)],capture_output=True,text=True)
 slugs=[]
 for s in re.findall(r'cdn\.coverr\.co/videos/(coverr-[a-z0-9-]+)/720p\.mp4',r.stdout):
  if s not in slugs and not any(x in s for x in BAD): slugs.append(s)
 cache[query]=slugs; return slugs

mixcache={}
def mixkit(cat):
 if cat in mixcache: return mixcache[cat]
 r=subprocess.run(['curl','-s','-L','--max-time','30','-A',UA,f'https://mixkit.co/free-stock-video/{cat}/'],capture_output=True,text=True)
 out=[]
 for slug,i in re.findall(r'/free-stock-video/([a-z0-9-]+)-(\d+)/',r.stdout):
  if slug not in [x[0] for x in out] and not any(x in slug for x in BAD): out.append((slug,i))
 mixcache[cat]=out; return out
def pick(query,fallback):
 kw=[w for w in re.findall(r'[a-z]+',query.lower()) if len(w)>3]
 queries=[]
 for q in [query,' '.join(kw[:2]),kw[0] if kw else query,kw[-1] if kw else query,' '.join(kw[-2:])]:
  if q and q not in queries: queries.append(q)
 SYN={'factory':['factory machine','industrial machinery','manufacturing'],'warehouse':['warehouse worker','forklift warehouse'],'quality':['quality control','inspection worker'],'data':['data analysis','business chart'],'money':['counting cash','dollar bills'],'assembly':['assembly line','production line'],'customer':['customer support headset'],'office':['office workers team'],'writing':['writing notes'],'mountain':['mountain hiking'],'brain':['brain neurons'],'phone':['scrolling smartphone']}
 for k,v in SYN.items():
  if k in kw:
   for q in v:
    if q not in queries: queries.append(q)
 for q in queries:
  STRONG={'factory','warehouse','forklift','assembly','production','quality','inspection','data','dashboard','analytics','counting','money','business','office','team','meeting','customer','headset','professional','writing','notebook','story','book','mountain','journey','brain','phone','scrolling','audience','cinema','chart','graph','mathematics'}
  need=[k for k in kw if k in STRONG] or kw
  cands=[x for x in sorted(coverr(q),key=lambda s:-sum(1 for k in kw if k in s)) if sum(1 for k in need if k in x)>=1]
  for s_ in cands:
   if s_ in used: continue
   used.add(s_); return {'title':s_,'direct':f'https://cdn.coverr.co/videos/{s_}/720p.mp4','source':'Coverr','license':'Coverr License free commercial incl monetized YouTube'}
 CAT={'factory':'factory','warehouse':'warehouse','money':'money','counting':'money','data':'data','dashboard':'data','analytics':'data','chart':'chart','graph':'chart','writing':'writing','notebook':'writing','story':'writing','mountain':'mountain','journey':'mountain','brain':'brain','phone':'smartphone','scrolling':'smartphone','book':'book','audience':'audience','assembly':'factory','production':'factory','quality':'factory','inspection':'factory','forklift':'warehouse','business':'business','office':'business','team':'business','meeting':'business','professional':'business','customer':'business','headset':'business','cinema':'cinema','mathematics':'chart'}
 for k in kw:
  cat=CAT.get(k)
  if not cat: continue
  for slug,i in mixkit(cat):
   if slug in used: continue
   used.add(slug); return {'title':slug,'direct':f'https://assets.mixkit.co/videos/{i}/{i}-720.mp4','source':'Mixkit','license':'Mixkit License free'}
 for a in fallback:
  t=(a.get('title','')+' '+a['direct']).lower() if a else ''
  if a and a['direct'] not in used and a.get('title') not in used and not any(x in t for x in BAD):
   used.add(a['direct']); used.add(a.get('title')); return a
 for q in ['factory workers','warehouse forklift','quality inspection','data dashboard','counting money','office team meeting','assembly line production','business office','writing notebook','mountain journey','person scrolling phone','reading book']:
  qk=[w for w in q.split() if len(w)>3]
  for s_ in coverr(q):
   if s_ not in used and sum(1 for k in qk if k in s_)>=1:
    used.add(s_); return {'title':s_,'direct':f'https://cdn.coverr.co/videos/{s_}/720p.mp4','source':'Coverr','license':'Coverr License free commercial incl monetized YouTube'}
 return None
def contact(frames_labels,path,cols=4):
 from PIL import Image,ImageDraw
 rows=(len(frames_labels)+cols-1)//cols
 sheet=Image.new('RGB',(cols*480,rows*300),'black'); dr=ImageDraw.Draw(sheet)
 for i,(fr,label) in enumerate(frames_labels):
  try: im=Image.open(fr).convert('RGB')
  except: im=Image.new('RGB',(480,270),'gray')
  x,y=(i%cols)*480,(i//cols)*300; sheet.paste(im,(x,y)); dr.text((x+6,y+274),label[:78],fill='yellow')
 sheet.save(path,quality=82)

GRAPHICS={
('truths',7):('REPEATABLE BLUEPRINTS',['Industry professionals','Highly specific structure','Built, not improvised'],'Story frameworks'),
('truths',12):('3-ACT STRUCTURE',['1  Setup','2  Confrontation','3  Resolution'],'Broad container'),
('truths',15):("HERO'S JOURNEY",['Medium complexity','Psychological evolution','Mythic transformation'],'12 stages'),
('truths',19):('12 STAGES',['Ordinary world -> Call','Threshold -> Trials','Ordeal -> Return'],'Hero\'s Journey'),
('truths',22):('SAVE THE CAT',['Pacing the commercial blockbuster','15 beats','Relentless momentum'],'Blake Snyder'),
('truths',24):('BLAKE SNYDER',['Originally for Hollywood screenplays','Save the Cat','15 highly specific beats'],'Named source: Blake Snyder'),
('truths',26):('BEATS BY PERCENTAGE',['Page percentages','Precise pacing math','No middle sag'],'Save the Cat'),
('truths',27):('10%  /  25%',['Catalyst hits at 10%','Hero commits at 25%','Tension controlled'],'Save the Cat beats'),
('truths',28):('50%  /  75%',['Midpoint: stakes escalate','75%: rock bottom','Then the climb'],'Save the Cat beats'),
('truths',30):('THE HATE U GIVE',['Bestseller','Catalyst at exactly 5%','Star witnesses tragedy'],'Named example'),
('truths',33):('MINORITY REPORT',['Cinematic reveal','Future-predicting cop','Final beat approaches'],'Named film'),
('truths',35):('FINAL IMAGE',['Mirrors opening image','Or directly contrasts it','Proves the change'],'Beat 15'),
('truths',36):('TWO POWERHOUSES',['Save the Cat = commercial pacing','Hero\'s Journey = mythic resonance','Pick by purpose'],'Framework choice'),
('truths',39):('DAN HARMON STORY CIRCLE',['TV writer\'s Story Circle','Eight Point Loop','Built for episodic TV'],'Named source: Dan Harmon'),
('truths',41):('8-POINT LOOP',['You -> Need -> Go','Search -> Find -> Take','Return -> Change'],'Dan Harmon'),
('truths',42):('THE CIRCLE',['Enters unfamiliar situation','Adapts, gets what they wanted','Pays a heavy price'],'Story Circle'),
('truths',43):('THE MATRIX',['Neo leaves his familiar world','Enters the unfamiliar','Story Circle in action'],'Named film: The Matrix'),
('truths',44):('THE PRICE',['Neo adapts to the real world','Morpheus is captured','He risks everything'],'The Matrix'),
('truths',45):('NEO RETURNS',['Back to the simulation','World unchanged','Neo transformed'],'The Matrix'),
('truths',47):('WHICH FRAMEWORK?',['Fantasy / deep arcs: Hero\'s Journey','Fast TV: Story Circle','Commercial pacing: Save the Cat'],'Framework choice'),
('truths',48):('FIX THE SAGGING MIDDLE',['Save the Cat beats','Commercial momentum','Attention never slips'],'Save the Cat'),
('money',5):('$300,000',['Average savings','Single Black Belt project','3-6 month project'],'Source: MoreSteam Black Belt'),
('money',19):('LEAN = MUDA',['Muda = waste','Activity with zero value','Remove it systematically'],'Lean'),
('money',21):('SIX SIGMA',['Targets process variation','Targets defects','Hard statistics'],'Six Sigma'),
('money',23):('GOLD STANDARD',['Six Sigma quality','Defects restricted','Mathematically proven'],'3.4 per million'),
('money',24):('3.4 PER MILLION',['3.4 defects','Per million opportunities','Fewer than 4 errors'],'Six Sigma'),
('money',27):('Y = f(X)',['Y = critical output','X = process inputs','Fix inputs, fix output'],'Transfer function'),
('money',28):('INPUTS -> OUTPUT',['Output is a function of inputs','Predictable outcomes','No guessing'],'Y = f(X)'),
('money',32):('DOWNTIME: 8 WASTES',['Defects  Overproduction  Waiting','Non-utilized talent  Transportation','Inventory  Motion  Extra processing'],'8 wastes'),
('money',33):('DEFECTS + OVERPRODUCTION',['Defects = rework, money trashed','Overproduction = tied-up capital','Both leak profit'],'DOWNTIME'),
('money',36):('INVENTORY',['Too much raw material','Damage risk','Obsolescence risk'],'DOWNTIME'),
('money',39):('COST OF POOR QUALITY',['Variation becomes cost','Rework + lost customers','Wasted materials'],'COPQ'),
('money',41):('100% PREVENTABLE',['Direct financial penalty','Caused by chaos','Preventable by system'],'Cost of poor quality'),
('money',43):('DMAIC',['Define  Measure  Analyze','Improve  Control','The framework'],'DMAIC'),
('money',44):('MEASURE',['Baseline performance','Hard data collected','Feelings tossed out'],'DMAIC step 2'),
('money',45):('ANALYZE',['True root causes','Exact failure points','No guessing allowed'],'DMAIC step 3'),
('money',46):('IMPROVE + CONTROL',['Targeted data-backed solutions','Then control the process','Gains do not evaporate'],'DMAIC steps 4-5'),
('money',48):('SALARY vs SAVINGS',['Black Belt ~$137,000 salary','~$300,000 saved per project','Return on investment'],'Source: MoreSteam'),
('money',50):('$137,000 -> $300,000',['Hire the Black Belt','One project return','Fund as many as possible'],'ROI math'),
('money',51):('GREEN BELT',['~$124,000 salary','Quarter-million delivery','Still massive ROI'],'Belt economics'),
('money',53):('MILES SIMMONS',['Black Belt case','Defects cut 25%','Saved $500,000/year'],'Reported example: 6sigmacertificationonline'),
('money',55):('DMAIC APPLIED',['Measured failure points','Eliminated variation','No shortcuts taken'],'Miles Simmons case'),
('money',58):('VILLANOVA / ASQ',['$2 saved','Per $1 invested','Six Sigma organizations'],'Source: Villanova citing ASQ'),
('money',60):('2 : 1 ROI',['Proven ratio','Not a buzzword','Business strategy'],'Villanova / ASQ'),
}
QUERIES={
('truths',1):'phone scrolling close up',('truths',2):'finger scrolling smartphone away',('truths',3):'brain scan computer screen',('truths',4):'drawing human brain art',('truths',5):'cinema audience emotional',('truths',6):'brain scan large screen doctor',('truths',8):'handwriting notebook desk',('truths',9):'cinema audience seats watching',('truths',10):'blueprint foundation building plan',('truths',11):'writer notebook thinking',('truths',13):'building construction frame structure',('truths',14):'bookshelf framework books',('truths',16):'film editing timeline screen',('truths',17):'traveler road journey map',('truths',18):'reading psychology book',('truths',20):'doorway threshold light entering',('truths',21):'returning home sunrise road',('truths',23):'audience watching screen attention',('truths',25):'book pages flipping close',('truths',29):'heartbeat monitor hospital',('truths',31):'woman thinking decision debate',('truths',32):'hesitating doorway threshold',('truths',34):'future city street walking',('truths',37):'mountain traveler journey path',('truths',38):'roller coaster ride',('truths',40):'television writers room office',('truths',46):'writing desk notebook tools',('truths',49):'writers team meeting table',('truths',50):'reading book brain learning',('truths',51):'captivated reading book close',('truths',52):'notebook skeleton sketch writing',('truths',53):'theater audience stage lights',
('money',1):'counting cash money desk',('money',2):'forklift factory chaos',('money',3):'factory machines production capacity',('money',4):'data dashboard analytics screen',('money',6):'statistical analysis business chart',('money',7):'profit growth business office',('money',8):'factory manager walking floor',('money',9):'warehouse cash hiding boxes',('money',10):'loading dock forklift pallets',('money',11):'factory worker old machine',('money',12):'chaotic factory floor workers',('money',13):'industrial machinery grinding',('money',14):'expedited shipping truck highway',('money',15):'team meeting prioritizing office',('money',16):'automated factory machine production',('money',17):'customer handshake value business',('money',18):'engineer quality inspection factory',('money',20):'factory waste trash bin',('money',22):'modern factory building exterior',('money',25):'bank transactions counter customer',('money',26):'aerial factory production plant',('money',29):'conveyor belt production inputs',('money',30):'conveyor belt sealer machine',('money',31):'parcels conveyor belt warehouse',('money',34):'employees waiting queue line',('money',35):'warehouse inventory shelves worker',('money',37):'assembly worker motion factory',('money',38):'customer checkout counter purchase',('money',40):'empty store lost customers',('money',42):'manager factory floor declaring',('money',47):'control chart dashboard monitoring',('money',49):'investment calculator money growth',('money',52):'professionals spreadsheet office team',('money',54):'bottleneck assembly line factory',('money',56):'assembly line workers variation',('money',57):'calm factory production line',('money',59):'office branding meeting presentation',('money',61):'business strategy city skyline',('money',62):'chaotic office desk papers',('money',63):'freight truck warehouse roadmap',('money',64):'forklift driver warehouse operating'}
def card_png(name,i,path):
 from PIL import Image,ImageDraw,ImageFont
 title,lines,foot=GRAPHICS[(name,i)]
 im=Image.new('RGB',(1920,1080),(12,16,28)); dr=ImageDraw.Draw(im)
 dr.rectangle([0,0,1920,18],fill=(220,40,40)); dr.rectangle([120,150,180,930],fill=(245,180,40))
 F=lambda s,b=True: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if b else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',s)
 dr.text((240,170),title,font=F(92),fill='white')
 y=360
 for l in lines: dr.text((240,y),l,font=F(56,False),fill=(220,230,245)); y+=105
 dr.text((240,950),foot,font=F(38,False),fill=(245,180,40))
 im.save(path)
def fit_ok(a,q):
 SYN={'brain':['brain','scan','neuron'],'cinema':['cinema','audience','movie'],'audience':['audience','cinema','crowd'],'factory':['factory','industrial','manufacturing','production'],'warehouse':['warehouse','forklift','inventory'],'money':['money','cash','counting','banknote','dollar'],'cash':['cash','money','counting'],'customer':['customer','checkout','store'],'office':['office','business','team','coworker'],'writing':['writing','notebook','handwriting'],'notebook':['notebook','writing'],'book':['book','pages','reading'],'phone':['phone','smartphone','scrolling'],'smartphone':['smartphone','phone','scrolling'],'scrolling':['scrolling','smartphone','phone'],'data':['data','dashboard','chart','analytics'],'dashboard':['dashboard','data','chart'],'chart':['chart','graph','data'],'conveyor':['conveyor','belt','parcels'],'assembly':['assembly','production','factory'],'worker':['worker','workers','employee'],'workers':['workers','worker','team'],'team':['team','coworkers','office'],'meeting':['meeting','team','office'],'truck':['truck','freight','shipping'],'shipping':['shipping','truck','freight'],'doorway':['doorway','door','threshold','entering'],'threshold':['threshold','doorway','door'],'journey':['journey','traveler','mountain','road'],'traveler':['traveler','journey','walking'],'mountain':['mountain','journey'],'reading':['reading','book','pages'],'pages':['pages','book'],'film':['film','cinema','editing'],'editing':['editing','editor','production'],'television':['television','tv','writers'],'writers':['writers','writing','office'],'theater':['theater','audience','stage'],'stage':['stage','theater'],'heartbeat':['heartbeat','heart','monitor'],'decision':['decision','thinking'],'thinking':['thinking','contemplative'],'hesitating':['hesitating','doorway','waiting'],'waiting':['waiting','queue','line'],'queue':['queue','waiting','line'],'inventory':['inventory','warehouse','shelves'],'shelves':['shelves','warehouse','inventory'],'bottleneck':['bottleneck','assembly','factory'],'chaotic':['chaotic','chaos','factory'],'chaos':['chaos','chaotic','office'],'profit':['profit','money','growth'],'growth':['growth','profit','chart'],'investment':['investment','money','calculator'],'calculator':['calculator','money'],'statistical':['statistical','chart','data','analysis'],'analysis':['analysis','chart','data'],'inspection':['inspection','quality','engineer'],'quality':['quality','inspection'],'engineer':['engineer','inspection','factory'],'manager':['manager','factory','business'],'handshake':['handshake','customer','business'],'value':['value','customer','business'],'automated':['automated','robot','machine'],'machine':['machine','machinery','factory'],'machinery':['machinery','machine','industrial'],'industrial':['industrial','factory','machinery'],'production':['production','factory','manufacturing'],'aerial':['aerial','factory','view'],'exterior':['exterior','building','factory'],'building':['building','architecture','factory'],'construction':['construction','building'],'blueprint':['blueprint','architecture','plan'],'foundation':['foundation','building','blueprint'],'bookshelf':['bookshelf','books','book'],'captivated':['captivated','reading','book'],'skeleton':['skeleton','sketch','notebook'],'sketch':['sketch','drawing','notebook'],'drawing':['drawing','artist','sketch'],'artist':['artist','drawing'],'scan':['scan','brain','tablet'],'screen':['screen','monitor','computer'],'computer':['computer','laptop','screen'],'monitor':['monitor','screen'],'future':['future','city'],'city':['city','street'],'street':['street','city','walking'],'returning':['returning','home','road','walking'],'home':['home','house','road'],'sunrise':['sunrise','morning','road'],'road':['road','journey','walking'],'walking':['walking','road','street'],'roller':['roller','coaster','ride'],'coaster':['coaster','roller'],'empty':['empty','store','closed'],'store':['store','shop','customer'],'checkout':['checkout','counter','customer'],'counter':['counter','checkout'],'bank':['bank','transactions','money'],'transactions':['transactions','bank','payment'],'loading':['loading','dock','forklift'],'dock':['dock','loading','warehouse'],'pallets':['pallets','forklift','warehouse'],'forklift':['forklift','warehouse'],'operating':['operating','driver','forklift'],'driver':['driver','forklift'],'freight':['freight','truck'],'roadmap':['roadmap','truck','warehouse'],'calm':['calm','factory','production'],'branding':['branding','meeting','presentation'],'presentation':['presentation','meeting','office'],'strategy':['strategy','business','skyline'],'skyline':['skyline','city','business'],'papers':['papers','desk','office'],'desk':['desk','office','writing'],'tools':['tools','desk','writing'],'learning':['learning','reading','book'],'emotional':['emotional','audience','cinema'],'seats':['seats','audience','cinema'],'watching':['watching','audience','screen'],'attention':['attention','audience','watching'],'flipping':['flipping','pages','book'],'close':['close','close-up'],'finger':['finger','scrolling','smartphone'],'away':['away','scrolling'],'line':['line','assembly','production'],'belt':['belt','conveyor'],'parcels':['parcels','conveyor','warehouse'],'sealer':['sealer','machine','conveyor'],'variables':['variables','conveyor','factory'],'inputs':['inputs','conveyor','production'],'variation':['variation','assembly','factory'],'control':['control','chart','dashboard'],'monitoring':['monitoring','dashboard','screen'],'spreadsheet':['spreadsheet','laptop','office'],'professionals':['professionals','business','office'],'declaring':['declaring','manager','factory'],'floor':['floor','factory'],'old':['old','factory','machine'],'expedited':['expedited','shipping','truck'],'highway':['highway','truck','road'],'prioritizing':['prioritizing','meeting','team'],'grinding':['grinding','machinery','industrial'],'capacity':['capacity','factory','machines'],'machines':['machines','machine','factory'],'hiding':['hiding','warehouse','boxes'],'boxes':['boxes','warehouse'],'waste':['waste','trash','factory'],'trash':['trash','waste'],'bin':['bin','trash']}
 kw=[w for w in re.findall(r'[a-z]+',q.lower()) if len(w)>3]
 t=a['title'].lower()
 return any(re.search(r'(^|[-_])'+k+r'($|[-_0-9])',t) or any(re.search(r'(^|[-_])'+s+r'($|[-_0-9])',t) for s in SYN.get(k,[])) for k in kw)
def render_piece(name,vid,cues,audio,ass,fallback):
 segs=[];frames=[];manifest=[]
 motif={}
 for i,c in enumerate(cues):
  dur=round(c['end']-c['start'],2)
  if (name,i+1) in GRAPHICS:
   a={'title':'own-graphic:'+GRAPHICS[(name,i+1)][0],'direct':'own-graphic','source':'own diagram','license':'own'}
   f=f'out/card-{name}-{i+1:03d}.png'; card_png(name,i+1,f)
   seg=f'out/seg-{name}-{i+1:03d}.mp4'
   run(['ffmpeg','-v','error','-y','-loop','1','-i',f,'-t',str(dur),'-vf','scale=2112:1188,crop=1920:1080:x=(iw-ow)*t/'+str(dur)+':y=(ih-oh)/2,fps=30,setsar=1','-an','-c:v','libx264','-preset','veryfast','-crf','20',seg])
   segs.append(seg); fr=f'out/frame-{name}-{i+1:03d}.jpg'
   run(['ffmpeg','-v','error','-y','-i',f,'-frames:v','1','-vf','scale=480:270',fr])
   frames.append((fr,f"{i+1} {c['start']:.0f}-{c['end']:.0f}s {c['narration'][:44]}"))
   manifest.append({**c,'query':'own-graphic','asset':a,'offset_s':0,'fit':'named/concept graphic, frame-fit sign-off'})
   print(name,i+1,'/',len(cues),a['title'],flush=True); continue
  q=QUERIES.get((name,i+1),c['query']); motif[q]=motif.get(q,0)+1; assert motif[q]<=2,(name,q)
  a=None
  for _try in range(14):
   cand=pick(q,fallback); assert cand,f'{name} cue {i+1} unsourced'
   if not fit_ok(cand,q): print('fit retry',name,i+1,q,cand['title'],flush=True); continue
   f_try=f'footage3/{name}-{i+1:03d}.mp4'
   if os.path.exists(f_try): os.remove(f_try)
   r=subprocess.run(['curl','-fsSL','--max-time','300','-A',UA,'-o',f_try,cand['direct']],capture_output=True,text=True)
   if r.returncode==0 and os.path.exists(f_try) and os.path.getsize(f_try)>10000: a=cand; break
   print('download retry',name,i+1,cand['title'],r.returncode,flush=True)
  assert a,f'{name} cue {i+1} fit/download failed 14/14'
  kw=[w for w in re.findall(r'[a-z]+',q.lower()) if len(w)>3]
  assert fit_ok(a,q),(name,i+1,q,a['title'])
