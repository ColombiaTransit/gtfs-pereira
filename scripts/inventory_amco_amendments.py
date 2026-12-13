"""Inventory later official AMCO gazettes; identify TPC amendments without changing GTFS."""
import argparse,hashlib,json,re,time
from collections import deque
from pathlib import Path
from urllib.parse import urljoin,urlparse,parse_qs,urlencode,urlunsplit
from bs4 import BeautifulSoup
from research_tpc_sources import fetch,save,normalized
from recover_amco_documents import fold,official_url

INDEXES={
    "2021":"https://www.amco.gov.co/documentos/216/gacetas-metropolitanas-2021/",
    "2022":"https://www.amco.gov.co/documentos/266/gacetas-metropolitanas-2022/",
    "2023":"https://www.amco.gov.co/documentos/449/gacetas-metropolitanas-2023/",
    "2024":"https://www.amco.gov.co/documentos/499/gacetas-metropolitanas-2024/",
    "2025":"https://www.amco.gov.co/documentos/563/gacetas-metropolitanas-2025/",
    "2026":"https://www.amco.gov.co/documentos/838/gacetas-metropolitanas-2026/",
    "resolutions-2026":"https://www.amco.gov.co/publicaciones/440/resoluciones-2026/",
    "draft-159":"https://www.amco.gov.co/foros/ver/4/foro-borrador-de-resolucion/",
}
MAX_INDEX_PAGES=25
MAX_DOCUMENTS=30
EXCLUDE=re.compile(r"NOTIFICACION POR AVISO|DESVINCULACION|ALEGATOS|NOMBRAMIENTO|VACACIONES|CATASTRO|TAXI[S]?\b|TRANSPORTE PUBLICO INDIVIDUAL|CONTRAVENCION",re.I)
TPC=re.compile(r"TRANSPORTE.{0,65}COLECTIVO|SITP.?AMCO|FRECUENCIAS? DE DESPACHO|PLAN DE RODAMIENTO|ITINERARIO|REESTRUCTURACI[OÓ]N DE RUTAS|CONDICIONES DE OPERACI[OÓ]N|MODIFIC.{0,70}RUTAS?|RESOLUCI[OÓ]N.{0,20}\b159\b|RUTAS? DE TRANSPORTE",re.I)

def relevant(value):
    t=fold(value)
    return bool(TPC.search(t)) and not bool(EXCLUDE.search(t))

def doc_link(url):
    q=parse_qs(urlparse(url).query)
    return official_url(url) and (q.get("lFuncion",[""])[0].lower() in {"visorpdf","descargar"} or urlparse(url).path.lower().endswith(".pdf"))

def document_records(soup,base):
    records={}
    for a in soup.select("a[href]"):
        target=urljoin(base,a["href"])
        if not doc_link(target):continue
        label=normalized(a.get_text(" ",strip=True))
        context=label
        # Ascend only while there is one distinct document link. Include
        # sibling descriptions, but never assign an entire listing to a PDF.
        for parent in a.parents:
            if parent.name in ("body","html","main"):break
            urls={urljoin(base,x["href"]) for x in parent.select("a[href]") if doc_link(urljoin(base,x["href"]))}
            if len(urls)>1:break
            value=normalized(parent.get_text(" ",strip=True))
            if len(value)>3500:break
            if len(value)>len(context):context=value
        if not label and not context:continue
        records[target]={"url":target,"label":label,"context":context,"tpc_candidate":relevant(context)}
    return list(records.values())

def same_index(target,origin):
    return official_url(target) and urlparse(target).path.rstrip("/") == urlparse(origin).path.rstrip("/")

def pagination(soup,base,origin):
    result=[]
    for a in soup.select("a[href]"):
        url=urljoin(base,a["href"])
        label=normalized(a.get_text(" ",strip=True)).lower()
        title=normalized(a.get("title","")).lower()
        if same_index(url,origin) and url!=base and (label.isdigit() or "siguiente" in label+" "+title or "next" in label+" "+title or "última" in label+" "+title or a.get("rel")==["next"]):
            result.append(url)
    # Use the site's explicit GET form controls if a larger page size is advertised.
    for form in soup.select("form"):
        if form.get("method","get").lower()!="get":continue
        action=urljoin(base,form.get("action") or base)
        if not same_index(action,origin):continue
        params={}
        for el in form.select("input[name]"):
            if el.get("type","text").lower() in ("hidden","text","search"):
                params[el["name"]]=el.get("value","")
        for el in form.select("select[name]"):
            opt=el.find("option",selected=True) or el.find("option")
            if opt:params[el["name"]]=opt.get("value",opt.get_text(strip=True))
        for el in form.select("select[name]"):
            choices=el.find_all("option")
            opt=next((x for x in choices if re.search(r"\b100\b",x.get_text(" ",strip=True)) and "resultado" in fold(x.get_text(" ",strip=True)).lower()),None)
            if opt:
                q=parse_qs(urlparse(action).query)
                q.update(params);q[el["name"]]=opt.get("value",opt.get_text(strip=True))
                parsed=urlparse(action)
                result.append(urlunsplit((parsed.scheme,parsed.netloc,parsed.path,urlencode(q,doseq=True),"")))
    return list(dict.fromkeys(result))

def inventory(origin):
    todo=deque([origin]);seen=set();records={};pages=[];bodyhash=set()
    while todo and len(seen)<MAX_INDEX_PAGES:
        url=todo.popleft()
        if url in seen:continue
        seen.add(url)
        try:
            raw,meta=fetch(url)
            soup=BeautifulSoup(raw,"html.parser")
            main=soup.find("main") or soup
            docs=document_records(main,meta["url"])
            nav=pagination(soup,meta["url"],origin)
            fingerprint=hashlib.sha256(json.dumps(sorted(x["url"] for x in docs)).encode()).hexdigest()
            duplicate=fingerprint in bodyhash
            bodyhash.add(fingerprint)
            for x in docs:
                old=records.get(x["url"])
                if old is None or len(x["context"])>len(old["context"]):records[x["url"]]=x
            pages.append({"url":url,"document_count":len(docs),"duplicate_listing":duplicate,"pagination_links":nav,"sha256":meta["sha256"]})
            if not duplicate:todo.extend(x for x in nav if x not in seen and x not in todo)
        except Exception as exc:pages.append({"url":url,"error":str(exc)[:250]})
        time.sleep(.5)
    return {"index":origin,"pages":pages,"documents":list(records.values()),"unvisited_pagination":list(todo),"limitations":"Only explicit pagination links and advertised GET page-size controls followed. JS/POST pagination may require another pass; not proof of completeness."}

def get_pdf(candidate):
    url=candidate["url"]
    raw,meta=fetch(url)
    if raw.startswith(b"%PDF-"):return raw,meta
    soup=BeautifulSoup(raw,"html.parser")
    # Inspect the exact viewer response; do not fabricate hash transformations.
    links=[]
    for el in soup.select("a[href],iframe[src],embed[src],object[data]"):
        link=urljoin(meta["url"],el.get("href") or el.get("src") or el.get("data") or "")
        if official_url(link) and link!=url and (doc_link(link) or urlparse(link).path.lower().endswith(".pdf")):
            links.append(link)
    for link in list(dict.fromkeys(links))[:3]:
        try:
            data,info=fetch(link)
            if data.startswith(b"%PDF-"):return data,info
        except Exception:continue
    raise ValueError("Viewer does not expose a directly retrievable PDF in supported HTML links")

def main():
    import fitz
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    candidates={};reports={}
    for year,url in INDEXES.items():
        result=inventory(url)
        save(a.out/(year+"-index.json"),result)
        docs=result["documents"]
        for d in docs:
            if d["tpc_candidate"]:candidates[d["url"]]=dict(d,index=year)
        reports[year]={"index_pages":len(result["pages"]),"documents":len(docs),"tpc_candidates":sum(d["tpc_candidate"] for d in docs),"errors":sum("error" in p for p in result["pages"]),"unvisited_pagination":len(result["unvisited_pagination"])}
        print("AMCO_YEAR",year,json.dumps(reports[year],ensure_ascii=False),flush=True)
    ranked=sorted(candidates.values(),key=lambda d:("159" not in d["context"],d["index"],d["url"]))
    save(a.out/"tpc-amendment-candidates.json",ranked)
    downloads=[]
    for n,d in enumerate(ranked[:MAX_DOCUMENTS],1):
        try:
            raw,meta=get_pdf(d)
            with fitz.open(stream=raw,filetype="pdf") as doc:
                pages=[]
                for i,page in enumerate(doc):
                    t=page.get_text("text",sort=True)
                    if relevant(t):
                        pages.append({"pdf_page":i+1,"text":t,"explicit_159_reference":bool(re.search(r"RESOLUCION.{0,30}\b159\b",fold(t),re.S))})
                meta.update(pdf_pages=len(doc),matching_text_pages=len(pages),requires_visual_review=not pages)
            save(a.out/f"document-{n:03d}-text.json",pages)
            # Store only official public TPC candidates; original PDF review can
            # be done from the downloaded document, not inferred from headers.
            (a.out/f"document-{n:03d}.pdf").write_bytes(raw)
            row={**d,**meta,"artifact_filename":f"document-{n:03d}.pdf"}
        except Exception as exc:row={**d,"error":str(exc)[:250]}
        downloads.append(row);print("AMCO_TPC_DOCUMENT",json.dumps({k:v for k,v in row.items() if k!="context"},ensure_ascii=False),flush=True)
        time.sleep(.75)
    save(a.out/"download-results.json",downloads)
    save(a.out/"summary.json",{"indexes":reports,"candidate_count":len(ranked),"download_attempts":len(downloads),"pdf_downloads":sum("artifact_filename" in d for d in downloads),"unattempted":max(0,len(ranked)-MAX_DOCUMENTS),"limitations":"Candidate screening only; not a legal determination, no current route changes."})
if __name__=="__main__":main()
