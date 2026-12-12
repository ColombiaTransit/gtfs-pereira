"""Retrieve only existing OSM road geometry around unresolved D14 stops."""
import argparse,json,hashlib,math
from pathlib import Path
from private_overpass import query_overpass
from refine_busae_candidates import near_side
from review_busae_directions import original_ways
def main():
    p=argparse.ArgumentParser();p.add_argument("--directions",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    original=json.loads((a.directions/"d14-osm-original.json").read_text())["elements"][0]
    if original["id"]!=9833023:raise ValueError("Unexpected source relation")
    members={m["ref"] for m in original["members"] if m["type"]=="way"}
    sites={19157:(-75.674656,4.842449),19164:(-75.668525,4.837613)}
    q='[out:json][timeout:60];('+''.join(f'way["highway"](around:150,{lat},{lon});' for lon,lat in sites.values())+');out geom;'
    raw,data=query_overpass(q)
    (a.out/"original-local-ways.json").write_bytes(raw)
    results={}
    for sid,point in sites.items():
        ways=[]
        for w in data["elements"]:
            if w["type"]!="way" or len(w.get("geometry",[]))<2:continue
            coords=[(v["lon"],v["lat"]) for v in w["geometry"]]
            rep=near_side(point,coords)
            tags=w.get("tags",{})
            ways.append({"way_id":w["id"],"relation_member":w["id"] in members,"highway":tags.get("highway"),"name":tags.get("name"),"oneway":tags.get("oneway"),"access":tags.get("access"),"bus":tags.get("bus"),"psv":tags.get("psv"),**rep})
        results[str(sid)]=sorted(ways,key=lambda w:w["offset_m"])[:12]
    report={"sha256":hashlib.sha256(raw).hexdigest(),"nearest_existing_ways":results,"limitations":"Nearby roads are evidence only, not a detour or a reconstructed bus route.","attribution":"© OpenStreetMap contributors, ODbL"}
    (a.out/"local-review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("D14_LOCAL_ROADS",json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
