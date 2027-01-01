"""Friday Search Console numbers for both sites: pages indexed out of the sitemap and clicks for the last 7 days vs the 7 before.

  python -X utf8 research/gsc_friday.py     (read-only, about 10 min for both sites; run it in the background)

Also refreshes research/gsc-index.json, so skip `gsc.py inspect` and go straight to `gsc.py queue 1000`."""
import sys,json,datetime,collections,concurrent.futures as cf,urllib.parse
sys.path.insert(0,'research')
import gsc,requests
s,_=gsc.session(); H=dict(s.headers)
def sweep(dom):
    prop=f"sc-domain:{dom}"
    x=requests.get(f"https://{dom}/sitemap.xml",timeout=30).text
    urls=[c.split("</loc>")[0] for c in x.split("<loc>")[1:]]
    def one(u):
        for k in range(3):
            try:
                r=requests.post("https://searchconsole.googleapis.com/v1/urlInspection/index:inspect",headers=H,json={"inspectionUrl":u,"siteUrl":prop},timeout=60)
                if r.ok:
                    q=r.json().get("inspectionResult",{}).get("indexStatusResult",{})
                    return u,{"state":q.get("coverageState","unknown"),"verdict":q.get("verdict"),"crawled":q.get("lastCrawlTime"),"checked":datetime.datetime.utcnow().isoformat(timespec="seconds")}
            except Exception: pass
        return u,None
    with cf.ThreadPoolExecutor(6) as ex: res=dict(ex.map(one,urls))
    bad=[u for u,v in res.items() if not v]
    res={u:v for u,v in res.items() if v}
    print(dom,len(urls),'in sitemap; failed reads',len(bad),bad[:5]); print(collections.Counter(v['state'] for v in res.values()))
    for u,v in res.items():
        if 'indexed' not in v['state'] or 'not indexed' in v['state']: 
            if dom.startswith('themis'): print('  ',v['state'],u)
    return res
def clicks(dom):
    end=datetime.date.today()-datetime.timedelta(days=2)
    for lab,e in(('this',end),('prev',end-datetime.timedelta(days=7))):
        r=requests.post(f"https://searchconsole.googleapis.com/webmasters/v3/sites/{urllib.parse.quote('sc-domain:'+dom,safe='')}/searchAnalytics/query",headers=H,json={"startDate":str(e-datetime.timedelta(days=6)),"endDate":str(e),"dimensions":["date"]})
        rows=r.json().get('rows',[]); print(dom,lab,e-datetime.timedelta(days=6),e,'clicks',sum(x['clicks'] for x in rows),'impr',sum(x['impressions'] for x in rows),'days',len(rows))
for d in("themisreviews.com","toolboxtop10.com"): clicks(d)
r=sweep("themisreviews.com")
d=json.loads(gsc.INDEX.read_text(encoding='utf-8')); d.update(r); gsc.INDEX.write_text(json.dumps(d,indent=1)+"\n",encoding='utf-8')
sweep("toolboxtop10.com")
