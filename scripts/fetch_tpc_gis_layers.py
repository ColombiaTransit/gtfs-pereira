"""Recover exact public ArcGIS route/stop service layers found in catalog discovery."""
import argparse,hashlib,json,time
from pathlib import Path
from urllib.parse import urlencode,quote
import requests

SERVICES={
    "municipal-sitp":("75dd9afade3d4997a3cc88ab85ef66fa","https://services3.arcgis.com/Zdpg0E6lri7EggIc/arcgis/rest/services/Sistema_Integrado_de_Transporte_P%C3%BAblico/FeatureServer"),
    "amco-stops-updated":("b70775b69e104bf985c88a46ae0f9df4","https://services5.arcgis.com/l23kE3b7uPnZIuaB/arcgis/rest/services/Paraderos_AMCO_2021_Actualizado/FeatureServer"),
    "amco-stops-original":("5c43c685530c48de83c691168410d8bc","https://services5.arcgis.com/l23kE3b7uPnZIuaB/arcgis/rest/services/Paraderos_AMCO_2021/FeatureServer"),
}
LIMIT=10000

def save(path,data):
    raw=json.dumps(data,ensure_ascii=False,indent=2).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()

def get(url,params):
    r=requests.get(url,params=params,timeout=(15,60),headers={"User-Agent":"ColombiaTransit research (public GIS metadata and transport features)","Accept":"application/json"},allow_redirects=False)
    if r.status_code!=200:raise ValueError(f"HTTP {r.status_code}")
    d=r.json()
    if "error" in d:raise ValueError(str(d["error"])[:300])
    return d

def batch_ids(ids,size):
    if size<1:raise ValueError("Invalid batch size")
    return [ids[i:i+size] for i in range(0,len(ids),size)]

def retrieve_layer(base,layer,folder):
    ident=int(layer["id"])
    url=f"{base}/{ident}"
    meta=get(url,{"f":"json"})
    save(folder/f"layer-{ident}-metadata.json",meta)
    info={"id":ident,"name":meta.get("name"),"geometry_type":meta.get("geometryType"),"fields":[f.get("name") for f in meta.get("fields",[])]}
    if meta.get("geometryType") not in {"esriGeometryPoint","esriGeometryPolyline","esriGeometryMultipoint","esriGeometryPolygon"}:
        return {**info,"status":"not_spatial_layer"}
    count=get(url+"/query",{"f":"json","where":"1=1","returnCountOnly":"true"})["count"]
    info["count"]=count
    if count>LIMIT:return {**info,"status":"count_exceeds_safety_limit"}
    iddata=get(url+"/query",{"f":"json","where":"1=1","returnIdsOnly":"true"})
    ids=sorted(iddata.get("objectIds") or [])
    if len(ids)!=count or len(set(ids))!=count:raise ValueError("Count/ID query mismatch")
    oid=iddata.get("objectIdFieldName") or meta.get("objectIdField")
    if not oid:raise ValueError("No source object ID field")
    rows=[];sr=None
    # Retain transport features as returned, without photos/attachments or
    # editor identity fields. Never treat catalog item owner as agency.
    excluded={meta.get("editFieldsInfo",{}).get(k) for k in ("creatorField","editorField")}
    fields=[f["name"] for f in meta.get("fields",[]) if f["name"] not in excluded and f.get("type") not in ("esriFieldTypeBlob","esriFieldTypeRaster")]
    if oid not in fields:fields.append(oid)
    size=min(200,int(meta.get("maxRecordCount") or 200))
    for batch in batch_ids(ids,size):
        d=get(url+"/query",{"f":"json","objectIds":",".join(map(str,batch)),"outFields":",".join(fields),"returnGeometry":"true","outSR":"4326"})
        if d.get("exceededTransferLimit"):raise ValueError("Server truncated requested batch")
        features=d.get("features",[])
        if {f["attributes"][oid] for f in features}!=set(batch) or len(features)!=len(batch):raise ValueError("Feature ID mismatch")
        if sr is None:sr=d.get("spatialReference")
        elif sr!=d.get("spatialReference"):raise ValueError("Inconsistent output coordinate system")
        rows.extend(features)
        time.sleep(.25)
    wkid=(sr or {}).get("latestWkid",(sr or {}).get("wkid"))
    if rows and wkid!=4326:raise ValueError(f"Unexpected output spatial reference {sr}")
    filename=f"layer-{ident}-features.json"
    digest=save(folder/filename,{"objectIdFieldName":oid,"spatialReference":sr,"geometryType":meta["geometryType"],"features":rows})
    return {**info,"status":"retrieved","sha256":digest,"file":filename,"with_geometry":sum(bool(r.get("geometry")) for r in rows),"object_id_field":oid}

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    results={}
    for name,(itemid,base) in SERVICES.items():
        folder=a.out/name;folder.mkdir(exist_ok=True)
        report={"item_id":itemid,"url":base,"layers":[]}
        try:
            item=get("https://www.arcgis.com/sharing/rest/content/items/"+itemid,{"f":"json"})
            save(folder/"item-metadata.json",item)
            report["title"]=item.get("title");report["licenseInfo"]=item.get("licenseInfo")
            service=get(base,{"f":"json"})
            save(folder/"service-metadata.json",service)
            for layer in service.get("layers",[]):
                try:report["layers"].append(retrieve_layer(base,layer,folder))
                except Exception as exc:report["layers"].append({"id":layer["id"],"name":layer.get("name"),"error":str(exc)[:300]})
        except Exception as exc:report["error"]=str(exc)[:300]
        results[name]=report
        print("TPC_GIS_LAYER_REVIEW",json.dumps(report,ensure_ascii=False),flush=True)
    save(a.out/"summary.json",results)
if __name__=="__main__":main()
