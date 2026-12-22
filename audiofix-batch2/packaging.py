#!/usr/bin/env python3
import json,sys,os,re
W=os.environ['WORK']; vid=sys.argv[1]
info=json.load(open(f'{W}/{vid}.info.json')); fix=json.load(open(f'{W}/{vid}.fix.json'))
desc=info.get('description') or ''
links=re.findall(r'https?://\S+',desc)
ch=info.get('chapters') or []
def ts(s): return f"{int(s//60)}:{int(s%60):02d}"
chap='\n'.join(f"{ts(c['start_time'])} {c['title']}" for c in ch) or 'NONE IN SOURCE - judge/team to author own SEO chapters'
first=desc.split('\n')[0] if desc else ''
md=f"""# PACKAGING {vid} — {info.get('title')}
Channel: {info.get('channel')} ({info.get('channel_id')}) Duration: {info.get('duration')}s
Upload spec: PRIVATE first, 12h checker hold, then public. AI disclosure: YES (altered/synthetic). Own chapters only, YouTube automatic chapters OFF.
End screen: subscribe element + best-for-viewer/next episode (apply in Studio; API cannot set end screens).
Thumbnail: {vid}.jpg (source custom thumb staged; lane spec verify by judge - GTA/CFB-MIX/Sadie/Stoic-Woman exceptions per MEMORY; nothing over face/head/body, CFB bottom text LEFT).
Title (keep, no episode-code change): {info.get('title')}
Tags: {', '.join(info.get('tags') or [])}
Category: {(info.get('categories') or [''])[0]}
Description first line: {first}
Links in description ({len(links)}): {links}
Chapters (own, from source):
{chap}
Full description:
{desc}
Audio before: {fix['before']}
Audio after (hash rescan): {fix['after']}
SHA256: {fix['sha256']} SizeMB: {fix['size_mb']}
Captions: {fix['captions']}
"""
open(f'{W}/{vid}.PACKAGING.md','w').write(md)
print(md[:1500])
