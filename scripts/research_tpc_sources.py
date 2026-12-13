"""Recover public TPC regulatory pages and operator route evidence, without generating GTFS."""
import argparse,hashlib,json,re
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlparse,urljoin

GAZETTE="https://publicacionesprocesales.ramajudicial.gov.co/c/document_library/get_file?groupId=6098902&uuid=ce099ffd-4b49-502e-10df-6075251a5b72"
SITES={
    "amco":"https://www.amco.gov.co/",
    "urbanos-pereira":"https://cooperativaurbanospereira.com/",
    "lineas-pereiranas":"https://atransec.com/lipsa-servicios/",
    "san-fernando":"https://www.coopsanfernando.coop/es/quienes-somos-PG9",
    "megabus-tpc":"https://sites.google.com/megabus.gov.co/siamegabus/operadores-tpc",
}
MAX_BYTES=60*1024*1024
class BoundedRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        a,b=urlparse(req.full_url),urlparse(newurl)
        if b.scheme!="https" or b.hostname not in {a.hostname,("www."+a.hostname) if not a.hostname.startswith("www.") else a.hostname[4:]}:
            raise ValueError("Unexpected cross-site redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url):
    req=Request(url,headers={"User-Agent":"ColombiaTransit public transport research/1.0","Accept":"*/*"})
    with build_opener(BoundedRedirect()).open(req,timeout=45) as r:
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("Response exceeds size limit")
        return raw,{"status":r.status,"content_type":r.headers.get("Content-Type",""),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"url":r.geturl()}
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def normalized(s):return re.sub(r"\s+"," ",s).strip()
def is_gazette_page(text):
    t=normalized(text).upper()
    return ("GACETA METROPOLITANA" in t and ("ABRIL DE 2021" in t or "ABR 2021" in t or "ABR. 2021" in t) and ("CENTRO OCCIDENTE" in t or "CENTRO-OCCIDENTE" in t))
def route_refs(text):
    return re.findall(r"\bRUTA\s*(?:N[ÚU]M(?:ERO)?\.?|N\s*[°ºoO.]?|[°º])?\s*(\d{1,3}\s*[A-Z]?)\b",text,re.I)
def gazette(out):
    import fitz
    raw,meta=fetch(GAZETTE)
    if not raw.startswith(b"%PDF-"):raise ValueError("Not a PDF")
    # The legal annex is embedded in a court filing. Read only the indexed
    # gazette page range; never export the court filing, personal details or attachments.
    records=[]
    with fitz.open(stream=raw,filetype="pdf") as doc:
        for i in range(29,min(96,len(doc))):
            text=doc[i].get_text("text")
            if not is_gazette_page(text):continue
            records.append({"pdf_page":i+1,"text":text,"route_ref_mentions":route_refs(text)})
        meta["pdf_pages"]=len(doc)
    meta.update(gazette_pages=len(records),page_numbers=[p["pdf_page"] for p in records],
                route_ref_mentions=sorted({normalized(ref).upper() for p in records for ref in p["route_ref_mentions"]}),
                limitations="Only pages verified by gazette header/date retained. Scans with no extractable text are not inferred. Mentions include cross-references; not a verified route register.")
    save(out/"gazette-pages.json",records)
    return meta
def website(slug,url,out):
    from bs4 import BeautifulSoup
    raw,meta=fetch(url)
    soup=BeautifulSoup(raw,"html.parser")
    for tag in soup(["script","style","noscript"]):tag.decompose()
    base=meta["url"]
    links=[]
    for a in soup.select("a[href]"):
        target=urljoin(base,a["href"])
        label=normalized(a.get_text(" ",strip=True))
        if urlparse(target).scheme not in ("http","https"):continue
        if re.search(r"ruta|recorrido|gaceta|resolu|transporte|movilidad|normativ|\.pdf|\.kml|\.kmz",label+" "+target,re.I):
            links.append({"label":label,"url":target})
    headings=[]
    for h in soup.select("h1,h2,h3,h4,h5,h6"):
        name=normalized(h.get_text(" ",strip=True))
        if not re.search(r"\brutas?\b|\bfrecuencia\b|\bhorario\b",name,re.I):continue
        siblings=[]
        for e in h.next_siblings:
            if getattr(e,"name",None) in ("h1","h2","h3","h4","h5","h6"):break
            if getattr(e,"get_text",None):siblings.append(normalized(e.get_text(" ",strip=True)))
            if sum(map(len,siblings))>3000:break
        headings.append({"heading":name,"following_text":" ".join(siblings)[:3000]})
    # Limit retained evidence to public route-related headings and links, not entire sites.
    save(out/(slug+"-route-evidence.json"),{"headings":headings,"links":links})
    return {**meta,"route_headings":len(headings),"relevant_links":len(links)}
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    results={}
    for slug,url in [("gazette",GAZETTE),*SITES.items()]:
        try:results[slug]=gazette(a.out) if slug=="gazette" else website(slug,url,a.out)
        except Exception as exc:results[slug]={"url":url,"error_type":type(exc).__name__,"error":str(exc)[:300]}
        print("TPC_SOURCE",slug,json.dumps(results[slug],ensure_ascii=False),flush=True)
    save(a.out/"summary.json",results)
if __name__=="__main__":main()
