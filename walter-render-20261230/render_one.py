import subprocess,sys,os,json
slug=sys.argv[1]; stem=sys.argv[2]; ass=sys.argv[3]; dur=float(sys.argv[4]); out=sys.argv[5]
folder=os.environ.get('STILLS_DIR',f'/home/hatch/workspace/affiliate-shorts/{slug}')
stills=[os.path.join(folder,f'still-{i:02d}.png') for i in range(7)]
per=dur/len(stills)
if per>2.6:
    n=int(dur/2.6)+1
    stills=[stills[i%len(stills)] for i in range(n)]; per=dur/len(stills)
inputs,fc=[],[]; n=len(stills); frames=max(int(per*30),1)
for idx,st in enumerate(stills):
    inputs+=['-loop','1','-t',f'{per+0.3:.3f}','-i',st]
    zoom="min(1+0.12*on/%d,1.12)"%frames if idx%2==0 else "if(eq(on,1),1.12,max(1.12-0.12*on/%d,1.0))"%frames
    cx=['0','iw-ow','(iw-ow)/2'][idx%3]
    eq=('hflip,' if idx%2 else '')+f'eq=saturation={1.0+0.35*(idx%3)}:contrast={1.0+0.12*(idx%2)}:brightness={0.06*((idx%3)-1)},hue=h={12*((idx%3)-1)},'
    fc.append(f'[{idx}:v]scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880:x={cx}:y=(ih-oh)/2,{eq}zoompan=z=\'{zoom}\':x=\'iw/2-(iw/zoom/2)\':y=\'ih/2-(ih/zoom/2)\':d={frames}:s=1080x1920:fps=30,trim=0:{per:.3f},setpts=PTS-STARTPTS[v{idx}]')
fc.append(''.join(f'[v{i}]' for i in range(n))+f'concat=n={n}:v=1:a=0,subtitles={ass}:fontsdir=/usr/share/fonts/truetype/dejavu,format=yuv420p[vout]')
cmd=['ffmpeg','-y','-v','error',*inputs,'-i',stem,'-filter_complex',';'.join(fc),'-map','[vout]','-map',f'{n}:a','-t',f'{dur:.3f}','-c:v','libx264','-preset','superfast','-threads','2','-crf','18','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',out]
print(json.dumps({'n_stills_expanded':n,'per':per,'cmd':' '.join(cmd)}))
subprocess.run(cmd,check=True)
print('DONE',out,os.path.getsize(out))
