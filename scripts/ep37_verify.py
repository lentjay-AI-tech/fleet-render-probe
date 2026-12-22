#!/usr/bin/env python3
import subprocess, json, re, struct, sys, hashlib, os
F=sys.argv[1]
def run(a): return subprocess.run(a,capture_output=True,text=True)
out={}
out['sha256']=hashlib.sha256(open(F,'rb').read()).hexdigest()
out['size']=os.path.getsize(F)
pr=json.loads(run(['ffprobe','-v','error','-show_entries','stream=codec_type,codec_name,width,height,nb_frames,r_frame_rate,sample_rate,channels','-show_entries','format=duration','-of','json',F]).stdout)
out['probe']=pr
# PTS gaps video+audio
for kind,sel in [('video','v:0'),('audio','a:0')]:
    r=run(['ffprobe','-v','error','-select_streams',sel,'-show_entries','packet=pts_time,duration_time','-of','csv=p=0',F])
    pts=[]
    for line in r.stdout.splitlines():
        p=line.split(',')
        try: pts.append((float(p[0]),float(p[1])))
        except: pass
    pts.sort(); gaps=[(pts[i+1][0]-(pts[i][0]+pts[i][1]),pts[i][0]) for i in range(len(pts)-1)]
    out[f'{kind}_packets']=len(pts)
    out[f'{kind}_max_pts_gap_s']=max(gaps)[0] if gaps else None
    out[f'{kind}_max_pts_gap_at']=max(gaps)[1] if gaps else None
    out[f'{kind}_gaps_over_1frame']=sum(1 for g,_ in gaps if g>1/30+0.001)
# zero-run scan s16le stereo 48k
p=subprocess.Popen(['ffmpeg','-v','error','-i',F,'-map','0:a','-ac','2','-ar','48000','-f','s16le','-'],stdout=subprocess.PIPE)
sr=48000; run_len=0; pos=0; holes=[]; carry=b''
while True:
    chunk=p.stdout.read(1<<20)
    if not chunk: break
    chunk=carry+chunk
    if len(chunk)%4: carry=chunk[-(len(chunk)%4):]; chunk=chunk[:len(chunk)-len(carry)]
    else: carry=b''
    frames=len(chunk)//4
    vals=struct.unpack(f'<{frames*2}h',chunk)
    for i in range(frames):
        if vals[2*i]==0 and vals[2*i+1]==0: run_len+=1
        else:
            if run_len>0.30*sr: holes.append([round((pos-run_len)/sr,3),round(pos/sr,3),round(run_len/sr,3)])
            run_len=0
        pos+=1
if run_len>0.30*sr: holes.append([round((pos-run_len)/sr,3),round(pos/sr,3),round(run_len/sr,3)])
p.wait()
out['zero_runs_over_0.30s']=holes
out['audio_samples_s']=pos/sr
# silencedetect
r=run(['ffmpeg','-i',F,'-map','0:a','-af','silencedetect=noise=-45dB:d=0.8','-f','null','-'])
sils=[]
for m in re.finditer(r'silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)',r.stderr,re.S):
    sils.append([float(m[1]),float(m[2]),float(m[3])])
out['silencedetect_-45dB_d0.8']=sils
# loudnorm measure
r=run(['ffmpeg','-i',F,'-map','0:a','-af','loudnorm=I=-14:TP=-1:LRA=11:print_format=json','-f','null','-'])
out['loudnorm']=json.loads(re.search(r'\{\s*"input_i".*?\}',r.stderr,re.S).group(0))
# RMS spot checks at former hole midpoints
holes_t=[5.7,105.8,134.9,140.6,150.7,156.3,161.7,434.5,446.2,508.2,513.9,529.4,540.9,719.5,724.7,794.2,809.9,815.6,832.4,1432.5,1452.5,1579.2,1584.3,1638.9,1644.0,2037.8,2042.8,2147.5,2158.5,2198.0,2203.1,2208.4,2218.8]
rms=[]
for t in holes_t:
    r=run(['ffmpeg','-v','info','-ss',str(t-1),'-t','2','-i',F,'-map','0:a','-ac','1','-ar','16000','-af','astats=metadata=1:reset=0','-f','null','-'])
    m=re.findall(r'RMS level dB:\s*(-?[\d.]+|-inf)',r.stderr)
    rms.append([t,float(m[-1]) if m and m[-1]!='-inf' else None])
out['former_hole_rms_dbfs_2s']=rms
# frames at former holes + caption spots
os.makedirs('frames',exist_ok=True)
for t in [5.7,150.7,529.4,832.4,1452.5,2158.5,2218.8,1200,2367]:
    run(['ffmpeg','-y','-loglevel','error','-ss',str(t),'-i',F,'-frames:v','1','-update','1','-q:v','4',f'frames/f-{int(t)}.jpg'])
json.dump(out,open('verify.json','w'),indent=1)
print(json.dumps(out,indent=1))
