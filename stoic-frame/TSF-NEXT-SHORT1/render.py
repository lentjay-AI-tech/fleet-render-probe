#!/usr/bin/env python3
import subprocess, json, os, re, hashlib, sys
D=os.path.dirname(os.path.abspath(__file__)); os.chdir(D)
plan=json.load(open('visual-plan.json'))
def run(cmd):
    print('+',' '.join(cmd),flush=True); return subprocess.run(cmd,check=True,capture_output=True,text=True)
# pass1 loudnorm measure
p=subprocess.run(['ffmpeg','-i','narration.mp3','-af','loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True)
m=re.search(r'\{\s*"input_i".*?\}',p.stderr,re.S); meas=json.loads(m.group(0)); print('MEASURED',meas)
ln=(f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
    f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true,aresample=48000")
cmd=['ffmpeg','-y','-v','error','-stats']
for s in plan: cmd+=['-loop','1','-t',str(s['dur']),'-i',s['file']]
cmd+=['-i','narration.mp3']
fc=[]
for i,s in enumerate(plan):
    fr=int(round(s['dur']*30)); z='min(zoom+0.0006,1.10)' if i%2==0 else 'max(1.10-0.0006*on,1.0)'
    fc.append(f"[{i}:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
              f"zoompan=z='{z}':d={fr}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=2160x3840:fps=30,setsar=1[v{i}]")
fc.append(''.join(f'[v{i}]' for i in range(len(plan)))+f"concat=n={len(plan)}:v=1:a=0,ass=captions_2160.ass[vout]")
fc.append(f"[{len(plan)}:a]{ln}[aout]")
cmd+=['-filter_complex',';'.join(fc),'-map','[vout]','-map','[aout]','-t','46.17',
 '-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-r','30',
 '-c:a','aac','-b:a','192k','-movflags','+faststart','TSF-NEXT-SHORT1-master-2160x3840.mp4']
run(cmd)
probe=json.loads(run(['ffprobe','-v','error','-show_streams','-show_format','-of','json','TSF-NEXT-SHORT1-master-2160x3840.mp4']).stdout)
v=[s for s in probe['streams'] if s['codec_type']=='video'][0]
assert (v['width'],v['height'])==(2160,3840), v
loud=subprocess.run(['ffmpeg','-i','TSF-NEXT-SHORT1-master-2160x3840.mp4','-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr
tail=loud[loud.rfind('Summary:'):]
sha=hashlib.sha256(open('TSF-NEXT-SHORT1-master-2160x3840.mp4','rb').read()).hexdigest()
qc={'file':'TSF-NEXT-SHORT1-master-2160x3840.mp4','sha256':sha,'bytes':os.path.getsize('TSF-NEXT-SHORT1-master-2160x3840.mp4'),
 'width':v['width'],'height':v['height'],'duration':float(probe['format']['duration']),'measured_pass1':meas,'ebur128_summary':tail,
 'sfx':'none - narration only, no SFX track, gaps as recorded','captions':'burned captions_2160.ass 122 cues FS160@2160 top word-for-word'}
json.dump(qc,open('render-qc.json','w'),indent=1); print(json.dumps(qc,indent=1))
# contact frames 1 per segment mid
for i,s in enumerate(plan):
    run(['ffmpeg','-y','-v','error','-ss',str((s['start']+s['end'])/2),'-i','TSF-NEXT-SHORT1-master-2160x3840.mp4','-frames:v','1',f'frame{i+1:02d}.jpg'])
run(['ffmpeg','-y','-v','error','-i','frame%02d.jpg','-filter_complex','tile=3x3','-frames:v','1','master-contact.jpg'])
print('RENDER_PASS')
