"""Recover original public route KML/KMZ files, without reconstructing shapes."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit, urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import zipfile
from inspect_official_maps import Markup, clean, inspect_html, inspect_kml, URL_PATTERN

ROOT=Path("artifacts/route-kml")
LIMIT=20*1024*1024
ID=re.compile(r"(?<![A-Za-z0-9])([a-z0-9]{4}-[a-z0-9]{4})(?![A-Za-z0-9])",re.I)
ROUTE_PATH="/index.php/servicios/rutas/rutas-datos-abiertos/"
HOSTS={"megabus.gov.co","www.megabus.gov.co","archivo.megabus.gov.co"}
DATA_HOSTS={"datos.gov.co","www.datos.gov.co"}
GOOGLE_HOSTS={"www.google.com","google.com","maps.google.com"}
def digest(b):return hashlib.sha256(b).hexdigest()
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def fetch(url):
    request=Request(url,headers={"User-Agent":"ColombiaTransit-Pereira-research/1.0","Accept":"*/*"})
    with urlopen(request,timeout=22) as r:
        raw=r.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError("response exceeds limit")
        return raw,r.geturl(),r.headers.get("Content-Type","")
def links(raw,base):
    decoded=clean(raw.decode("utf-8",errors="replace"))
    p=Markup();p.feed(decoded)
    found=set()
    for _,_,v in p.refs:
        v=clean(v)
        if v.startswith(("https://","http://","/")):found.add(urljoin(base,v))
        for u in URL_PATTERN.findall(v):found.add(u.rstrip("),;]"))
    found.update(u.rstrip("),;]") for u in URL_PATTERN.findall(decoded))
    return sorted(found)
def route_links(raw):
    found={}
    for u in links(raw,"https://archivo.megabus.gov.co/index.php/servicios/rutas"):
        p=urlsplit(u)
        if p.hostname in HOSTS and p.path.startswith(ROUTE_PATH):
            slug=p.path[len(ROUTE_PATH):].strip("/")
            if re.fullmatch(r"[a-z0-9-]+",slug):
                found[slug]={"slug":slug,"source_link":u,"archive_url":"https://archivo.megabus.gov.co"+p.path}
    return [found[k] for k in sorted(found)]
def dataset_ids(urls):
    return sorted({m.group(1).lower() for u in urls if urlsplit(u).hostname in DATA_HOSTS for m in ID.finditer(urlsplit(u).path)})
def inspect_file(raw):
    if zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            if sum(x.file_size for x in infos)>LIMIT*4:raise ValueError("uncompressed archive too large")
            kml={x.filename:inspect_kml(z.read(x)) for x in infos if x.filename.lower().endswith(".kml")}
            if not kml:raise ValueError("ZIP contains no KML")
            return "kmz",kml
    return "kml",{"document":inspect_kml(raw)}
def download(url,out,label):
    r={"url":url}
    try:
        raw,final,ctype=fetch(url)
        r.update(final_url=final,content_type=ctype,bytes=len(raw),sha256=digest(raw))
        ext,docs=inspect_file(raw)
        r["documents"]=docs
        r["geometry_counts"]={k:sum(d["geometry_counts"].get(k,0) for d in docs.values()) for k in ("Point","LineString","Polygon")}
        r["network_links"]=sum(d["network_links"] for d in docs.values())
        r["usable_geometry_candidate"]=any(r["geometry_counts"].values())
        (out/f"{label}.{ext}").write_bytes(raw)
    except Exception as e:r["error"]=str(e)
    # Full names are stored in the artifact; logs are compact.
    save(out/f"{label}.json",r)
    return {k:v for k,v in r.items() if k!="documents"}
def inspect_route(route):
    slug=route["slug"];out=ROOT/slug;out.mkdir(parents=True,exist_ok=True)
    r=dict(route);raw=None
    try:
        raw,final,ctype=fetch(route["archive_url"])
        (out/"page.html").write_bytes(raw)
        r.update(page_url=final,page_content_type=ctype,page_sha256=digest(raw))
        if b"Please wait while your request is being verified" in raw or b"Just a moment..." in raw:
            raise ValueError("verification challenge")
        urls=links(raw,final)
        ids=dataset_ids(urls)
        r["dataset_ids"]=ids
        r["data_links"]=[u for u in urls if urlsplit(u).hostname in DATA_HOSTS]
        r["mymaps_ids"]=inspect_html(raw,final)["mymaps_ids"]
        candidates=[u for u in urls if urlsplit(u).hostname in HOSTS|DATA_HOSTS|GOOGLE_HOSTS and re.search(r"\.(?:kml|kmz)$",urlsplit(u).path,re.I)]
        candidates=list(dict.fromkeys(candidates))
        r["direct_files"]=candidates
        exports=[]
        for i,u in enumerate(candidates[:8]):exports.append(download(u,out,f"direct-{i}"))
        for mid in r["mymaps_ids"][:3]:
            exports.append(download("https://www.google.com/maps/d/kml?"+urlencode({"mid":mid,"forcekml":1}),out,f"mymaps-{mid}"))
        for ident in ids[:4]:
            # The legacy pages explicitly link these public datasets.
            # Try original geospatial exports; only try KMZ if KML has no geometry.
            base=f"https://www.datos.gov.co/api/geospatial/{ident}?"
            k=download(base+urlencode({"format":"KML","method":"export"}),out,f"{ident}-kml")
            exports.append(k)
            if not k.get("usable_geometry_candidate"):
                exports.append(download(base+urlencode({"format":"KMZ","method":"export"}),out,f"{ident}-kmz"))
        r["exports"]=exports
    except Exception as e:r["error"]=str(e)
    save(out/"summary.json",r)
    print("PEREIRA_ROUTE_KML",json.dumps(r,ensure_ascii=False),flush=True)
    return r
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--archive",required=True,type=Path)
    p.add_argument("--batch",required=True,type=int,choices=range(6))
    args=p.parse_args()
    routes=route_links(args.archive.read_bytes())
    if len(routes)!=42:raise ValueError(f"Expected 42 pinned historical routes, got {len(routes)}")
    ROOT.mkdir(parents=True,exist_ok=True)
    save(ROOT/"catalogue.json",routes)
    batch=routes[args.batch::6]
    reports=[inspect_route(r) for r in batch]
    save(ROOT/"batch-summary.json",reports)
    print("PEREIRA_KML_BATCH",json.dumps({"batch":args.batch,"routes":len(reports),"with_geometry":sum(any(e.get("usable_geometry_candidate") for e in r.get("exports",[])) for r in reports),"with_dataset_ids":sum(bool(r.get("dataset_ids")) for r in reports)}),flush=True)
if __name__=="__main__":main()
