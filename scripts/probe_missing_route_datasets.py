"""Inspect the three missing bus-route datasets linked to official descriptions."""
import hashlib,json
from pathlib import Path
from urllib.parse import urlencode
from inventory_sources import retrieve
DATASETS={"ruta-13-primavera-asul":"uij8-aq6d","ruta-17-molivento":"ruy3-3k5r","ruta-28-la-virginia":"8qcg-har8"}
def main():
    out=Path("artifacts/missing-routes");out.mkdir(parents=True,exist_ok=True)
    reports=[]
    for slug,id in DATASETS.items():
        report={"slug":slug,"dataset_id":id}
        try:
            raw=retrieve(f"https://www.datos.gov.co/api/views/{id}.json")
            meta=json.loads(raw)
            if meta.get("id")!=id:raise ValueError("Unexpected dataset identity")
            cols=[{"name":c.get("name"),"field":c.get("fieldName"),"type":c.get("dataTypeName")} for c in meta.get("columns",[]) if not str(c.get("fieldName","")).startswith(":")]
            report.update(name=meta.get("name"),license=meta.get("licenseId"),columns=cols,view_type=meta.get("viewType"),metadata_sha256=hashlib.sha256(raw).hexdigest())
            (out/f"{slug}-metadata.json").write_bytes(raw)
            for label,url in [("geojson",f"https://www.datos.gov.co/resource/{id}.geojson?"+urlencode({"$limit":5000})),("json",f"https://www.datos.gov.co/resource/{id}.json?"+urlencode({"$limit":5000}))]:
                try:
                    data=retrieve(url)
                    obj=json.loads(data)
                    if isinstance(obj,dict) and obj.get("error"):raise ValueError("Dataset returned error")
                    if isinstance(obj,dict) and obj.get("type")=="FeatureCollection":
                        items=obj.get("features",[])
                        types={}
                        for feature in items:
                            typ=(feature.get("geometry") or {}).get("type","missing")
                            types[typ]=types.get(typ,0)+1
                        info={"features":len(items),"geometry_types":types,"sha256":hashlib.sha256(data).hexdigest()}
                    elif isinstance(obj,list):
                        info={"rows":len(obj),"keys":sorted({k for r in obj if isinstance(r,dict) for k in r}),"sha256":hashlib.sha256(data).hexdigest()}
                    else:raise ValueError("Unexpected dataset format")
                    report[label]=info
                    (out/f"{slug}.{label}").write_bytes(data)
                except Exception as e:report[label]={"error":str(e)}
        except Exception as e:report["error"]=str(e)
        reports.append(report)
        print("PEREIRA_MISSING_DATASET",json.dumps(report,ensure_ascii=False),flush=True)
    (out/"summary.json").write_text(json.dumps(reports,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
