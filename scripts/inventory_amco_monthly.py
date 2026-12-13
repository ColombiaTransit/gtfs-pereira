"""Follow actual annual-to-month AMCO gazette category links.

Read public document indexes only, retain all metadata (including ambiguous
gazettes) and download targeted TPC candidates. Never infer absence of an act
from a generic title or an incomplete category tree.
"""
import argparse,hashlib,json,re,time
from collections import defaultdict,deque
from pathlib import Path
from urllib.parse import urljoin,urlparse
from bs4 import BeautifulSoup
from research_tpc_sources import fetch,save,normalized
from recover_amco_documents import fold,official_url
from inventory_amco_amendments import INDEXES,doc_link,relevant,pagination,get_pdf

MONTHS={"ENERO":1,"FEBRERO":2,"MARZO":3,"ABRIL":4,"MAYO":5,"JUNIO":6,"JULIO":7,"AGOSTO":8,"SEPTIEMBRE":9,"SETIEMBRE":9,"OCTUBRE":10,"NOVIEMBRE":11,"DICIEMBRE":12}
MAX_PAGES_PER_YEAR=180
MAX_PDF_DOWNLOADS=20

def category_links(soup,base):
    result={}
    for a in soup.select("a[href]"):
        target=urljoin(base,a["href"])
        if not official_url(target) or not re.match(r"^/documentos/\d+(?:/|$)",urlparse(target).path):continue
        label=fold(normalized(a.get_text(" ",strip=True)+" "+a.get("title","")))
        if target.rstrip("/")==base.split("?")[0].rstrip("/"):continue
        result[target]={"url":target,"label":label}
    return list(result.values())

def month_links(soup,base,year):
    result=[]
    for child in category_links(soup,base):
        label=child["label"]
        slug=fold(urlparse(child["url"]).path.replace("-"," "))
        evidence=label+" "+slug
        explicit_years={int(x) for x in re.findall(r"\b20\d{2}\b",evidence)}
        if explicit_years and explicit_years!={year}:continue
        hits={number for month,number in MONTHS.items() if re.search(r"\b"+month+r"\b",evidence)}
        if len(hits)!=1:continue
        # A month-only link is accepted within the current annual category.
        # Explicit mismatching years are rejected; retain provenance for review.
        result.append({**child,"month":next(iter(hits)),"year_evidence":"explicit" if explicit_years else "parent_annual_category"})
    return result

def deduplicate_documents(records):
    by_name=defaultdict(list)
    for row in records:by_name[fold(row["name"])].append(row)
    result=[]
    for group in by_name.values():
        complete=[r for r in group if r["metadata_complete"]]
        incomplete=[r for r in group if not r["metadata_complete"]]
        if len(complete)==1:
            row=dict(complete[0])
            for key in ("urls","months","index_urls"):
                row[key]=list(dict.fromkeys(v for r in group for v in r.get(key,[])))
            result.append(row)
        else:
            # Distinct descriptions with an identical filename remain separate.
            result.extend(complete+incomplete)
    return result

def extract_records(soup,base):
    # The portal uses separate viewer and download anchors in a document card.
    # Group them before deduplicating, rather than treating rotating hashes as
    # stable document IDs. Prefer a card-local Nombre/Descripcion field.
    result={}
    for a in soup.select("a[href]"):
        target=urljoin(base,a["href"])
        if not doc_link(target):continue
        label=normalized(a.get_text(" ",strip=True))
        title=normalized(a.get("title",""))
        best=None
        for parent in a.parents:
            if parent.name in ("html","body","main","nav","footer","header"):break
            content=normalized(parent.get_text(" ",strip=True))
            if len(content)>8000:break
            if re.search(r"\bLISTADO DE DOCUMENTOS\b|\bLISTADO DE SUBCATEGORIAS\b|\bRESULTADOS POR PAGINA\b",fold(content)):break
            # A single record can expose both view and download URLs.
            anchors=[(urljoin(base,x["href"]),normalized(x.get_text(" ",strip=True))) for x in parent.select("a[href]") if doc_link(urljoin(base,x["href"]))]
            names={t for _,t in anchors if re.search(r"\.pdf\b",t,re.I)}
            if len(names)>1:break
            if len(anchors)>4:break
            if re.search(r"\bNOMBRE\b",fold(content)) and re.search(r"\bDESCRIPCION\b",fold(content)):
                best=(content,anchors)
                break
        if best:
            context,anchors=best
            m=re.search(r"\bNombre\s+(.+?)\s+Descripci[oó]n\s*(.*?)(?:\s+Categor[ií]a\b|\s+Tipo de documento\b|\s+Descargas\b|$)",context,re.I)
            name,desc=(m.group(1).strip(),m.group(2).strip()) if m else (label or title,context)
        else:
            name,desc=label or title,""
            anchors=[(target,label)]
            context=label
        if not name or fold(name) in {"DESCARGAR","VER","PDF","AYUDA"}:continue
        key=fold(name)+"|"+fold(desc)
        entry=result.setdefault(key,{"name":name,"description":desc,"urls":[],"context":context,"metadata_complete":bool(desc),"tpc_candidate":relevant(name+" "+desc)})
        for u,_ in anchors:
            if u not in entry["urls"]:entry["urls"].append(u)
    return list(result.values())

def crawl_year(year):
    root=INDEXES[str(year)]
    queue=deque([(root,root,None)])
    seen=set();categories={};docs={};pages=[];errors=[]
    while queue and len(seen)<MAX_PAGES_PER_YEAR:
        url,category,month=queue.popleft()
        if url in seen:continue
        seen.add(url)
        try:
            raw,meta=fetch(url);soup=BeautifulSoup(raw,"html.parser")
            main=soup.find("main") or soup
            children=month_links(soup,meta["url"],year)
            for child in children:
                if child["url"] not in categories:
                    categories[child["url"]]=child
                    queue.append((child["url"],child["url"],child["month"]))
            page_docs=extract_records(main,meta["url"])
            for d in page_docs:
                key=fold(d["name"])+"|"+fold(d["description"])
                if key not in docs:docs[key]={**d,"months":[],"index_urls":[]}
                item=docs[key]
                item["urls"]=list(dict.fromkeys(item["urls"]+d["urls"]))
                item["index_urls"]=list(dict.fromkeys(item["index_urls"]+[url]))
                if month is not None and month not in item["months"]:item["months"].append(month)
            nav=pagination(soup,meta["url"],category)
            # Even an empty listing may expose a different monthly category.
            for next_url in nav:
                if next_url not in seen and not any(x[0]==next_url for x in queue):queue.append((next_url,category,month))
            pages.append({"url":url,"month":month,"documents":len(page_docs),"month_links":len(children),"pagination_links":nav,"category_link_evidence":category_links(soup,meta["url"]),"sha256":meta["sha256"]})
        except Exception as exc:
            errors.append({"url":url,"month":month,"error":str(exc)[:300]})
        time.sleep(.4)
    present={c["month"] for c in categories.values()}
    return {"year":year,"root":root,"categories":list(categories.values()),"months_found":sorted(present),"months_missing":sorted(set(range(1,13))-present),"pages":pages,"errors":errors,"documents":deduplicate_documents(list(docs.values())),"unvisited_pages":[x[0] for x in queue],"limitations":"Only actual monthly category and pagination links followed; vague descriptions and incomplete metadata retained, not negative evidence."}

def choose_url(record):
    # Exact URLs emitted by the portal only; prefer direct download.
    return sorted(record["urls"],key=lambda u:("lFuncion=descargar" not in u,u))[0]

def main():
    import fitz
    p=argparse.ArgumentParser()
    p.add_argument("--year",type=int,required=True,choices=range(2021,2027))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    report=crawl_year(a.year);save(a.out/"inventory.json",report)
    docs=report["documents"]
    selected=sorted([d for d in docs if d["tpc_candidate"]],key=lambda d:("159" not in d["context"],d["name"]))
    save(a.out/"candidate-documents.json",selected)
    summary={"year":a.year,"months_found":report["months_found"],"months_missing":report["months_missing"],"index_pages":len(report["pages"]),"errors":len(report["errors"]),"unique_documents":len(docs),"metadata_missing":sum(not d["metadata_complete"] for d in docs),"tpc_candidates":len(selected),"unvisited_pages":len(report["unvisited_pages"])}
    print("AMCO_MONTHLY_INVENTORY",json.dumps(summary,ensure_ascii=False),flush=True)
    downloads=[]
    for i,d in enumerate(selected[:MAX_PDF_DOWNLOADS],1):
        try:
            raw,meta=get_pdf({"url":choose_url(d)})
            with fitz.open(stream=raw,filetype="pdf") as doc:
                matches=[]
                text_pages=0
                for n,page in enumerate(doc,1):
                    t=page.get_text("text",sort=True)
                    if len(t.strip())>=100:text_pages+=1
                    if relevant(t):
                        matches.append({"pdf_page":n,"text":t,"explicit_159_reference":bool(re.search(r"RESOLUCION.{0,30}\b159\b",fold(t),re.S))})
                meta.update(pdf_pages=len(doc),text_pages=text_pages,matching_text_pages=len(matches),requires_visual_review=not matches)
            filename=f"candidate-{i:03d}.pdf";(a.out/filename).write_bytes(raw)
            save(a.out/f"candidate-{i:03d}-text.json",matches)
            result={**d,**meta,"artifact_filename":filename}
        except Exception as exc:result={**d,"error":str(exc)[:300]}
        downloads.append(result)
        print("AMCO_MONTHLY_CANDIDATE",json.dumps({k:v for k,v in result.items() if k not in ("context","description","index_urls","urls")},ensure_ascii=False),flush=True)
        time.sleep(.5)
    save(a.out/"download-results.json",downloads)
    summary.update(pdf_downloads=sum("artifact_filename" in d for d in downloads),unattempted_candidates=max(0,len(selected)-MAX_PDF_DOWNLOADS))
    save(a.out/"summary.json",summary)
if __name__=="__main__":main()
