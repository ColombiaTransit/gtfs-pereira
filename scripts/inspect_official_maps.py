"""Inspect public map embeds, map files and explicitly linked first-party scripts.
No reconstruction, authentication bypass, or GTFS generation."""
import argparse
from collections import Counter
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit, parse_qs, unquote, urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT=Path("artifacts/official-maps")
LIMIT=20*1024*1024
PAGES={
    "routes":"https://megabus.gov.co/rutas/",
    "environment":"https://sites.google.com/megabus.gov.co/siamegabus/inicio",
    "archive":"https://archivo.megabus.gov.co/index.php/servicios/rutas",
    "megacable":"https://megabus.gov.co/ruta/megacable/",
}
MAP_PATTERN=re.compile(r"maps/(?:d/|embed|ms)|mymaps|arcgis|mapserver|featureserver|leaflet|mapbox|openlayers|(?:\.kml|\.kmz|\.geojson|\.gpx|\.svg|\.pdf)(?:[?#]|$)|(?:mapa|map-|map_)",re.I)
URL_PATTERN=re.compile(r"https?://[^\s<>\"'\\]+")
def clean(s):
    s=html.unescape(s)
    for k,v in [(r"\u003d","="),(r"\u0026","&"),(r"\u002f","/"),(r"\u003a",":"),(r"\x3d","="),(r"\x26","&"),(r"\/","/")]:
        s=re.sub(re.escape(k),lambda _:v,s,flags=re.I)
    return s
class Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if v and (k in {"src","href","data-src","srcset","data-url","data-embed-url","data-iframe-src","data-href"} or "map" in k or "embed" in k):
                self.refs.append((tag,k,v))
def inspect_html(raw,url):
    decoded=clean(raw.decode("utf-8",errors="replace"))
    p=Markup()
    p.feed(raw.decode("utf-8",errors="replace"))
    candidates=set()
    scripts=set()
    for tag,key,value in p.refs:
        value=clean(value)
        if value.startswith(("http://","https://","/")):
            full=urljoin(url,value)
            if tag=="iframe" or MAP_PATTERN.search(full):
                candidates.add(full)
            if tag=="script" and urlsplit(full).hostname in {"megabus.gov.co","www.megabus.gov.co","archivo.megabus.gov.co"}:
                scripts.add(full)
        for u in URL_PATTERN.findall(value):
            if MAP_PATTERN.search(u):candidates.add(u)
    for variant in (decoded,unquote(decoded)):
        for u in URL_PATTERN.findall(variant):
            if MAP_PATTERN.search(u): candidates.add(u.rstrip("),;]"))
    ids=set()
    for u in candidates:
        parsed=urlsplit(u)
        if parsed.hostname in {"www.google.com","google.com","maps.google.com"} and "/maps/d/" in parsed.path:
            for mid in parse_qs(parsed.query).get("mid",[]):
                if re.fullmatch(r"[A-Za-z0-9_-]{10,150}",mid):ids.add(mid)
    # Detect embedded JSON URLs that contain escaped ampersands/equals.
    for m in re.finditer(r"maps/d/(?:[a-z]{2}/)?(?:u/\d+/)?(?:embed|viewer|edit)[^\"'<> ]{0,800}?[?&]mid=([A-Za-z0-9_-]{10,150})",decoded):
        ids.add(m.group(1))
    return {"candidates":sorted(candidates),"scripts":sorted(scripts),"mymaps_ids":sorted(ids)}
def fetch(url):
    req=Request(url,headers={"User-Agent":"ColombiaTransit-Pereira-research/1.0","Accept":"*/*"})
    with urlopen(req,timeout=25) as resp:
        data=resp.read(LIMIT+1)
        if len(data)>LIMIT:raise ValueError("response exceeds limit")
        return data,resp.headers.get("Content-Type",""),resp.geturl()
def save_json(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def inspect_kml(raw):
    root=ET.fromstring(raw)
    if root.tag.split("}")[-1]!="kml":raise ValueError("Not a KML response")
    def local(el):return el.tag.split("}")[-1]
    result=[]
    for el in root.iter():
        if local(el)!="Placemark":continue
        name=next((x.text for x in el if local(x)=="name"),None)
        types=Counter(local(x) for x in el.iter() if local(x) in {"Point","LineString","Polygon","MultiGeometry"})
        result.append({"name":name,"geometry_types":dict(types)})
    return {"placemarks":len(result),"geometry_counts":dict(Counter(t for x in result for t,n in x["geometry_types"].items() for _ in range(n))),"items":result,"network_links":sum(local(x)=="NetworkLink" for x in root.iter())}
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("page",choices=PAGES)
    args=parser.parse_args()
    out=ROOT/args.page;out.mkdir(parents=True,exist_ok=True)
    url=PAGES[args.page]
    try:
        raw,ctype,final=fetch(url)
        (out/"page.html").write_bytes(raw)
        report=inspect_html(raw,final)
        report.update(url=url,final_url=final,content_type=ctype,sha256=hashlib.sha256(raw).hexdigest())
        if b"Please wait while your request is being verified" in raw or b"Just a moment..." in raw:
            report["warning"]="Challenge page; do not infer absence of map."
    except Exception as exc:
        report={"url":url,"error":str(exc)}
    save_json(out/"page-summary.json",report)
    print("PEREIRA_MAP_PAGE",json.dumps(report,ensure_ascii=False),flush=True)
    # Only public export URLs for IDs actually discovered on official pages.
    for mid in report.get("mymaps_ids",[])[:10]:
        export="https://www.google.com/maps/d/kml?"+urlencode({"mid":mid,"forcekml":1})
        r={"mid":mid,"url":export}
        try:
            raw,ctype,final=fetch(export)
            r.update(content_type=ctype,final_url=final,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
            r.update(inspect_kml(raw))
            (out/f"{mid}.kml").write_bytes(raw)
        except Exception as exc:r["error"]=str(exc)
        save_json(out/f"{mid}-summary.json",r)
        print("PEREIRA_MAP_KML",json.dumps(r,ensure_ascii=False),flush=True)
    # Inspect only first-party script URLs, without executing scripts.
    for i,link in enumerate(report.get("scripts",[])[:12]):
        r={"url":link}
        try:
            raw,ctype,final=fetch(link)
            decoded=clean(raw.decode("utf-8",errors="replace"))
            matches=sorted({u for u in URL_PATTERN.findall(decoded) if MAP_PATTERN.search(u)})
            r.update(content_type=ctype,sha256=hashlib.sha256(raw).hexdigest(),map_urls=matches[:100],keywords=sorted(set(re.findall(r"(?i)\b(?:leaflet|geojson|mapbox|arcgis|openlayers|google\.maps|FeatureServer|MapServer)\b",decoded))))
        except Exception as exc:r["error"]=str(exc)
        save_json(out/f"script-{i}.json",r)
        if r.get("map_urls") or r.get("keywords"):print("PEREIRA_MAP_SCRIPT",json.dumps(r,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
