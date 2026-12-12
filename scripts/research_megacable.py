"""Read-only evidence collection. No route reconstruction or GTFS generation."""
import argparse
import concurrent.futures
import hashlib
import io
import json
from pathlib import Path
import urllib.request
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path("artifacts/followup")
LIMIT = 25 * 1024 * 1024
DATASETS = {"primavera-asul":"uij8-aq6d", "molivento":"ruy3-3k5r", "la-virginia":"8qcg-har8"}
BBOX = "4.76,-75.84,4.93,-75.57"
QUERY = f'''[out:json][timeout:60];
(
 nwr["aerialway"]({BBOX});
 relation["route"~"^(aerialway|gondola|cable_car)$"]({BBOX});
);
out geom;
'''
ENDPOINTS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
def fetch(url, data=None, timeout=40):
    req = urllib.request.Request(url, data=data, headers={"User-Agent":"ColombiaTransit-Pereira-research/1.0", "Accept":"*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read(LIMIT+1)
        if len(raw)>LIMIT: raise ValueError("Response exceeds size limit")
        return raw, response.headers.get("Content-Type","")
def digest(raw): return hashlib.sha256(raw).hexdigest()
def write_json(path, obj): path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
def cable():
    out=ROOT/"overpass"; out.mkdir(parents=True,exist_ok=True)
    (out/"query.overpassql").write_text(QUERY)
    attempts=[]
    for url in ENDPOINTS:
        try:
            raw,ctype=fetch(url, urlencode({"data":QUERY}).encode(), 85)
            obj=json.loads(raw)
            if "remark" in obj: raise ValueError(str(obj["remark"]))
            elements=obj["elements"]
            summary=[{"type":e["type"],"id":e["id"],"tags":e.get("tags",{}),"lat":e.get("lat"),"lon":e.get("lon"),"geometry_points":len(e.get("geometry",[])),"members":len(e.get("members",[]))} for e in elements]
            (out/"raw.json").write_bytes(raw)
            report={"endpoint":url,"sha256":digest(raw),"count":len(elements),"elements":summary,"attempts":attempts,"attribution":"© OpenStreetMap contributors; ODbL"}
            write_json(out/"summary.json",report)
            print("PEREIRA_OVERPASS",json.dumps(report,ensure_ascii=False),flush=True)
            return
        except Exception as exc:
            attempts.append({"endpoint":url,"error":str(exc)})
    write_json(out/"summary.json",{"attempts":attempts})
    print("PEREIRA_OVERPASS_FAILED",json.dumps(attempts),flush=True)
    raise RuntimeError("No complete Overpass result")
def inspect_kml(raw):
    root=ET.fromstring(raw)
    if root.tag.split("}")[-1]!="kml": raise ValueError("Not KML")
    counts={}
    for e in root.iter():
        tag=e.tag.split("}")[-1]
        if tag in {"LineString","Point","Polygon","Placemark","NetworkLink","MultiGeometry"}:
            counts[tag]=counts.get(tag,0)+1
    return counts
def inspect_export(raw, fmt):
    if fmt=="KML": return {"kml":inspect_kml(raw)}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=z.infolist()
        if sum(x.file_size for x in members)>LIMIT*4: raise ValueError("Archive uncompressed size limit")
        if fmt=="KMZ":
            return {"members":[x.filename for x in members],"kml":{x.filename:inspect_kml(z.read(x)) for x in members if x.filename.lower().endswith(".kml")}}
        return {"members":[x.filename for x in members],"shp_files":sum(x.filename.lower().endswith(".shp") for x in members)}
def export_one(slug, ident, fmt):
    url=f"https://www.datos.gov.co/api/geospatial/{ident}?"+urlencode({"format":fmt,"method":"export"})
    report={"route":slug,"dataset":ident,"format":fmt,"url":url}
    try:
        raw,ctype=fetch(url)
        report.update(content_type=ctype,bytes=len(raw),sha256=digest(raw))
        report.update(inspect_export(raw,fmt))
        suffix={"KML":"kml","KMZ":"kmz","Shapefile":"zip"}[fmt]
        (ROOT/"exports"/f"{slug}-{fmt}.{suffix}").write_bytes(raw)
    except Exception as exc: report["error"]=str(exc)
    print("PEREIRA_EXPORT",json.dumps(report,ensure_ascii=False),flush=True)
    return report
def exports():
    out=ROOT/"exports";out.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(export_one,slug,ident,fmt) for slug,ident in DATASETS.items() for fmt in ("KML","KMZ","Shapefile")]
        reports=[f.result() for f in futures]
    write_json(out/"summary.json",reports)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["overpass","exports"])
    args=parser.parse_args()
    (cable if args.mode=="overpass" else exports)()
