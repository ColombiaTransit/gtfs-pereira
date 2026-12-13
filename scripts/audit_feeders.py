"""Audit all 39 feeder routes using pinned sources; never generate unverified GTFS."""
import argparse,csv,hashlib,json,math,re,unicodedata
from collections import Counter
from pathlib import Path

UPIT={"C4":39,"C5":37,"C6":34,"C7":32,"C8":30,"C9":28,"C10":27,"C11":24,"C12":22,"C13":21,"C14":20,"C15":18,"C16":16,"C17":14,"C18":13,"C19":12,"C20":11,"C21":10,"C22":9,"C23":8,"C24":7,"C25":6,"C26":5,"C27":4,"D4":38,"D5":36,"D6":35,"D7":33,"D8":31,"D9":29,"D10":26,"D11":25,"D12":23,"D14":19,"D15":17,"D16":15}
MISSING={"C28":9701232,"D13":9768298,"D17":9833169}
EXPECTED={f"C{i}" for i in range(4,29)}|{f"D{i}" for i in range(4,18)}
assert set(UPIT)|set(MISSING)==EXPECTED
SCALE=(111195*math.cos(math.radians(4.8)),111195)
PIN={"detail":"d3042267d5eeca07a9a63898b9295702dce94fec5d4ef92aff32c7bda035732d","upit":"7f70bbc3b25a29b64afc3d416f1d6b0fad873cab8ca370f17e5e66ec7a8ca7fa","relations":"342b5b7b78d602e441df385e10a069f287faae9a97ea2d3096eabe9434e56d64","points":"5853fa4ab228df26343048b40f76b2e19b27f37fb5f1b1fde04248df7c276d1e","missing":"e4e0c541ffd0d7d6f8ea86e7461176d513082a38a1e822605402fc714a60580a"}

def norm(s):return ' '.join(re.findall(r'[A-Z0-9]+',unicodedata.normalize('NFKD',s or '').encode('ascii','ignore').decode().upper()))
def name(s):return re.sub(r'^RUTA\s+','',norm(s))
def xy(p):return (p[0]*SCALE[0],p[1]*SCALE[1])
def dist(a,b):return math.hypot(a[0]-b[0],a[1]-b[1])
def role(m):return m.get('role','') in {'stop','stop_entry_only','stop_exit_only','platform','platform_entry_only','platform_exit_only'}
def waypaths(r):
    ways=[[xy((v['lon'],v['lat'])) for v in m['geometry']] for m in r['members'] if m['type']=='way' and not role(m)]
    states=[(0,[ways[0]]),(0,[ways[0][::-1]])]
    for w in ways[1:]:states=[min(((cost+dist(path[-1][-1],v[0]),path+[v]) for cost,path in states),key=lambda t:t[0]) for v in (w,w[::-1])]
    gaps,paths=min(states,key=lambda t:t[0]);return paths,gaps
def segments(paths):
    result=[];chain=0
    for p in paths:
        for a,b in zip(p,p[1:]):
            d=dist(a,b)
            if d:result.append((a,b,d,chain));chain+=d
    return result,chain
def projections(p,segs,limit=30):
    best=(math.inf,0);hits=[]
    for a,b,d,chain in segs:
        t=max(0,min(1,((p[0]-a[0])*(b[0]-a[0])+(p[1]-a[1])*(b[1]-a[1]))/d**2))
        offset=dist(p,(a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
        along=chain+t*d
        best=min(best,(offset,along))
        if offset<=limit:hits.append((offset,along))
    groups=[]
    for h in sorted(hits,key=lambda x:x[1]):
        if groups and h[1]-groups[-1][-1][1]<=60:groups[-1].append(h)
        else:groups.append([h])
    return best,[min(g) for g in groups]
def write(path,rows):
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def audit(detail,upit,relations,points,missing,history):
    cat=[r for r in detail if r['label'].startswith('Alimentadoras')]
    byref={r['tags']['ref']:r for r in relations if r['tags']['ref'] in EXPECTED}
    assert len(cat)==len(byref)==39 and set(byref)==EXPECTED
    byid={r['attributes']['objectid']:r for r in upit}
    assert len(upit)==len(byid)==39
    missing={r['id']:r for r in missing}
    osm={p['id']:p for p in points if p['source']=='osm'}
    feeder_points={i:p for i,p in osm.items() if p['tags'].get('highway')=='bus_stop' and ('ALIMENTADOR' in norm(p['tags'].get('description')) or re.search(r'\b[CD]\d+\b',p['tags'].get('route_ref','')) or 'MEGABUS' in norm(p['tags'].get('operator')))}
    trunk_ids={f"{m['type']}/{m['ref']}" for r in relations if r['tags']['ref'].startswith('T') for m in r['members'] if role(m)}
    terminal_ids={f"{m['type']}/{m['ref']}" for r in byref.values() for m in r['members'] if role(m)}
    inventory=[];members=[];candidates=[];used=set()
    corrections={12:'Ruta 19 - Montelíbano',15:'Ruta 16 - Milán',23:'Ruta 12 - Boquerón',28:'Ruta 9 - San Joaquín'}
    for ref in sorted(byref,key=lambda s:(s[0],int(s[1:]))):
        r=byref[ref];target=name(r['tags']['name'])
        if ref=='C16':target='16 ESTADIO'
        matches=[x for x in cat if name(x['title'])==target]
        if len(matches)!=1:raise ValueError((ref,target))
        d=matches[0];assert d['slug'] not in used;used.add(d['slug'])
        assert d['direction_text'].get('ida') and d['direction_text'].get('regreso')
        if ref in UPIT:
            f=byid[UPIT[ref]]
            assert name(corrections.get(UPIT[ref],f['attributes']['name']))==target,(ref,target,f['attributes']['name'])
            paths=[[xy(p) for p in path] for path in f['geometry']['paths']];source='UPIT';source_id=UPIT[ref];gaps=sum(dist(a[-1],b[0]) for a,b in zip(paths,paths[1:]))
        else:
            assert missing[MISSING[ref]]['tags']['ref']==ref
            paths,gaps=waypaths(missing[MISSING[ref]]);source='OSM';source_id=MISSING[ref]
        segs,length=segments(paths)
        explicit=[m for m in r['members'] if role(m)]
        for n,m in enumerate(explicit,1):
            i=f"{m['type']}/{m['ref']}";p=osm[i];q=xy((p['lon'],p['lat']));best,_=projections(q,segs,100)
            members.append(dict(route_ref=ref,sequence=n,osm_id=i,role=m['role'],name=p['name'] or p['tags'].get('ref',''),lat=p['lat'],lon=p['lon'],offset_m=round(best[0],2),chainage_m=round(best[1],2),pickup_type=int(m['role'].endswith('exit_only')),drop_off_type=int(m['role'].endswith('entry_only')),status='explicit_osm_member_not_current_service_verification'))
        near=[]
        for i,p in feeder_points.items():
            if i in terminal_ids or i in trunk_ids:continue
            q=xy((p['lon'],p['lat']));best,hits=projections(q,segs)
            if best[0]>30:continue
            refs=set(re.findall(r'\b[CD]\d+\b',p['tags'].get('route_ref','')))
            if refs and ref not in refs:continue
            status='explicit_route_ref_tag' if ref in refs else 'feeder_network_proximity_only'
            row=dict(route_ref=ref,osm_id=i,name=p['name'],lat=p['lat'],lon=p['lon'],distance_m=round(best[0],2),candidate_chainages_m=';'.join(str(round(x[1],1)) for x in hits),possible_passes=len(hits),status=status)
            candidates.append(row);near.append(row)
        h=history.get(ref,{})
        inventory.append(dict(route_ref=ref,name=d['title'],catalogue_slug=d['slug'],source_url=d['url'],osm_relation=r['id'],shape_source=source,shape_source_id=source_id,length_m=round(length,1),endpoint_gap_m=round(dist(paths[0][0],paths[-1][-1]),2),join_gap_m=round(gaps,2),explicit_members=len(explicit),explicit_offsets_over_30m=sum(x['offset_m']>30 for x in members if x['route_ref']==ref),feeder_candidates_30m=len(near),candidate_multiple_passes=sum(x['possible_passes']>1 for x in near),historical_peak_min=h.get('peak_min',''),historical_offpeak_min=h.get('offpeak_min',''),historical_first=h.get('first',''),historical_source=h.get('source',''),route_specific_window='official FAQ split windows' if ref=='C24' else 'not verified; general FAQ only',current_frequency='unknown',boarding_policy='unknown; fixed stops and historical flag-stop evidence conflict',publication_status='blocked_pending_current_stop_policy_and_schedule'))
    assert len(used)==39
    return inventory,members,candidates,feeder_points
def main():
    p=argparse.ArgumentParser()
    for k in ('detail','upit','relations','points','missing','history','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    hashes={k:hashlib.sha256(getattr(a,k).read_bytes()).hexdigest() for k in (*PIN,'history')}
    assert all(hashes[k]==v for k,v in PIN.items()),'Unexpected source artifact'
    inputs={k:json.loads(getattr(a,k).read_text()) for k in hashes}
    rows,members,candidates,feeder=audit(inputs['detail'],inputs['upit']['features'],inputs['relations']['elements'],inputs['points'],inputs['missing']['elements'],inputs['history'])
    for fname,data in [('feeder-inventory.csv',rows),('explicit-members.csv',members),('feeder-stop-candidates.csv',candidates)]:write(a.out/fname,data)
    summary=dict(routes=len(rows),shape_sources=dict(Counter(r['shape_source'] for r in rows)),explicit_occurrences=len(members),unique_explicit_objects=len({m['osm_id'] for m in members}),explicit_over_30m=sum(r['explicit_offsets_over_30m'] for r in rows),network_tagged_stop_objects=len(feeder),candidate_pairs_30m=len(candidates),candidate_objects_30m=len({p['osm_id'] for p in candidates}),routes_with_candidates=sum(r['feeder_candidates_30m']>0 for r in rows),routes_without_candidates=[r['route_ref'] for r in rows if not r['feeder_candidates_30m']],historical_frequency_routes=sum(bool(r['historical_peak_min']) for r in rows),current_frequency_routes=0,source_sha256=hashes,attribution='OSM © OpenStreetMap contributors, ODbL; UPIT reuse permission not yet verified; research only, no GTFS generated')
    (a.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
