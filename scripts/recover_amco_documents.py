"""Recover official AMCO regulatory index and inspect the pinned public gazette annex.

No route reconstruction. Keep public regulatory evidence separate from the court filing.
"""
import argparse,hashlib,json,re,time,unicodedata
from pathlib import Path
from urllib.parse import urljoin,urlparse
from research_tpc_sources import fetch,save,normalized,GAZETTE,route_refs

EXPECTED_SHA="a312d875a47e409c3719a9a42bf843ffdf3d5ecaf836a8f0fe9241ac9e223fe0"
# Explicitly indexed legal-annex pages; not an assumption that all 98 pages are gazette.
INDEXED_PAGES=(32,35,36,37,66,95)
INDEX_URLS={
    "transport-normativity":"https://www.amco.gov.co/documentos/12/normatividad-transporte/",
    "resolutions-2026":"https://www.amco.gov.co/publicaciones/440/resoluciones-2026/",
    "resolution-159-forum":"https://www.amco.gov.co/foros/ver/4/borrador-de-resolucion-por-medio-de-la-cual-se-modifica-la-resolucion-n-159/",
    "metropolitan-gazettes":"https://www.amco.gov.co/documentos/2/gacetas-metropolitanas/",
}
RELEVANT=re.compile(r"159\b|resoluci[oó]n|gaceta|202[1-6]|transporte|colectivo|ruta|itinerario|frecuencia|horario|normatividad|descargar|\.pdf(?:$|\?)",re.I)
TRANSPORT=re.compile(r"\brutas?\b|recorrido|itinerario|frecuencia|despacho|transporte p[uú]blico|empresa transportadora|hora pico|hora valle",re.I)
def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD",text.upper()) if not unicodedata.combining(c))
def page_flags(text):
    t=fold(normalized(text))
    header=bool(re.search(r"GACETA\s+(?:METROPOLITANA|EXTRAORDINARIA)",t))
    agency=bool(re.search(r"CENTRO\s*[-–]?\s*OCCIDENTE|AREA\s+METROPOLITANA",t))
    date=bool(re.search(r"2021",t))
    transport=len(TRANSPORT.findall(text))
    return {"text_characters":len(text.strip()),"gazette_header":header,"agency_header":agency,"year_2021":date,"transport_terms":transport,
            "verified_gazette_text":header and agency and date}
def inspect_annex(out):
    import fitz
    raw,meta=fetch(GAZETTE)
    if meta["sha256"]!=EXPECTED_SHA:raise ValueError("Pinned public PDF changed; review page identity before extraction")
    if not raw.startswith(b"%PDF-"):raise ValueError("Unexpected content")
    pages=[];records=[]
    preview=out/"annex-previews";preview.mkdir(exist_ok=True)
    with fitz.open(stream=raw,filetype="pdf") as doc:
        if len(doc)!=98:raise ValueError("Unexpected PDF page count")
        for i in range(29,min(96,len(doc))):
            page=doc[i];text=page.get_text("text",sort=True)
            flags=page_flags(text);page_no=i+1
            flags.update(pdf_page=page_no,image_count=len(page.get_images(full=True)),rotation=page.rotation)
            pages.append(flags)
            if flags["verified_gazette_text"]:
                records.append({"pdf_page":page_no,"text":text,"route_ref_mentions":route_refs(text),"evidence":"verified_gazette_header"})
            # Header crops only for the candidate range, not full court pages.
            # Known indexed legal pages may be viewed individually, to confirm actual layout.
            if page_no in INDEXED_PAGES:
                rect=page.rect
                clip=fitz.Rect(rect.x0,rect.y0,rect.x1,rect.y0+rect.height*.22)
                page.get_pixmap(matrix=fitz.Matrix(1.5,1.5),clip=clip,alpha=False).save(preview/f"page-{page_no:03d}-header.png")
                # Export full indexed page only after text verifies regulatory provenance.
                if flags["verified_gazette_text"]:
                    page.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False).save(preview/f"page-{page_no:03d}.png")
        meta["pdf_pages"]=len(doc)
    save(out/"annex-page-inspection.json",pages)
    save(out/"verified-gazette-pages.json",records)
    meta.update(inspected_pages=len(pages),verified_text_pages=len(records),
                pages_without_text=[x["pdf_page"] for x in pages if x["text_characters"]<50],
                pages_with_gazette_header=[x["pdf_page"] for x in pages if x["gazette_header"]],
                pages_with_transport_terms=[x["pdf_page"] for x in pages if x["transport_terms"]>=3],
                limitations="Unverified pages: metrics and selected header images only; no full court filing exported. Header images must be reviewed before expanding extraction or using OCR.")
    return meta

def official_url(url):
    p=urlparse(url)
    return p.scheme=="https" and p.hostname in {"amco.gov.co","www.amco.gov.co"} and p.username is None and p.password is None

def collect_index(url):
    from bs4 import BeautifulSoup
    raw,meta=fetch(url)
    soup=BeautifulSoup(raw,"html.parser")
    for tag in soup(["script","style","noscript","header","footer","nav"]):tag.decompose()
    main=soup.find("main") or soup.find(id="main") or soup
    links=[];seen=set()
    for a in main.select("a[href]"):
        target=urljoin(meta["url"],a["href"])
        label=normalized(a.get_text(" ",strip=True))
        title=normalized(a.get("title",""))
        parent=a.find_parent(["tr","li"]) or a.parent
        context=normalized(parent.get_text(" ",strip=True))[:600] if parent else ""
        if target in seen or not RELEVANT.search(" ".join([label,title,target,context])):continue
        if not official_url(target):continue
        seen.add(target);links.append({"url":target,"label":label,"title":title,"context":context})
    headings=[normalized(h.get_text(" ",strip=True)) for h in main.select("h1,h2,h3,h4,h5")]
    content=normalized(main.get_text(" ",strip=True))
    return {"meta":meta,"headings":headings,"links":links,"public_page_text":content[:40000]}

def priority(link):
    t=fold(" ".join([link["label"],link["title"],link["context"],link["url"]]))
    score=0
    if re.search(r"\b159\b",t):score+=20
    if re.search(r"TRANSPORTE\s+PUBLICO\s+COLECTIVO|ITINERARIO|FRECUENCIA|RUTAS",t):score+=12
    if re.search(r"202[56]",t):score+=3
    if re.search(r"2021|ABRIL",t):score+=2
    if re.search(r"\.PDF(?:$|\?)|/DESCARGAR",t):score+=2
    return score

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    reports={};links={}
    try:reports["gazette"]=inspect_annex(a.out)
    except Exception as exc:reports["gazette"]={"error":str(exc)[:300],"error_type":type(exc).__name__}
    print("TPC_ANNEX_INSPECTION",json.dumps(reports["gazette"],ensure_ascii=False),flush=True)
    for slug,url in INDEX_URLS.items():
        time.sleep(1)
        try:
            result=collect_index(url);save(a.out/(slug+".json"),result)
            for link in result["links"]:
                old=links.get(link["url"])
                if old is None or priority(link)>priority(old):links[link["url"]]=link
            reports[slug]={**result["meta"],"headings":result["headings"][:20],"relevant_links":len(result["links"])}
        except Exception as exc:reports[slug]={"error":str(exc)[:300],"error_type":type(exc).__name__,"url":url}
        print("TPC_AMCO_INDEX",slug,json.dumps(reports[slug],ensure_ascii=False),flush=True)
    ranked=sorted([dict(x,priority=priority(x)) for x in links.values()],key=lambda x:(-x["priority"],x["url"]))
    save(a.out/"official-document-candidates.json",ranked)
    print("TPC_OFFICIAL_CANDIDATES",json.dumps(ranked[:15],ensure_ascii=False),flush=True)
    save(a.out/"summary.json",reports)
if __name__=="__main__":main()
