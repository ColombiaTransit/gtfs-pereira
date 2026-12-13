"""Targeted official GIS discovery for Pereira TPC; no speculative geometry or private APIs."""
import argparse,json,re,time
from pathlib import Path
from urllib.parse import urlencode
from research_tpc_sources import fetch,save
from recover_amco_documents import fold

ITEM="c32ced1ac5804240b69a835aec82e34c"
API="https://www.arcgis.com/sharing/rest/"
TERMS=['"transporte colectivo"','"rutas de transporte"','"rutas de buses"','"transporte público"','movilidad','paraderos']
def get(path,params):
    raw,meta=fetch(API+path+"?"+urlencode(params))
    data=json.loads(raw)
    if "error" in data:raise ValueError(str(data["error"])[:250])
    return data,meta
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    records={};errors=[];queries=[]
    owner=org=None
    try:
        item,meta=get("content/items/"+ITEM,{"f":"json"})
        owner=item.get("owner");org=item.get("orgId")
        save(a.out/"municipal-seed.json",{"id":ITEM,"owner":owner,"orgId":org,"title":item.get("title"),"url":item.get("url"),"meta":meta})
    except Exception as exc:errors.append({"source":"seed","error":str(exc)[:250]})
    for term in TERMS:
        scopes=['(Pereira OR Dosquebradas OR "La Virginia" OR AMCO)']
        if owner and re.fullmatch(r"[A-Za-z0-9_.@-]+",owner):scopes.append("owner:"+owner)
        if org and re.fullmatch(r"[A-Za-z0-9]+",org):scopes.append("orgid:"+org)
        for scope in dict.fromkeys(scopes):
            q=term+" AND "+scope
            try:
                data,meta=get("search",{"q":q,"f":"json","num":100,"start":1})
                queries.append({"q":q,"total":data.get("total"),"nextStart":data.get("nextStart"),"returned":len(data.get("results",[]))})
                for r in data.get("results",[]):
                    # Retain exact public catalog item IDs and metadata only.
                    if r.get("id"):
                        records[r["id"]]={k:r.get(k) for k in ("id","title","owner","type","url","description","tags","extent","modified","access","orgId","licenseInfo")}
            except Exception as exc:errors.append({"q":q,"error":str(exc)[:250]})
            time.sleep(.5)
    candidates=[]
    for r in records.values():
        t=fold(" ".join([str(r.get("title") or ""),str(r.get("description") or ""),str(r.get("tags") or "")]))
        if re.search(r"TRANSPORTE|PARADERO|BUSES|MOVILIDAD|RUTA",t):
            candidates.append(r)
    save(a.out/"all-items.json",list(records.values()))
    save(a.out/"candidate-items.json",candidates)
    summary={"seed_owner":owner,"seed_org":org,"queries":queries,"errors":errors,"items":len(records),"candidates":len(candidates),"limitations":"Search first page per query; no actual geometry downloaded, verify scope, dates and licensing before use. Generic mobility and road layers are not TPC routes."}
    save(a.out/"summary.json",summary)
    print("TPC_GIS_DISCOVERY",json.dumps(summary,ensure_ascii=False),flush=True)
    for r in candidates:print("TPC_GIS_CANDIDATE",json.dumps({k:r[k] for k in ("id","title","owner","type","url")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
