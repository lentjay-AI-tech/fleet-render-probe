#!/usr/bin/env python3
import json,os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import AuthorizedSession
MAINS=['6UOtLWJ-WJU','zZPc0DMIzpE']
SHORTS={'ep48-S2':'JrXAfcX9QUo','ep48-S3':'gjOL726Gwqg','ep49-S2':'P5HxpVFhabg','ep49-S3':'m79qAeuZ2KI'}
PL='PLT41D7aO35xQ'
SCORECARD='FREE Collapse Scorecard: https://drive.google.com/file/d/1dy7RCbQTxd9Vw2IksLhmqvXy41DIRt1Z/view?usp=drivesdk'
s=None
for name in ['TOK1','TOK2']:
 raw=os.environ.get(name,'')
 if not raw: continue
 try:
  cand=AuthorizedSession(Credentials.from_authorized_user_info(json.loads(raw)))
  r=cand.get('https://www.googleapis.com/youtube/v3/channels',params={'part':'id,contentDetails','mine':'true'})
  print(name,'channels',r.status_code,flush=True)
  if r.status_code==200: s=cand;ch=r.json()['items'][0];break
 except Exception as e: print(name,type(e).__name__,flush=True)
assert s and ch['id']=='UCqcJIG2GMOYmv3eYwItKdqQ'
def plist(pid):
 out=[];page=None
 while True:
  kw={'part':'snippet','playlistId':pid,'maxResults':50}
  if page:kw['pageToken']=page
  d=s.get('https://www.googleapis.com/youtube/v3/playlistItems',params=kw).json()
  out+=d.get('items',[]);page=d.get('nextPageToken')
  if not page:break
 return out
pl_items=plist(PL); pl_ids=[i['snippet']['resourceId']['videoId'] for i in pl_items]
print('playlist items',len(pl_items),flush=True)
for vid in MAINS:
 r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'snippet,status','id':vid}); it=r.json()['items'][0]; st=it['status']
 print('MAIN',vid,it['snippet']['title'][:60],'privacy',st.get('privacyStatus'),'publishAt',st.get('publishAt'),'synthetic',st.get('containsSyntheticMedia'),'paid',st.get('paidProductPlacementDetails'),flush=True)
 assert st.get('privacyStatus')=='private' and st.get('publishAt'), 'SCHEDULE GUARD HOLD '+vid
 if vid in pl_ids: print('playlist already',vid,flush=True)
 else:
  r=s.post('https://www.googleapis.com/youtube/v3/playlistItems',params={'part':'snippet'},json={'snippet':{'playlistId':PL,'resourceId':{'kind':'youtube#video','videoId':vid}}})
  print('playlist insert',vid,r.status_code,r.text[:200],flush=True)
 paid=(st.get('paidProductPlacementDetails') or {}).get('hasPaidProductPlacement',False)
 if st.get('containsSyntheticMedia') is not True or paid is not False:
  body={'id':vid,'status':{'privacyStatus':st['privacyStatus'],'publishAt':st['publishAt'],'selfDeclaredMadeForKids':st.get('selfDeclaredMadeForKids',False),'containsSyntheticMedia':True,'paidProductPlacementDetails':{'hasPaidProductPlacement':False}}}
  r=s.put('https://www.googleapis.com/youtube/v3/videos',params={'part':'status'},json=body)
  print('status update',vid,r.status_code,r.text[:300],flush=True)
 else: print('status already AI=true paid=false',vid,flush=True)
 # comment dedupe + post
 r=s.get('https://www.googleapis.com/youtube/v3/commentThreads',params={'part':'snippet','videoId':vid,'maxResults':50})
 texts=[]
 if r.status_code==200:
  texts=[i['snippet']['topLevelComment']['snippet'].get('textOriginal','') for i in r.json().get('items',[])]
 if any('Collapse Scorecard' in t for t in texts): print('comment already',vid,flush=True)
 else:
  r=s.post('https://www.googleapis.com/youtube/v3/commentThreads',params={'part':'snippet'},json={'snippet':{'videoId':vid,'topLevelComment':{'snippet':{'textOriginal':SCORECARD+'\nFive warning signs, 10 minutes, score any company yourself.'}}}})
  print('comment insert',vid,r.status_code,r.text[:200],flush=True)
 # readback
 r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'status','id':vid}); st=r.json()['items'][0]['status']
 print('MAIN READBACK',vid,st.get('privacyStatus'),st.get('publishAt'),'synthetic',st.get('containsSyntheticMedia'),'paid',st.get('paidProductPlacementDetails'),flush=True)
# shorts verify public + episode link
for k,vid in SHORTS.items():
 r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'snippet,status,contentDetails','id':vid}); it=r.json()['items'][0]
 print('SHORT',k,vid,it['status'].get('privacyStatus'),it['contentDetails'].get('duration'),'eplink',('youtu.be/6UOtLWJ-WJU' in it['snippet']['description'] or 'youtu.be/zZPc0DMIzpE' in it['snippet']['description']),'inplaylist',vid in pl_ids,flush=True)
# exactly-3/ep scan: uploads titles matching Kaufmann/Horne
up=ch['contentDetails']['relatedPlaylists']['uploads']; items=plist(up)
match=[(i['snippet']['resourceId']['videoId'],i['snippet']['title']) for i in items if ("Kaufmann" in i['snippet']['title'] or "Horne" in i['snippet']['title'])]
print('uploads scanned',len(items),'kaufmann/horne matches',len(match),flush=True)
for vid,t in match:
 r=s.get('https://www.googleapis.com/youtube/v3/videos',params={'part':'status,contentDetails','id':vid}); it=r.json()['items'][0]
 print('MATCH',vid,it['status'].get('privacyStatus'),it['contentDetails'].get('duration'),t,flush=True)
