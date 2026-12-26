import subprocess, numpy as np, wave, json, sys
src=sys.argv[1]; env=np.load('env.npy')
raw=subprocess.check_output(['ffmpeg','-v','error','-i',src,'-vn','-ac','1','-ar','48000','-f','s16le','-'])
x=np.frombuffer(raw,dtype=np.int16).astype(np.float64)/32768
# env frames are 5ms at 22050 (110 samples); map to 48k by time
t=np.arange(len(x))/48000; g=np.interp(t,np.arange(len(env))*0.005,env)
y=x*g
w=wave.open('clean48.wav','wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(48000)
w.writeframes((np.clip(y,-.99,.99)*32767).astype(np.int16).tobytes());w.close()
print('clean48 dur',len(y)/48000,'peak',abs(y).max())
