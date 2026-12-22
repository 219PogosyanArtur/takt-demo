"""Public Audius metadata only. Never persist signed playback URLs."""
import concurrent.futures as cf
import json
import pathlib
import subprocess
import datetime
import re
from urllib.parse import quote

base = 'https://api.audius.co/v1/'
artists = 'E2O1R 2oNg1 nkwv1 2ooEp LKdlD nkpjL eJ5Qz KKy32 LWVvn eGolm ZOpkv5E'.split()
path = pathlib.Path('catalog.json')

def request(route):
    url = base + route + '&app_name=TaktMusic'
    try:
        raw = subprocess.check_output(['curl','-fsSL','--max-time','20',url])
        return json.loads(raw)['data']
    except Exception as error:
        print(route, type(error).__name__)
        return []

def image(obj):
    return (obj or {}).get('480x480','')

def eligible(t):
    return t.get('is_streamable') and not any(t.get(k) for k in ('is_delete','is_unlisted','is_stream_gated','stream_conditions','is_ai_generated','is_ai_music','ai_attribution_user_id')) and t.get('is_available')!=False and (t.get('duration') or 0)>40 and not re.search(r'\b(preview|snippet|teaser|trailer|demo|wip|ai|suno|udio|ai[ -]?(music|generated|cover|song|voice))\b|нейросет|ии[- ]?(кавер|музыка)|демоверсия',' '.join(str(x or '') for x in [t.get('title'),t.get('tags'),t.get('user',{}).get('name')]),re.I)

def compact(t):
    user=t['user']
    return dict(id=t['id'],title=t['title'],duration=t['duration'],genre=t.get('genre'),mood=t.get('mood'),play_count=t.get('play_count'),image=image(t.get('artwork')),avatar=image(user.get('profile_picture')),user=dict(id=user['id'],name=user['name'].strip()),release_date=t.get('release_date'),is_explicit=t.get('is_explicit'))

def probe(t):
    if not re.fullmatch('[a-zA-Z0-9]+',t['id']):return False
    try:
        # Request the final kilobyte to exclude short previews and dead media endpoints.
        info=subprocess.check_output(['curl','-fsSL','--range','-1024','--max-filesize','65536','--max-time','15','-o','/dev/null','-w','%{http_code} %{content_type} %header{content-range}',base+'tracks/'+t['id']+'/stream?app_name=TaktMusic'],stderr=subprocess.DEVNULL).decode()
        match=re.search(r'^206 audio/.*bytes \d+-(\d+)/(\d+)',info)
        return bool(match and int(match[1])+1==int(match[2]) and int(match[2])>t['duration']*4000)
    except Exception:return False

def run():
    routes=['users/'+uid+'/'+kind for uid in artists for kind in ('tracks?limit=100','albums?limit=50')]
    routes+=['tracks/search?query='+quote(word)+'&limit=50' for word in ('любовь','ночь','музыка','душа')]
    with cf.ThreadPoolExecutor(5) as pool:
        results=list(pool.map(request,routes))
    songs={};albums=[];shortlist=[]
    for i,uid in enumerate(artists):
        tracks=sorted([compact(t) for t in results[2*i] if eligible(t)],key=lambda x:-(x['play_count'] or 0))
        songs.update({t['id']:t for t in tracks})
        shortlist.extend([t for t in tracks if 85<=t['duration']<=480][:3])
        for a in results[2*i+1]:
            if a.get('is_private') or a.get('is_delete') or a.get('is_stream_gated'):continue
            ids=[p['track_id'] for p in (a.get('playlist_contents') or []) if p['track_id'] in songs]
            if ids:albums.append(dict(id=a['id'],title=a['playlist_name'],image=image(a.get('artwork')),uid=uid,ids=ids))
    other={t['id']:compact(t) for group in results[2*len(artists):] for t in group if eligible(t) and re.search('[А-Яа-яЁё]',t['title']) and 80<=t['duration']<=400}
    selected=sorted(other.values(),key=lambda x:-(x['play_count'] or 0))[:35]
    songs.update({t['id']:t for t in selected})
    shortlist+=selected[:10]
    with cf.ThreadPoolExecutor(5) as pool:
        validated=[t['id'] for t,ok in zip(shortlist,pool.map(probe,shortlist)) if ok]
    print('Tracks',len(songs),'albums',len(albums),'range OK',len(validated),'Cyrillic',len(selected))
    if len(songs)<60 or len(albums)<3 or len(validated)<3:raise RuntimeError('Keep previous catalog')
    path.write_text(json.dumps(dict(date=str(datetime.date.today()),tracks=list(songs.values()),albums=albums,checked=validated),ensure_ascii=False,separators=(',',':')))
if __name__=='__main__':run()
