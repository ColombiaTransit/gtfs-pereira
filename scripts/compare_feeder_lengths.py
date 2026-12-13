"""Cross-source length checks and original-geometry alternatives. No road reconstruction."""
import argparse,hashlib,json,math
from pathlib import Path
from review_busae_directions import ordered, slice_path, source_segments, original_ways
from audit_busae_patterns import geometry

UPIT_SHA="7f70bbc3b25a29b64afc3d416f1d6b0fad873cab8ca370f17e5e66ec7a8ca7fa"
UPIT={"C4":39,"C5":37,"C6":34,"C7":32,"C8":30,"C9":28,"C10":27,"C11":24,"C12":22,"C13":21,"C14":20,"C15":18,"C16":16,"C17":14,"C18":13,"C19":12,"C20":11,"C21":10,"C22":9,"C23":8,"C24":7,"C25":6,"C26":5,"C27":4,"D4":38,"D5":36,"D6":35,"D7":33,"D8":31,"D9":29,"D10":26,"D11":25,"D12":23,"D14":19,"D15":17,"D16":15}
OSM={"C28":9701232,"D13":9768298,"D17":9833169}
ORDERS={9275:[*range(1,41),42,41,*range(43,49)],9281:[*range(1,21),23],9299:[*range(1,12),13,14,15,16,12,*range(17,21)]}

def length(path):return source_segments(path)[1]
def compare(path,stops,tol=50):
    hits,failed=ordered(path,stops,tol)
    if not hits:return {"failed_sequence":failed},None
    return {"max_offset_m":round(max(x[0] for x in hits),2),"first_chainage_m":round(hits[0][1],2),"last_chainage_m":round(hits[-1][1],2),"between_stops_length_m":round(hits[-1][1]-hits[0][1],2)},slice_path(path,hits[0],hits[-1])

def main():
    p=argparse.ArgumentParser()
    for arg in ("busae","upit","osm","directions","refinement","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def read(path):return json.loads(path.read_text())
    raw=a.upit.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=UPIT_SHA:raise ValueError("UPIT checksum mismatch")
    up={r["attributes"]["objectid"]:r["geometry"]["paths"] for r in json.loads(raw)["features"]}
    osm={r["id"]:r for r in read(a.osm/"original-relations-geometry.json")["elements"]}
    originals={f["properties"]["journey_id"]:f["geometry"]["coordinates"] for f in read(a.directions/"direction-candidates.geojson")["features"]}
    corrected={f["properties"]["journey_id"]:f["geometry"]["coordinates"] for f in read(a.refinement/"candidates/candidate-shapes.geojson")["features"]}
    originals.update(corrected)
    report=[];features=[];length_flags=[]
    for r in read(a.busae/"feeder-report.json"):
        ref=r["ref"]
        if ref not in UPIT and ref not in OSM:continue
        if ref in UPIT:
            paths=up[UPIT[ref]]
            if len(paths)!=1:raise ValueError("Unexpected multipart UPIT route")
            loop=paths[0];source="UPIT"
        else:loop=original_ways(osm[OSM[ref]]);source="OSM"
        total=length(loop);jids=[j["journey_id"] for j in r["journeys"]]
        pair=sum(length(originals[j]) for j in jids if j in originals)
        ratio=pair/total
        row={"ref":ref,"reference_source":source,"reference_loop_m":round(total,1),"busae_pair_m":round(pair,1),"pair_complete":all(j in originals for j in jids),"pair_ratio":round(ratio,3),"length_review":ratio>1.3,"patterns":[]}
        if row["length_review"]:length_flags.append(ref)
        for j in r["journeys"]:
            jid=j["journey_id"]
            s=read(a.busae/f"{r['line_id']}-{jid}-stops.json")["data"]
            order=ORDERS.get(jid,list(range(1,len(s)+1)));stops=[s[i-1] for i in order]
            item={"journey_id":jid,"original_sequences":order,"alternatives":[]}
            for reverse,path in ((False,loop),(True,loop[::-1])):
                diag,clip=compare(path,stops)
                item["alternatives"].append({"source":source,"reversed_source_order":reverse,**diag})
                if clip and row["length_review"]:
                    features.append({"type":"Feature","properties":{"journey_id":jid,"ref":ref,"source":source,"reversed_source_order":reverse,"status":"length_review_candidate"},"geometry":{"type":"LineString","coordinates":clip}})
            if ref=="C24":
                fmt,paths=geometry(read(a.busae/"5648-9281-shape.json")["data"])
                if fmt!="geojson" or len(paths)!=1:raise ValueError("Expected C24 original source loop")
                diag,clip=compare(paths[0],stops)
                if clip is None:raise ValueError("C24 source loop does not fit")
                item["c24_preferred_candidate"]=diag
                features.append({"type":"Feature","properties":{"journey_id":jid,"ref":ref,"source":"Busae 9281 original GeoJSON loop","status":"preferred_review_candidate"},"geometry":{"type":"LineString","coordinates":clip}})
            if jid==9307:
                # Official return description mentions Los Reyes and Calle 45. Keep both stops,
                # retain original relation path as a flagged candidate, do not add a detour.
                rel=read(a.directions/"d14-osm-original.json")["elements"][0]
                if rel["id"]!=9833023:raise ValueError("Wrong D14 source")
                diag,clip=compare(original_ways(rel),stops,100)
                if clip is None:raise ValueError("D14 diagnostic did not fit")
                item["d14_exception_candidate"]=diag
                features.append({"type":"Feature","properties":{"journey_id":jid,"ref":ref,"source":"OSM 9833023","status":"unresolved_stop_offsets_over_50m"},"geometry":{"type":"LineString","coordinates":clip}})
            row["patterns"].append(item)
        report.append(row)
        print("BUSAE_LENGTH_REVIEW",json.dumps(row,ensure_ascii=False),flush=True)
    assert len(report)==39
    summary={"baseline_routes":len(report),"pair_length_flags":length_flags,"threshold_ratio":1.3,"unresolved_d14":True,"c24_both_directions_source_loop":True,"limitations":"Heuristic comparison only; older loop may differ from actual service. No automatic replacement, new roads, stop moves, or GTFS generation. Alternatives retain source vertices between projected end stops."}
    for n,obj in (("report.json",report),("summary.json",summary),("source-alternatives.geojson",{"type":"FeatureCollection","features":features})):
        (a.out/n).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    print("BUSAE_LENGTH_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
