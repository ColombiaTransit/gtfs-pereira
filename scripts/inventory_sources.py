"""Read-only inventory of published Pereira routes and UPIT geometry metadata.

This is research, not a GTFS generator. Do not retry access challenges or
infer that a listed route is currently operating.
"""
import argparse, csv, hashlib, json, re, time
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit,urlencode
from urllib.request import Request,urlopen

CATALOG="https://megabus.gov.co/rutas/"
GIS="https://gis.upit.gov.co/wa_server/rest/services/Transporte/Masivo/MapServer"
LAYERS={72:("stations","Point"),73:("routes","MultiLineString")}
UA="ColombiaTransit-gtfs-pereira/0.1 (+https://github.com/ColombiaTransit/gtfs-pereira)"

def retrieve(url,limit=12000000):
    req=Request(url,headers={"User-Agent":UA,"Accept":"application/json,text/html,*/*"})
    with urlopen(req,timeout=45) as r:
        raw=r.read(limit+1)
        if len(raw)>limit:raise ValueError("Response exceeds size limit")
        if urlsplit(r.geturl()).hostname!=urlsplit(url).hostname:
            raise ValueError("Unexpected redirect host")
        return raw

class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.href=None;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.href=dict(attrs).get("href");self.parts=[]
    def handle_data(self,data):
        if self.href:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.href:
            self.links.append((self.href," ".join(" ".join(self.parts).split())))
            self.href=None;self.parts=[]

def catalogue_links(raw,base):
    parser=Links();parser.feed(raw.decode("utf-8",errors="replace"))
    routes={};pages=set()
    for href,label in parser.links:
        url=urljoin(base,href)
        p=urlsplit(url)
        if p.hostname!="megabus.gov.co":continue
        if re.fullmatch(r"/ruta/[^/]+/?",p.path):
            key=p.path.rstrip("/").rsplit("/",1)[-1]
            routes[key]={"slug":key,"url":"https://megabus.gov.co"+p.path,"label":label}
        elif (p.path.rstrip("/")=="/rutas" and p.query and not p.fragment) or re.fullmatch(r"/rutas/page/[0-9]+/?",p.path):
            pages.add(url)
    return routes,pages

def catalogue():
    pending=[CATALOG];seen=set();routes={};failures=[]
    while pending and len(seen)<24:
        url=pending.pop(0)
        if url in seen:continue
        seen.add(url)
        try:
            raw=retrieve(url)
            found,pages=catalogue_links(raw,url)
            if not found:raise ValueError("No route links in returned HTML")
            routes.update(found)
            pending.extend(sorted(pages-seen-set(pending)))
        except Exception as e:
            failures.append({"url":url,"error":str(e)})
        time.sleep(.5)
    return sorted(routes.values(),key=lambda x:x["slug"]),{"pages_examined":len(seen),"unique_route_links":len(routes),"expected_catalogue_entries":43,"failures":failures,"unvisited_pages":len(set(pending)-seen)}

def arcjson(layer,params=None):
    url=f"{GIS}/{layer}"+("/query?"+urlencode(params) if params else "?f=json")
    raw=retrieve(url);obj=json.loads(raw)
    if "error" in obj:raise ValueError(str(obj["error"]))
    return obj,hashlib.sha256(raw).hexdigest()

def inventory_layer(layer):
    meta,_=arcjson(layer)
    count,_=arcjson(layer,{"where":"1=1","returnCountOnly":"true","f":"json"})
    # Attribute rows only; geometry is downloaded in a later, reuse-reviewed phase.
    result,digest=arcjson(layer,{"where":"1=1","outFields":"objectid,name"+(",tipo" if layer==73 else ""),"returnGeometry":"false","f":"json","orderByFields":"objectid"})
    attrs=[x["attributes"] for x in result["features"]]
    if result.get("exceededTransferLimit") or len(attrs)!=count["count"]:
        raise ValueError("Incomplete attribute inventory")
    if len({x["objectid"] for x in attrs})!=len(attrs):
        raise ValueError("Duplicate object IDs")
    return attrs,{"layer":layer,"name":meta.get("name"),"geometry_type":meta.get("geometryType"),"count":len(attrs),"attribute_sha256":digest,"type_counts":dict(Counter(str(x.get("tipo")) for x in attrs)) if layer==73 else {},"copyright":meta.get("copyrightText"),"source":f"{GIS}/{layer}"}

def csvfile(path,rows):
    if not rows:return
    fields=sorted({k for r in rows for k in r})
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("artifacts/inventory"))
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    rows,summary=catalogue()
    csvfile(a.out/"official-route-links.csv",rows)
    reports=[]
    for layer,(name,_) in LAYERS.items():
        try:
            rows,report=inventory_layer(layer)
            csvfile(a.out/f"upit-{name}-attributes.csv",rows);reports.append(report)
        except Exception as e:reports.append({"layer":layer,"error":str(e)})
    report={"catalogue":summary,"gis_layers":reports,"limitations":"Website catalogue and GIS attributes are not evidence of present-day operation. No geometry, stop assignments or frequencies generated."}
    (a.out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("PEREIRA_INVENTORY",json.dumps(report,ensure_ascii=False),flush=True)
    if not summary["unique_route_links"] and all("error" in r for r in reports):
        raise SystemExit("All source inventories inaccessible")

if __name__=="__main__":main()
