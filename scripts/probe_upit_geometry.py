"""Probe the exact ArcGIS REST form supplied by the maintainer.
Native geometries remain unmodified; WGS84 is separately requested.
"""
import argparse,hashlib,json,math
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from inventory_sources import GIS,UA

FORM="where=1%3D1&text=&objectIds=&time=&timeRelation=esriTimeRelationOverlaps&geometry=&geometryType=esriGeometryEnvelope&inSR=&spatialRel=esriSpatialRelIntersects&distance=&units=esriSRUnit_Foot&relationParam=&outFields=&returnGeometry=true&returnTrueCurves=false&maxAllowableOffset=&geometryPrecision=&outSR=&havingClause=&returnIdsOnly=false&returnCountOnly=false&orderByFields=&groupByFieldsForStatistics=&outStatistics=&returnZ=false&returnM=false&gdbVersion=&historicMoment=&returnDistinctValues=false&resultOffset=&resultRecordCount=&returnExtentOnly=false&sqlFormat=none&datumTransformation=&parameterValues=&rangeValues=&quantizationParameters=&uniqueIds=&returnUniqueIdsOnly=false&featureEncoding=esriDefault&f=pjson"
LIMIT=30_000_000

def get(url):
    with urlopen(Request(url,headers={"User-Agent":UA,"Accept":"application/json"}),timeout=60) as r:
        raw=r.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError("Oversized response")
    data=json.loads(raw)
    if "error" in data:raise ValueError("ArcGIS error: "+str(data["error"].get("code")))
    if "features" not in data:raise ValueError("No features array")
    return raw,data

def point_ok(p):
    return isinstance(p,(list,tuple)) and len(p)>=2 and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in p[:2])

def inspect(data,layer):
    feats=data["features"]
    if not isinstance(feats,list):raise ValueError("Invalid features")
    sr=data.get("spatialReference") or {}
    wkid=sr.get("latestWkid",sr.get("wkid"))
    counts=Counter();coords=[];names=[];types=Counter();ids=[]
    for f in feats:
        a={str(k).lower():v for k,v in (f.get("attributes") or {}).items()}
        if a.get("objectid") is not None:ids.append(a["objectid"])
        if a.get("name"):names.append(str(a["name"]))
        if a.get("tipo") is not None:types[str(a["tipo"])]+=1
        g=f.get("geometry") or {}
        if layer==73:
            paths=g.get("paths")
            if not isinstance(paths,list) or not paths or any(not isinstance(p,list) or len(p)<2 or not all(point_ok(x) for x in p) for p in paths):
                counts["invalid_geometry"]+=1;continue
            counts["multipart" if len(paths)>1 else "singlepart"]+=1
            coords.extend(x[:2] for p in paths for x in p)
        else:
            p=[g.get("x"),g.get("y")]
            if not point_ok(p):counts["invalid_geometry"]+=1;continue
            coords.append(p);counts["point"]+=1
    bbox=[min(p[0] for p in coords),min(p[1] for p in coords),max(p[0] for p in coords),max(p[1] for p in coords)] if coords else None
    local=bool(wkid==4326 and bbox and -76.5<=bbox[0]<=bbox[2]<=-74.5 and 3<=bbox[1]<=bbox[3]<=6)
    return {"layer":layer,"feature_count":len(feats),"geometry_counts":dict(counts),"spatial_reference":sr,"bbox":bbox,"wgs84_local":local,"named_features":len(names),"unique_names":len(set(names)),"type_counts":dict(types),"features_with_ids":len(ids),"duplicate_ids":len(ids)-len(set(ids)),"transfer_limit":data.get("exceededTransferLimit",False)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--layer",type=int,choices=(72,73),required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    base=f"{GIS}/{a.layer}/query"
    modes={"provided_query":FORM,"wgs84_attributes":urlencode({"where":"1=1","outFields":"*","returnGeometry":"true","outSR":"4326","f":"pjson"})}
    reports=[]
    for mode,query in modes.items():
        try:
            raw,data=get(base+"?"+query)
            summary=inspect(data,a.layer)
            summary.update(mode=mode,sha256=hashlib.sha256(raw).hexdigest())
            # Retain exact response, not a purported GTFS geometry.
            (a.out/f"{mode}.json").write_bytes(raw)
        except Exception as e:
            summary={"layer":a.layer,"mode":mode,"error":str(e)}
        reports.append(summary)
        print("PEREIRA_UPIT",json.dumps(summary,ensure_ascii=False),flush=True)
    (a.out/"summary.json").write_text(json.dumps({"results":reports,"limitations":"Source geometry only. Transfer completeness, route identity, direction, current service and reuse require separate review."},indent=2))
    if all("error" in x for x in reports):print("UPIT unavailable from runner; no geometry recovered.",flush=True)
if __name__=="__main__":main()
