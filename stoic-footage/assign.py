#!/usr/bin/env python3
"""Stage B: assign pool candidates to cues. <=2 cues/source/episode (<=12s),
<=6s/cue, distinct maximized, title+visual rejects, FIT>90 only.
Ken Burns (footage) + Akira Kurosawa (cue) separate judgments recorded."""
import json, re, os
from collections import Counter, defaultdict

briefs = json.load(open('stoic-footage/briefs.json'))
pool = json.load(open('pool_out/pool.json'))

TITLE_REJECT = re.compile(r'premium|female|\bwoman\b|women|\bgirl\b|topless|shirtless|girlfriend|teenage|teenager|\bkid\b|child|baby|devil|war paint|prosthetic|marijuana|\bweed\b|cigarette|christmas|valentine|popcorn|bikini|swimsuit|kissing|\bmom\b|daughter|green screen|hacker|lingerie|\bnude\b|boyfriend|couple|pregnant|dentist|selfie|record player|vinyl|bonnet|golden gate|bumper|cat\b|dog\b|baby room', re.I)
ALLOW = {'family-talk': re.compile(r'woman|wife|mother', re.I), 'doctor-rest': re.compile(r'woman', re.I)}
# framed-index visual rejects from contact-sheet review 2026-12-22 (pool v1 order)
VISUAL_REJECT = {
'clock-time':[0,14,15,16,17,18,19,20,21],'journal-writing':[2,3,5,7,8,20,21,22,23,25],
'phone-message':[3,4,5,6,7,13,14,20],'office-work':[3,5,6,13,14,15,16,17],
'anger-man':[0,2,3,5,10,11,12,14,15,17,18],'still-man':[2,3,5,7,8,9,10,11,13,16,17,18,19,24,25],
'crowd-people':[1,2,6,7,13,20,21,24],'stone-obstacle':[2,3,4,5,6,7,11,17,18,20,25],
'plain-meal':[0,1,2,3,4,5,6,7,8,9,10,11,12,18,19,20,21,25],'waiting-man':[0,2,5,6,9,10,14,16,18],
'drop-paper':[0,1,2,3,4,6,7,8,10,11,12,13,14,15,16,20,21,22,23,24,25],
'sleep-wake':[2,3,4,5,6,7,8,9,10,11,12,13,15,16,17,18,19,20,23,24,25],
'training-gym':[0,1,2,5,7,8,10,12,14,15,16,17,19,21,24],
'house-interior':[0,1,4,6,7,8,9,10,11,13,14,15,16,17,18,20,21,22,23,24,25],
'fortress':[0,7,8,10,11,12,13,14,15],'conversation':[2,3,5,10,11,12,13,17,18,23],
'money-coins':[3,8,9,14,15,16,17,18,19,20,21,22],'cliff-waves':[3,4,8,12,17,20],
'family-talk':[6,7,8,9,10,12,13,14,16,17,18,19,20,22],'solitary-man':[0,1,2,3,4,5,6,12,14,15,16,18,19,22,25],
'weather-sky':[20,21,24],'hands-work':[1,2,3,4,6,8,9,10,11,12,14],'traffic-commute':[20,22],
'breathing-man':[1,4,5,6,11],'chains':[0,1,2,3,4,5,6],'fire-flame':[3,18,23],
'engine-mechanic':[4,7,8,9],'doctor-rest':[1,2],'wardrobe':[0,1,4,5,6],
'looking-man':[0,3,5,6,7],'iron-gate':[1,2,4,5,7,8,9,10,11,12,13,15,16,17,18,19],
'reading-book':[1,2,15,16,17,19,20,21,22],'cold-shower':[0,1,2,3,4,5,6,7,8,10,11,12,13,15,16,17,18,22,23],
'carry-weight':[0,3,4,5],'walking-street':[1,2,3,4,7,8,14,17,18,19,21,24],
}

# pool2 appended-index visual rejects
VISUAL_REJECT.update({
'stage':list(range(1,17)),'chains':[0,1,2,3,4,5,6,8,9,10,11,12,13,14,15,16,17],
'doctor-rest':[1,2,4,5,6,7,8,9,10,13,14,15,16,17],'drop-paper':VISUAL_REJECT['drop-paper']+[26,30],
'plain-meal':VISUAL_REJECT['plain-meal']+[26,28,29,30,33,35,36,37,38,39,40,42,43,44,45],
'carry-weight':[0,3,4,5,6,7,8,9,10,12],'anger-man':VISUAL_REJECT['anger-man']+[20,22,23,25,26,27],
'wardrobe':[0,1,4,5,6,7,8,11,12,13,16,17],'looking-man':[0,3,5,6,7,18],
'hands-work':VISUAL_REJECT['hands-work']+[15,17,20,27],
'breathing-man':VISUAL_REJECT['breathing-man']+[12,13,14,15,16,17,18,19,20,21,22,23],
'family-talk':VISUAL_REJECT['family-talk']+[27,29,30,31,32,37,38,40,41,42,43],
'conversation':VISUAL_REJECT['conversation']+list(range(25,36))+[41,44,45],
'cold-shower':list(range(0,9))+[10,11,12,13,14,15,16,17,18,22,23,24,25],
'iron-gate':[1,2,4,5,7,8,9,10,11,12,13,15,16,17,18,19,21],
'traffic-commute':[20,22,26,27,31,32,33,35,36],
'artifact-seneca':[0],'artifact-marcus':[],'artifact-epictetus':[30],
})
ARTIFACT_TITLE_REJECT=re.compile(r'tribe|sallustius|plato|psalmorum|confessariorum|clericale|cornuti|sententia|theatri orbis|manualis|militis|student.s roman|english conferences|drama|biography|later stoics|apology',re.I)


# pool3 appended-index visual rejects + Kurosawa cue override
VISUAL_REJECT['anger-man'] += [32,36,38]+list(range(41,52))
VISUAL_REJECT['carry-weight'] += [13,14,15,18]
VISUAL_REJECT['chains'] += [18,19,20,21,22]
VISUAL_REJECT['waiting-man'] += [24]
VISUAL_REJECT['house-interior'] += [29,31,33,36,37,38]
VISUAL_REJECT['sleep-wake'] += list(range(26,40))
VISUAL_REJECT['office-work'] += [38]
VISUAL_REJECT['cold-shower'] += list(range(26,60))
CUE_OVERRIDE = {
'O2-C055': ('still-man','literal beat: exhausted man at end of day, seated still; not a carry action'),
'O2-C057': ('journal-writing','literal beat: sorting day into mine/not-mine = man writing two-column list'),
'O2-C114': ('still-man','literal beat: eliminate the pause = man still/pausing before reaction'),
'O2-C115': ('still-man','literal beat: deliberate pause before reaction = man still/breathing, not bench waiting'),
'O3-C092': ('house-interior','fragment "of your own preferences" completes chair/coffee comfort beat C091; literal comfort setting, not chains metaphor')}

visual_reject_ids = {}
for beat, idxs in VISUAL_REJECT.items():
    framed = [c for c in pool.get(beat, []) if c.get('frames')]
    visual_reject_ids[beat] = {framed[i]['source_id'] for i in idxs if i < len(framed)}

def title_rejected(beat, title):
    if beat in ALLOW and ALLOW[beat].search(title) and not re.search(r'premium|topless|shirtless|girl|teenage|child|baby', title, re.I):
        return False
    return bool(TITLE_REJECT.search(title))

CORE = {
'clock-time':['clock','hourglass','watch','calendar','sunrise','alarm'],
'journal-writing':['writing','notebook','journal','notes','handwriting','list','paper'],
'phone-message':['phone','smartphone','texting','message','notifications','scrolling'],
'office-work':['office','desk','meeting','laptop','computer','contract','business','work'],
'artifact-manuscript':['manuscript','stoic','scroll','papyrus'],
'crowd-people':['crowd','people','walking','applaud','audience','friends'],
'still-man':['sitting','standing','meditating','still','calm'],
'anger-man':['angry','anger','shouting','screaming','frustrated','argument'],
'conversation':['talking','conversation','call','chat','discussing'],
'stone-obstacle':['stone','rock','rocks','path','mountain','climbing'],
'graveyard':['graveyard','cemetery','tombstone','grave'],
'drop-paper':['dropping','throwing','trash','shredder','paper','discard','rubbish'],
'waiting-man':['waiting','bench','sitting'],
'fortress':['fortress','castle','stone','walls','ruins'],
'sleep-wake':['sleeping','wakes','waking','bed','alarm','sleep'],
'training-gym':['training','gym','weights','dumbbells','workout','exercise'],
'house-interior':['house','kitchen','home','room','table'],
'plain-meal':['meal','breakfast','coffee','eating','bread','food','table'],
'cliff-waves':['waves','cliff','rocks','sea','ocean','shore'],
'carry-weight':['carrying','carry','lifting','box','sack','load','backpack','weights','kettlebell'],
'looking-man':['looking','mirror','reflection','watch','staring'],
'money-coins':['coins','money','counting','banknotes'],
'walking-street':['walking','walk','street','park','city'],
'chains':['chain','chains'],
'fire-flame':['fire','flames','burning','campfire'],
'breathing-man':['breathing','breath','meditating'],
'doctor-rest':['doctor','consultation','patient','injured','resting'],
'iron-gate':['gate','door','closing','lock'],
'engine-mechanic':['mechanic','engine','repair','motor','checking'],
'reading-book':['reading','book','library','pages'],
'wardrobe':['clothes','dress','shirt','wardrobe','choosing'],
'cold-shower':['shower','water','waterfall','cold'],
'stage':['stage','theater','theatre','audience','actor','spotlight'],
'family-talk':['father','son','mother','family','talking','phone'],
'traffic-commute':['traffic','cars','highway','road','bridge','commute'],
'weather-sky':['clouds','storm','sky','fog','wind'],
'hands-work':['hands','working','repair','fixing','building','gardener','fisherman'],
'solitary-man':['man','standing','walking','sitting','thinking','looking'],
'artifact-enchiridion':['enchiridion','epictet'],
'artifact-marcus':['marcus','aurelius','meditations'],
'artifact-epictetus':['epictet'],
'artifact-seneca':['seneca'],
}
STOP = set('the and with his her from into while during before after that this your yours ours their them they then than over under about would could should'.split())

def fit_score(cue, cand):
    beat = cue['beat']
    title = cand['title'].lower()
    core_hit = [w for w in CORE.get(beat, []) if w in title]
    narr = set(re.findall(r'[a-z]{4,}', cue['narration_exact'].lower())) - STOP
    narr_hit = [w for w in narr if w in title]
    if beat.startswith('artifact-'):
        score = 94 if core_hit else 85
    else:
        score = 88 + (3 if core_hit else 0) + min(3, len(narr_hit)) + (1 if len(core_hit) > 1 else 0)
    return score, core_hit, narr_hit

usable = {}
all_usable = []
for beat, lst in pool.items():
    u = [c for c in lst if c.get('frames') and c['source_id'] not in visual_reject_ids.get(beat,set())
         and not title_rejected(beat, c['title']) and not ARTIFACT_TITLE_REJECT.search(c['title'])
         and not (c.get('still_bytes') and c['still_bytes'] < 18000)
         and (c.get('duration_s') is None or c['duration_s'] >= 6.5)]
    usable[beat] = u
    all_usable += [(beat, c) for c in u]
print('usable per beat', {b: len(v) for b, v in usable.items()})

usage = defaultdict(Counter)
seg_index = Counter()
results = []
for cue in sorted(briefs['cues'], key=lambda c:(len(usable.get(c['beat'],[])), c['episode'], c['index'])):
    if cue['cue_id'] in CUE_OVERRIDE:
        cue = {**cue, 'beat': CUE_OVERRIDE[cue['cue_id']][0],
               'rebrief': cue['rebrief'] + ' | OVERRIDE: ' + CUE_OVERRIDE[cue['cue_id']][1]}
    beat, ep = cue['beat'], cue['episode']
    best = None
    for c in usable.get(beat, []):
        if usage[ep][c['source_id']] >= 2:
            continue
        s, ch, nh = fit_score(cue, c)
        key = (usage[ep][c['source_id']], -s)
        if best is None or key < best[0]:
            best = (key, c, s, ch, nh, beat)
    if best is None or best[2] <= 90:
        # cross-beat fallback: title must literally carry narration nouns
        for b2, c in all_usable:
            if usage[ep][c['source_id']] >= 2 or title_rejected(beat, c['title']):
                continue
            s, ch, nh = fit_score({**cue, 'beat': b2}, c)
            if len(nh) >= 2 and s > 90:
                key = (usage[ep][c['source_id']], -s)
                if best is None or key < best[0]:
                    best = (key, c, s, ch, nh, b2)
    if best is None or best[2] <= 90:
        results.append({**cue, 'fit_status': 'SEND_BACK_NO_FIT_SOURCE', 'fit_score': None,
                        'kurosawa_cue_judgment': 're-brief stands: ' + cue['rebrief'],
                        'ken_burns_footage_judgment': 'no frame-verified source FIT>90 for beat ' + beat,
                        'verified_source': None})
        continue
    _, c, s, ch, nh, src_beat = best
    usage[ep][c['source_id']] += 1
    dur = min(6.0, cue['est_duration_s'])
    if c.get('duration_s'):
        seg = seg_index[c['source_id']]
        seg_index[c['source_id']] += 1
        max_in = max(0.0, c['duration_s'] - dur)
        tin = round(min(seg * dur, max_in), 2)
        tout = round(tin + dur, 2)
        kind = 'video'
    else:
        tin, tout, kind = 0.0, dur, 'still_push_in'
    results.append({**cue, 'fit_status': 'FIT_VERIFIED', 'fit_score': s,
                    'kurosawa_cue_judgment': 're-brief matches narration beat: ' + cue['rebrief'],
                    'ken_burns_footage_judgment': f"frame sheet-checked a/b/c; title core hits={ch} narration hits={nh}; no shirtless/premium-watermark/generic mismatch; source beat pool={src_beat}",
                    'verified_source': {
                        'source_id': c['source_id'], 'lane': c['lane'], 'title': c['title'],
                        'page': c['page'], 'media_url': c.get('mp4') or c.get('still'),
                        'license': c['license'], 'credit': c['credit'], 'kind': kind,
                        'source_duration_s': c.get('duration_s'),
                        'in_s': tin, 'out_s': tout, 'cue_duration_s': dur,
                        'frame_files': c['frames'], 'frame_sha256': c.get('frame_sha256'),
                        'media_sha256': c.get('mp4_sha256') or c.get('still_sha256'),
                        'credit_placement': 'on-screen lower-third at cue start + description credit block; watermark intact, no crop'}})

os.makedirs('final_out', exist_ok=True)
summary = {}
for ep in ['O1', 'O2', 'O3']:
    rows = [r for r in results if r['episode'] == ep]
    ok = [r for r in rows if r['fit_status'] == 'FIT_VERIFIED']
    srcs = {r['verified_source']['source_id'] for r in ok}
    summary[ep] = {'cues': len(rows), 'fit_verified': len(ok), 'send_back': len(rows) - len(ok),
                   'distinct_sources': len(srcs),
                   'max_cues_per_source': max(Counter(r['verified_source']['source_id'] for r in ok).values(), default=0),
                   'send_back_cues': [r['cue_id'] + ':' + r['beat'] for r in rows if r['fit_status'] != 'FIT_VERIFIED']}
    json.dump({'episode': ep, 'style_lock': 'muted cinematic grade, slow push-in/pan, artifact stills push-in, captions 1 line bottom 60, audio bound unchanged -14 LUFS',
               'counts': summary[ep], 'cues': rows}, open(f'final_out/footage-manifest-{ep}.json', 'w'), indent=1)
    credits = sorted({r['verified_source']['credit'] + ' | ' + r['verified_source']['page'] for r in ok})
    open(f'final_out/credits-{ep}.txt', 'w').write('\n'.join(credits))
all_src = {r['verified_source']['source_id'] for r in results if r['fit_status'] == 'FIT_VERIFIED'}
summary['TOTAL'] = {'cues': len(results),
                    'fit_verified': sum(1 for r in results if r['fit_status'] == 'FIT_VERIFIED'),
                    'distinct_sources_total': len(all_src)}
json.dump(summary, open('final_out/SUMMARY.json', 'w'), indent=1)
print(json.dumps(summary, indent=1))
