import subprocess, numpy as np, json, sys
src=sys.argv[1]
raw=subprocess.check_output(['ffmpeg','-v','error','-i',src,'-vn','-ac','1','-ar','22050','-f','s16le','-'])
x=np.frombuffer(raw,dtype=np.int16).astype(np.float64)/32768; sr=22050
hop=110; m=len(x)//hop
r=np.sqrt((x[:m*hop].reshape(m,hop)**2).mean(1)); db=20*np.log10(r+1e-9)
speech=db>-33
c=np.concatenate([[0],np.cumsum(speech.astype(int))]); k=16
lo=np.maximum(0,np.arange(m)-k); hi=np.minimum(m,np.arange(m)+k+1)
dil=(c[hi]-c[lo])>0
segs=[];i=0
while i<m:
 if not speech[i]:
  j=i
  while j<m and not speech[j]: j+=1
  if j-i>=24: segs.append((i,j))
  i=j
 else:i+=1
trans=[s for s in segs if db[s[0]:s[1]].max()>-45]
env=dil.astype(float); ker=np.hanning(13); ker/=ker.sum()
env=np.convolve(np.pad(env,6,mode='edge'),ker,mode='valid')
np.save('env.npy',env)
json.dump({'dur':len(x)/sr,'nonspeech_segs':len(segs),'sfx_bearing_before':len(trans),
 'gap_ms_median':float(np.median([(b-a)*5 for a,b in segs])) if segs else 0,
 'gap_ms_p90':float(np.percentile([(b-a)*5 for a,b in segs],90)) if segs else 0,
 'env_zero_frac':float((env<0.01).mean())},open('gate-report.json','w'))
print(open('gate-report.json').read())
