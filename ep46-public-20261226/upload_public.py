import json,os,sys,urllib.request,urllib.parse,urllib.error
MODE=sys.argv[1]
tok=json.loads(os.environ['YT_TOKEN_JSON'])
data=urllib.parse.urlencode({'client_id':tok['client_id'],'client_secret':tok['client_secret'],'refresh_token':tok['refresh_token'],'grant_type':'refresh_token'}).encode()
try:
    r=json.load(urllib.request.urlopen(urllib.request.Request(tok.get('token_uri','https://oauth2.googleapis.com/token'),data=data)))
except urllib.error.HTTPError as e:
    print('TOKEN_REFRESH_ERROR',e.code,e.read().decode()[:2000]);sys.exit(3)
AT=r['access_token']
def req(method,url,body=None,headers=None,raw=False):
    h={'Authorization':'Bearer '+AT};h.update(headers or {})
    q=urllib.request.Request(url,data=body,headers=h,method=method)
    try:
        with urllib.request.urlopen(q) as resp:
            b=resp.read();return resp.status,resp.headers,(b if raw else json.loads(b or b'{}'))
    except urllib.error.HTTPError as e:
        b=e.read().decode(errors='replace')
        print(f'API_ERROR {method} {url.split("?")[0]} {e.code} {b[:2000]}')
        if e.code==403: print('QUOTA_OR_FORBIDDEN_403 upload_aborted')
        sys.exit(4)
def get(url): return req('GET',url)[2]
pkg=json.load(open('ep46-upload-20261225/package-fixed.json'))
TITLE=pkg['title'];CHAN='UCqcJIG2GMOYmv3eYwItKdqQ';EXEMPT={'DQ1APejXvh8','eIdnT8m-ymQ'}
if MODE=='dedupe':
    ch=get('https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true')
    t=[c for c in ch.get('items',[]) if c['id']==CHAN]
    assert t,'CHANNEL_MISMATCH '+str([c['id'] for c in ch.get('items',[])])
    pl=t[0]['contentDetails']['relatedPlaylists']['uploads'];ids=[];page=''
    while True:
        d=get(f'https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&playlistId={pl}&maxResults=50'+(f'&pageToken={page}' if page else ''))
        ids+=[i['contentDetails']['videoId'] for i in d.get('items',[])];page=d.get('nextPageToken','')
        if not page:break
    print('UPLOADS_TOTAL',len(ids));dup=[]
    for i in range(0,len(ids),50):
        d=get('https://www.googleapis.com/youtube/v3/videos?part=snippet,status,contentDetails&id='+','.join(ids[i:i+50]))
        for v in d.get('items',[]):
            if v['snippet']['title']==TITLE:
                print('EXACT_TITLE',v['id'],v['status']['privacyStatus'],v['contentDetails']['duration'])
                if v['id'] not in EXEMPT and v['contentDetails']['duration']!='P0D':dup.append(v['id'])
    if dup:print('DUPLICATE_CORRECTED_COPY_EXISTS',dup);sys.exit(5)
    print('DEDUPE_OK no corrected copy; originals untouched')
elif MODE=='upload':
    path='work/final-ep46-4k.mp4';size=os.path.getsize(path)
    body=json.dumps({'snippet':{'title':TITLE,'description':pkg['description'],'tags':pkg['tags'],'categoryId':'27'},
      'status':{'privacyStatus':'public','madeForKids':False,'selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}).encode()
    st,hd,_=req('POST','https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',body,
      {'Content-Type':'application/json','X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'video/mp4'},raw=True)
    loc=hd['Location'];print('RESUMABLE_SESSION_OK size',size)
    vid=None;off=0;CH=16*1024*1024
    with open(path,'rb') as f:
        while off<size:
            chunk=f.read(CH);end=off+len(chunk)-1
            q=urllib.request.Request(loc,data=chunk,method='PUT',headers={'Content-Length':str(len(chunk)),'Content-Range':f'bytes {off}-{end}/{size}'})
            try:
                with urllib.request.urlopen(q) as resp:
                    b=resp.read()
                    if resp.status in (200,201):vid=json.loads(b)['id']
            except urllib.error.HTTPError as e:
                if e.code==308:pass
                else:print('UPLOAD_ERROR',e.code,e.read().decode()[:2000]);sys.exit(6)
            off=end+1;print(f'UPLOADED_BYTES {off}/{size}',flush=True)
    assert vid,'NO_VIDEO_ID'
    print('VIDEO_ID',vid);print('VIDEO_LINK https://www.youtube.com/watch?v='+vid)
    # thumbnail
    tb=open('ep46-upload-20261225/thumb.jpg','rb').read()
    st,hd,d=req('POST',f'https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}',tb,{'Content-Type':'image/jpeg'})
    print('THUMBNAIL_SET_OK',st)
    # playlist
    body=json.dumps({'snippet':{'playlistId':pkg['playlist_id'],'resourceId':{'kind':'youtube#video','videoId':vid}}}).encode()
    st,hd,d=req('POST','https://www.googleapis.com/youtube/v3/playlistItems?part=snippet',body,{'Content-Type':'application/json'})
    print('PLAYLIST_ADD_OK',st,pkg['playlist_id'])
    body=json.dumps({'snippet':{'videoId':vid,'topLevelComment':{'snippet':{'textOriginal':pkg['comment_text']}}}}).encode()
    try:
        st,hd,d=req('POST','https://www.googleapis.com/youtube/v3/commentThreads?part=snippet',body,{'Content-Type':'application/json'})
        print('COMMENT_OK',st,d.get('id'))
    except SystemExit:
        print('COMMENT_FAILED nonfatal, pin/comment owed Studio')
    v=get(f'https://www.googleapis.com/youtube/v3/videos?part=snippet,status,contentDetails&id={vid}')['items'][0]
    print('VERIFY id',v['id'],'channel',v['snippet']['channelId'],'privacy',v['status']['privacyStatus'],'duration',v['contentDetails']['duration'],'title',v['snippet']['title'])
    assert v['snippet']['channelId']==CHAN and v['status']['privacyStatus']=='public'
    json.dump({'video_id':vid,'link':'https://www.youtube.com/watch?v='+vid,'privacy':'public','channel':CHAN},open('upload-result.json','w'))
    print('UPLOAD_VERIFY_OK')
