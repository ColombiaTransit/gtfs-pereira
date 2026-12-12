"""Compare exact pinned UPIT features with official route catalogue.

Name matching is evidence triage, never an assertion of route identity.
A station near a line is not necessarily a served station. Preserve original
geometry orientation; closed loops and open paths require directional review.
"""
import argparse, csv, hashlib, json, math, re, unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from inventory_sources import csvfile

ROUTES_SHA="7f70bbc3b25a29b64afc3d416f1d6b0fad873cab8ca370f17e5e66ec7a8ca7fa"
STATIONS_SHA="803ea5702cc657e807079f0fc84a98506477731af6eb20478fa0204191f26b7f"
SCALE=(111195*math.cos(math.radians(4.8)),111195)
THRESHOLDS=(15,30,50,100)
# Explicit corrections of damaged names in the pinned UPIT response.
# Apply only to the exact observed object ID and raw string.
NAME_CORRECTIONS={
    12:("Ruta 19 - Montel?bano","Ruta 19 - Montelíbano"),
    15:("Ruta 16 - Mil?n","Ruta 16 - Milán"),
    23:("Ruta 12 - Boquer?n","Ruta 12 - Boquerón"),
    28:("Ruta 9 - San Joaqu?n","Ruta 9 - San Joaquín"),
}
def corrected_name(objectid,name):
    pair=NAME_CORRECTIONS.get(objectid)
    if pair:
        if name!=pair[0]:raise ValueError("Pinned damaged name changed")
        return pair[1]
    return name
def norm(value):
    return " ".join(re.findall(r"[A-Z0-9]+",unicodedata.normalize("NFKD",str(value)).encode("ascii","ignore").decode().upper()))
def key(value):
    v=norm(value)
    v=re.sub(r"^(?:RUTA|ALIMENTADORA|ALIMENTADOR)\s+","",v)
    return v
def number(value):
    m=re.match(r"^(?:TRONCAL\s+)?(\d+)\b",key(value))
    return str(int(m[1])) if m else None
def basin(value):
    n=norm(value)
    if "DOSQUEBRADAS" in n or "DOSQEUBRADAS" in n:return "DOSQUEBRADAS"
    if re.search(r"\bCUBA\b",n):return "CUBA"
    return ""
def tokens(value):
    return set(key(value).split())-{"RUTA","TRONCAL","ALIMENTADORA","ALIMENTADOR","CUBA","DOSQUEBRADAS","DE","DEL","LA","EL","LOS","LAS","Y","I","II"}
def match(name,typ,catalogue):
    k=key(name);num=number(name);is_trunk=norm(typ)=="TRONCAL"
    candidates=[]
    for r in catalogue:
        title=r.get("title","");slug=r["slug"]
        if slug=="megacable":continue
        if slug.startswith("troncal-")!=is_trunk:continue
        n=number(title)
        if num and n and num!=n:continue
        if key(title)==k:
            score=100;reason="exact_normalized_name"
        elif num and num==n and is_trunk:
            score=95;reason="trunk_number"
        else:
            a=tokens(name);b=tokens(title)
            # Ignore route number itself; do not treat same number as a name match.
            a={x for x in a if not x.isdigit()};b={x for x in b if not x.isdigit()}
            overlap=a&b
            if overlap:
                score=round(80*len(overlap)/len(a|b),2)+(10 if num and n==num else 0)
                reason="name_token_overlap"
            elif num and n==num:
                score=20;reason="number_only"
            else:continue
        nb=basin(name)
        rb=basin(r.get("label",""))
        if nb and rb and nb!=rb and not is_trunk:continue
        candidates.append({"slug":slug,"title":title,"basin":rb,"score":score,"reason":reason})
    candidates.sort(key=lambda c:(-c["score"],c["slug"]))
    if not candidates:return {"status":"unmatched","candidates":[]}
    top=candidates[0]
    unique=len(candidates)==1 or candidates[1]["score"]<top["score"]
    status="unique_identity_candidate" if unique and top["score"]>=95 else "review"
    return {"status":status,"candidates":candidates[:5]}

def load(path,digest,count):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError("Unexpected source checksum "+str(path))
    d=json.loads(raw);sr=d.get("spatialReference",{})
    if sr.get("latestWkid",sr.get("wkid"))!=4326 or d.get("exceededTransferLimit") or len(d["features"])!=count:
        raise ValueError("Incomplete or unexpected source")
    return d["features"]
def attrs(f):return {k.lower():v for k,v in f["attributes"].items()}
def xy(p):return (p[0]*SCALE[0],p[1]*SCALE[1])
def distance(a,b):return math.hypot(a[0]-b[0],a[1]-b[1])
def line_length(line):return sum(distance(a,b) for a,b in zip(line,line[1:]))
def project(point,line):
    best=(math.inf,0.0);chain=0.
    for a,b in zip(line,line[1:]):
        dx=b[0]-a[0];dy=b[1]-a[1];l2=dx*dx+dy*dy
        if not l2:continue
        t=max(0.,min(1.,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/l2))
        length=math.sqrt(l2)
        d=distance(point,(a[0]+t*dx,a[1]+t*dy))
        if d<best[0]:best=(d,chain+t*length)
        chain+=length
    return best

def main():
    p=argparse.ArgumentParser()
    for arg in ("routes","stations","catalogue","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    catalogue=json.loads(a.catalogue.read_text())
    if len(catalogue)!=43 or len({r["slug"] for r in catalogue})!=43:raise ValueError("Catalogue count changed")
    rr=load(a.routes,ROUTES_SHA,39);ss=load(a.stations,STATIONS_SHA,40)
    station_rows=[]
    for f in ss:
        at=attrs(f);g=f["geometry"];station_rows.append((at["objectid"],at["name"],xy((g["x"],g["y"]))))
    records=[];proximity=[];claims=defaultdict(list)
    for f in rr:
        at=attrs(f);paths=f["geometry"]["paths"]
        if len(paths)!=1 or len(paths[0])<2:raise ValueError("Unexpected geometry structure")
        points=paths[0];line=[xy(p) for p in points]
        length=line_length(line);gap=distance(line[0],line[-1])
        name=corrected_name(at["objectid"],at["name"])
        result=match(name,at.get("tipo",""),catalogue)
        if result["status"]=="unique_identity_candidate":
            claims[result["candidates"][0]["slug"]].append(at["objectid"])
        near=[]
        for sid,name,pt in station_rows:
            offset,chain=project(pt,line)
            if offset<=100:
                near.append({"station_id":sid,"station_name":name,"distance_m":round(offset,2),"along_m":round(chain,2)})
        near.sort(key=lambda x:x["along_m"])
        row={"objectid":at["objectid"],"name":at["name"],"matched_name":name,"type":at.get("tipo"),"points":len(points),
             "length_m":round(length,2),"endpoint_gap_m":round(gap,2),"closed_within_50m":gap<=50,
             "duplicate_adjacent_points":sum(x==y for x,y in zip(points,points[1:])),
             "start":points[0],"end":points[-1],
             "station_proximity_counts":{str(t):sum(x["distance_m"]<=t for x in near) for t in THRESHOLDS},**result}
        records.append(row)
        for x in near:proximity.append({"route_objectid":at["objectid"],"route_name":at["name"],**x})
    for r in records:
        if r["status"]=="unique_identity_candidate" and len(claims[r["candidates"][0]["slug"]])!=1:r["status"]="multiple_geometry_claims"
        print("PEREIRA_MATCH",json.dumps(r,ensure_ascii=False),flush=True)
    matched={r["candidates"][0]["slug"] for r in records if r["status"]=="unique_identity_candidate"}
    missing=[{"slug":r["slug"],"title":r.get("title"),"label":r.get("label")} for r in catalogue if r["slug"] not in matched]
    summary={"route_features":len(records),"station_features":len(station_rows),"catalogue_entries":len(catalogue),"match_statuses":dict(Counter(r["status"] for r in records)),"unique_catalogue_candidates":len(matched),"unmatched_catalogue_entries":missing,"closed_within_50m":sum(r["closed_within_50m"] for r in records),"station_proximity_pairs":len(proximity),"limitations":"Distances use a local metric approximation for screening. Singlepart or near-closed geometry does not establish a complete directional pattern; station proximity is not boarding evidence. No GTFS generated."}
    (a.out/"route-match-report.json").write_text(json.dumps({"summary":summary,"routes":records},ensure_ascii=False,indent=2))
    csvfile(a.out/"station-proximity.csv",proximity)
    print("PEREIRA_MATCH_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
