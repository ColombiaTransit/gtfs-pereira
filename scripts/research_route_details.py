"""Inspect pinned Megabus route links and alternative official station dataset.

Read published itinerary evidence; do not infer coordinates from images or
turn projected stations into active boarding points. Source extracts are
temporary research artifacts, not a released feed.
"""
import argparse,csv,hashlib,json,re,time
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit,urlencode
from inventory_sources import retrieve,csvfile

STATION_ID="w6sc-6cef"
STATION_API="https://www.datos.gov.co/resource/"+STATION_ID+".json"
STATION_META="https://www.datos.gov.co/api/views/"+STATION_ID+".json"
RESOURCE=re.compile(r"\.(?:kml|kmz|geojson|gpx|pdf|xlsx?|csv)(?:[?#]|$)",re.I)

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.resources=set();self.scripts=set()
        self.hidden=[];self.title=[];self.h1=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag in ("script","style","noscript"):
            self.hidden.append(tag)
        if tag=="h1":self.h1=True
        if tag in ("p","li","h1","h2","h3","br","div","section","tr"):
            self.parts.append("\n")
        for key in ("href","src","data-src","data-url","data-map","data-kml"):
            val=attrs.get(key,"")
            if not val:continue
            if RESOURCE.search(val) or any(t in val.lower() for t in ("google.com/maps","google.com/map","maps.google","google.com/maps/d","arcgis.com","openstreetmap.org/export","umap.")):
                self.resources.add(val)
            if tag=="script" and key=="src":self.scripts.add(val)
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript") and self.hidden and self.hidden[-1]==tag:
            self.hidden.pop()
        if tag=="h1":self.h1=False
        if tag in ("p","li","h1","h2","h3","div","section","tr"):self.parts.append("\n")
    def handle_data(self,data):
        if not self.hidden:
            self.parts.append(data)
            if self.h1:self.title.append(data)

def parse_detail(raw,url):
    page=Page();page.feed(raw.decode("utf-8",errors="replace"))
    lines=[" ".join(x.split()) for x in "".join(page.parts).splitlines() if x.strip()]
    title=" ".join(" ".join(page.title).split())
    # Extract only explicit direction blocks; keep original text for temporary review.
    directions={}
    current=None
    for line in lines:
        if re.match(r"^(¿Buscabas|¿Necesitas|Sede principal|Horario de atención|Canales de atención)",line,re.I):
            current=None
        m=re.match(r"^(Ida|Regreso|Retorno)\s*[:：]\s*(.*)$",line,re.I)
        if m:
            current="ida" if m[1].lower()=="ida" else "regreso"
            directions.setdefault(current,[]).append(m[2])
        elif current and line and len(line)<5000:
            directions[current].append(line)
    candidates=sorted({urljoin(url,v) for v in page.resources if urlsplit(urljoin(url,v)).scheme in ("http","https")})
    scripts=sorted({urljoin(url,v) for v in page.scripts if urlsplit(urljoin(url,v)).hostname==urlsplit(url).hostname})
    schedule=[l for l in lines if re.search(r"\b(frecuencia|frecuencias|cada\s+\d+\s+minutos|hora de salida|primera salida|última salida)\b",l,re.I)]
    # Contact-office hours excluded by using only explicit operation keywords.
    return {"title":title,"direction_text":{k:" ".join(v).strip() for k,v in directions.items()},
            "resource_links":candidates,"script_links":scripts,"schedule_evidence":schedule,
            "status":"route_detail" if title and (directions or candidates) else "unconfirmed_page"}

def stations(out):
    meta_raw=retrieve(STATION_META)
    meta=json.loads(meta_raw)
    if meta.get("id")!=STATION_ID:raise ValueError("Unexpected dataset metadata")
    columns=[{"name":c.get("name"),"field":c.get("fieldName"),"type":c.get("dataTypeName")} for c in meta.get("columns",[]) if not str(c.get("fieldName","")).startswith(":")]
    count=json.loads(retrieve(STATION_API+"?"+urlencode({"$select":"count(*)"})))
    n=int(count[0]["count"])
    if n>10000:raise ValueError("Unexpected dataset size")
    raw=retrieve(STATION_API+"?"+urlencode({"$limit":str(max(1,n))}))
    rows=json.loads(raw)
    if not isinstance(rows,list) or len(rows)!=n:raise ValueError("Incomplete station result")
    project_fields=[c["field"] for c in columns if "proyecto" in str(c["name"]).lower()]
    project=project_fields[0] if len(project_fields)==1 else None
    status=Counter(str(r.get(project,"missing")) for r in rows) if project else {}
    geo_fields=[c["field"] for c in columns if c["type"] in ("location","point","multipoint","polygon","multipolygon","line","multiline")]
    report={"dataset":STATION_ID,"name":meta.get("name"),"count":n,"columns":columns,
            "project_status_counts":dict(status),"geometry_fields":geo_fields,
            "populated_geometry_counts":{f:sum(bool(r.get(f)) for r in rows) for f in geo_fields},
            "metadata_sha256":hashlib.sha256(meta_raw).hexdigest(),
            "data_sha256":hashlib.sha256(raw).hexdigest(),"license":meta.get("licenseId"),
            "source":STATION_META,"limitations":"Contains planned and existing infrastructure; not an active stop inventory."}
    (out/"station-dataset-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("PEREIRA_STATIONS",json.dumps(report,ensure_ascii=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--catalogue",type=Path,required=True)
    p.add_argument("--out",type=Path,default=Path("artifacts/route-detail"))
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    with a.catalogue.open(encoding="utf-8",newline="") as f: rows=list(csv.DictReader(f))
    if len(rows)!=43 or len({r["slug"] for r in rows})!=43:raise ValueError("Unexpected route inventory")
    results=[]
    for r in rows:
        try:
            url=r["url"];parsed=urlsplit(url)
            if parsed.hostname!="megabus.gov.co" or parsed.scheme!="https" or not re.fullmatch(r"/ruta/[^/]+/?",parsed.path):raise ValueError("Unexpected route URL")
            raw=retrieve(url)
            d={**r,**parse_detail(raw,url),"sha256":hashlib.sha256(raw).hexdigest()}
        except Exception as e:d={**r,"status":"failed","error":str(e)}
        results.append(d)
        print("PEREIRA_DETAIL",json.dumps({k:v for k,v in d.items() if k not in ("direction_text","schedule_evidence","script_links")},ensure_ascii=False),flush=True)
        time.sleep(.6)
    (a.out/"route-detail.json").write_text(json.dumps(results,ensure_ascii=False,indent=2))
    csvfile(a.out/"route-detail-summary.csv",[{"slug":r["slug"],"url":r["url"],"title":r.get("title",""),"status":r["status"],"ida":bool(r.get("direction_text",{}).get("ida")),"regreso":bool(r.get("direction_text",{}).get("regreso")),"resource_count":len(r.get("resource_links",[])),"schedule_evidence_count":len(r.get("schedule_evidence",[]))} for r in results])
    summary={"route_pages":len(results),"statuses":dict(Counter(r["status"] for r in results)),"direction_counts":dict(Counter(k for r in results for k,v in r.get("direction_text",{}).items() if v)),"pages_with_resources":sum(bool(r.get("resource_links")) for r in results),"pages_with_schedule_evidence":sum(bool(r.get("schedule_evidence")) for r in results)}
    try:summary["stations"]=stations(a.out)["count"]
    except Exception as e:summary["station_error"]=str(e)
    (a.out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print("PEREIRA_DETAIL_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
