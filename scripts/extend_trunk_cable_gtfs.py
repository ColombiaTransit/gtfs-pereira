"""Extend validated feeder research feed with all four nominal trunk/cable routes.

Offline sources only, preserve all feeder rows and identifiers. Not a current
operational timetable; T2 restoration unverified.
"""
import argparse,csv,hashlib,io,json,math,zipfile
from collections import defaultdict
from pathlib import Path
from build_feeder_gtfs import clock,route_id,service_id,DAYS,source_segments
from collect_busae_feeders import xy
from review_busae_directions import ordered
from feeder_display_names import display_name

TRUNKS={
    9525051:("T1",7967,0,"Dosquebradas"),
    9586609:("T1",7967,1,"Cuba"),
    9589157:("T2",7966,0,"Dosquebradas"),
    9589156:("T2",7966,1,"Cuba"),
    9527764:("T3",7965,0,"Centro - Cuba"),
}
ROUTES={
    7967:("T1","Cuba - Avenida 30 de Agosto - Dosquebradas",3),
    7966:("T2","Cuba - Centro - Dosquebradas",3),
    7965:("T3","Cuba - Centro - Cuba",3),
    7964:("MG","Megacable",6),
}
TRUNK_INTERVALS={"T1":(8,18),"T2":(8,16),"T3":(10,15)}
CABLE_WAY=661036179
CABLE_STATIONS=((909873373,"Parque Olaya Herrera"),(909873374,"Terminal de Transportes"),(909873375,"UTP"),(909873378,"Las Brisas"))
CABLE_TRAVEL_SECONDS=1200
CABLE_HEADWAY_SECONDS=90
TRUNK_SPEED_KMH=20
VERSION="research-20261213-v4-nominal"
SHA_RELATIONS="e4e0c541ffd0d7d6f8ea86e7461176d513082a38a1e822605402fc714a60580a"
SHA_STOPS="6720cccbfdcf6515abc7abfc46a6181a0f02a6ab7770eb813b3c1ec42c88b6be"
SHA_CABLE="852c074c1a2aa3e0894e39c6a057a5f3d0735945de7eba0197c0e00dcfb44e46"

def pinned(path,digest):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError(f"Source digest changed: {path.name}")
    return json.loads(raw)

def osm_stop_id(osm_id):
    kind,num=osm_id.split("/")
    if kind not in ("node","way","relation") or not num.isdigit():raise ValueError("Invalid OSM identity")
    return "osm:"+kind+":"+num

def pattern_id(kind,ident,direction=None):
    if kind=="relation" and direction is None:return "osm:relation:"+str(ident)
    if kind=="gondola" and direction in (0,1):return f"osm:gondola:{ident}:{direction}"
    raise ValueError("Unknown pattern identity")

def stitch(rel):
    """Orient existing ordered road members; retain both endpoints of small gaps."""
    roles={"stop","stop_entry_only","stop_exit_only","platform","platform_entry_only","platform_exit_only"}
    ways=[[(p["lon"],p["lat"]) for p in m["geometry"]] for m in rel["members"] if m["type"]=="way" and m.get("role","") not in roles]
    if not ways or any(len(w)<2 for w in ways):raise ValueError("Missing original way geometry")
    states=[(0.,[ways[0]]),(0.,[ways[0][::-1]])]
    for w in ways[1:]:
        states=[min(((cost+math.dist(xy(path[-1][-1]),xy(v[0])),path+[v]) for cost,path in states),key=lambda x:x[0]) for v in (w,w[::-1])]
    total,parts=min(states,key=lambda x:x[0])
    gaps=[math.dist(xy(a[-1]),xy(b[0])) for a,b in zip(parts,parts[1:])]
    if total>10 or any(g>10 for g in gaps):raise ValueError("OSM member gaps exceed reviewed tolerance")
    path=[]
    for part in parts:
        for pt in part:
            if not path or pt!=path[-1]:path.append(pt)
    return path,round(total,3)

def blocks(ref,day):
    if ref=="MG":
        start,end={"weekday":(300,1350),"saturday":(300,1260),"sunday_holiday":(360,1200)}[day]
        return [(start,end,CABLE_HEADWAY_SECONDS)]
    start=330 if day=="sunday_holiday" else 300
    peak,off=TRUNK_INTERVALS[ref]
    if day!="weekday":return [(start,1320,off*60)]
    return [(300,510,peak*60),(510,930,off*60),(930,1200,peak*60),(1200,1320,off*60)]

def projection(path,stops,tolerance,travel_seconds=None):
    hits,failed=ordered(path,stops,tolerance)
    if hits is None:raise ValueError(f"Non-monotone stop projection at {failed}")
    distances=[round(h[1],3) for h in hits]
    if any(b<=a for a,b in zip(distances,distances[1:])):raise ValueError("Non-increasing stop chainage")
    span=distances[-1]-distances[0]
    duration=travel_seconds if travel_seconds is not None else round(span*3.6/TRUNK_SPEED_KMH)
    times=[round((d-distances[0])/span*duration) for d in distances]
    if any(b<=a for a,b in zip(times,times[1:])):raise ValueError("Non-increasing template times")
    return distances,times,round(max(h[0] for h in hits),2)

def load_static(path):
    with zipfile.ZipFile(path) as z:
        return {name:list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig")))) for name in z.namelist()}

def csv_bytes(rows):
    fields=list(dict.fromkeys(k for row in rows for k in row))
    f=io.StringIO(newline="")
    writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)
    return f.getvalue().encode("utf-8")

def build(feeder,trunks,cable,out):
    from shapely.geometry import Polygon
    out.mkdir(parents=True,exist_ok=True)
    tables=load_static(feeder/"pereira-feeders-research.zip")
    before={n:[dict(r) for r in rows] for n,rows in tables.items()}
    mapping=json.loads((feeder/"rt-identity-map.json").read_text())
    old_patterns=json.loads(json.dumps(mapping["patterns"]))
    mapping["feed_version"]=VERSION
    mapping["schema_version"]=2
    mapping["other_source_patterns"]=[]
    mapping["route_alias_policy"]="Busae line IDs are confirmed for all 43 routes. Trunk/cable trip and stop source IDs are OSM; future Busae journey/stop aliases require explicit evidence and do not replace static IDs."
    relations={r["id"]:r for r in pinned(trunks/"original-relations-geometry.json",SHA_RELATIONS)["elements"]}
    stop_rows=pinned(trunks/"trunk-stop-pattern-candidates.json",SHA_STOPS)
    cable_elements={r["id"]:r for r in pinned(cable/"overpass/raw.json",SHA_CABLE)["elements"]}
    stop_ids={r["stop_id"]:r for r in tables["stops.txt"]}
    diagnostics=[]
    for lid,(ref,name,kind) in ROUTES.items():
        tables["routes.txt"].append({"route_id":route_id(lid),"agency_id":"megabus","route_short_name":ref,"route_long_name":name,"route_type":str(kind)})
    def add_pattern(lid,ref,pid,direction,headsign,path,stops,source_rows,travel_seconds=None,gap=0):
        distances,times,offset=projection(path,stops,30 if ref=="MG" else 20,travel_seconds)
        shape_id=pid+":shape"
        segs,total=source_segments(path)
        if len(segs)!=len(path)-1:raise ValueError("Zero-length shape segment")
        chain=[0.]+[round(s[4]+s[3],3) for s in segs]
        for n,((lon,lat),dist) in enumerate(zip(path,chain),1):
            tables["shapes.txt"].append({"shape_id":shape_id,"shape_pt_lat":lat,"shape_pt_lon":lon,"shape_pt_sequence":n,"shape_dist_traveled":dist})
        entry={"source_company_id":4257,"source_line_id":lid,"source_journey_id":None,"source_pattern_id":pid,"route_id":route_id(lid),"shape_id":shape_id,"direction_id":direction,"trips_by_day_type":{},"stop_occurrences":[]}
        for n,(s,raw) in enumerate(zip(stops,source_rows),1):
            sid=s["stop_id"]
            row={"stop_id":sid,"stop_code":"","stop_name":s["name"],"stop_lat":s["latitude"],"stop_lon":s["longitude"],"location_type":"0"}
            if sid not in stop_ids:
                stop_ids[sid]=row;tables["stops.txt"].append(row)
            elif stop_ids[sid]!=row:raise ValueError(f"Inconsistent source stop {sid}")
            entry["stop_occurrences"].append({"source_osm_id":raw["osm_id"],"source_sequence":raw["sequence"],"gtfs_stop_id":sid,"gtfs_stop_sequence":n,"status":"included","pickup_type":raw["pickup_type"],"drop_off_type":raw["drop_off_type"]})
        for day in DAYS:
            tid=pid+":trip:"+day
            entry["trips_by_day_type"][day]=tid
            tables["trips.txt"].append({"route_id":route_id(lid),"service_id":service_id(day),"trip_id":tid,"trip_headsign":headsign,"direction_id":direction,"shape_id":shape_id})
            for n,(s,t,d,raw) in enumerate(zip(stops,times,distances,source_rows),1):
                tables["stop_times.txt"].append({"trip_id":tid,"arrival_time":clock(t),"departure_time":clock(t),"stop_id":s["stop_id"],"stop_sequence":n,"timepoint":0,"shape_dist_traveled":d,"pickup_type":raw["pickup_type"],"drop_off_type":raw["drop_off_type"]})
            for start,end,headway in blocks(ref,day):
                tables["frequencies.txt"].append({"trip_id":tid,"start_time":clock(start*60),"end_time":clock(end*60),"headway_secs":headway,"exact_times":0})
        mapping["other_source_patterns"].append(entry)
        diagnostics.append({"ref":ref,"source_pattern_id":pid,"source_line_id":lid,"shape_length_m":round(total,2),"original_member_gap_m":gap,"max_stop_offset_m":offset,"stop_count":len(stops),"duration_seconds":times[-1],"time_basis":"operator 20-minute end-to-end, interpolated by distance" if ref=="MG" else "assumed 20 km/h commercial speed","operating_status":"restoration_unverified" if ref=="T2" else "nominal_not_verified_current_alignment","headway_basis":"estimated 90 seconds, no verified present cabin interval" if ref=="MG" else "historical 2020 headways" if ref in ("T1","T2") else "assumed 10/15 minutes"})
    for ident,(ref,lid,direction,headsign) in TRUNKS.items():
        rel=relations[ident]
        if rel["tags"]["ref"]!=ref:raise ValueError("Unexpected trunk ref")
        path,gap=stitch(rel)
        raw=sorted([r for r in stop_rows if r["relation_id"]==ident],key=lambda r:r["sequence"])
        if [r["sequence"] for r in raw]!=list(range(1,len(raw)+1)):raise ValueError("Source stop sequence changed")
        stops=[{"stop_id":osm_stop_id(r["osm_id"]),"name":display_name(r["osm_name"] or r["upit_nearest_name"]),"latitude":r["lat"],"longitude":r["lon"]} for r in raw]
        add_pattern(lid,ref,pattern_id("relation",ident),direction,headsign,path,stops,raw,gap=gap)
    way=cable_elements[CABLE_WAY]
    if way["tags"]["aerialway"]!="gondola":raise ValueError("Not gondola")
    path=[(p["lon"],p["lat"]) for p in way["geometry"]]
    stations=[]
    for ident,name in CABLE_STATIONS:
        e=cable_elements[ident]
        if e["tags"]["aerialway"]!="station":raise ValueError("Not cable station")
        poly=Polygon([(p["lon"],p["lat"]) for p in e["geometry"]])
        c=poly.centroid
        stations.append({"stop_id":osm_stop_id("way/"+str(ident)),"name":name,"latitude":c.y,"longitude":c.x})
    for direction in (0,1):
        stops=stations if direction==0 else stations[::-1]
        ids=CABLE_STATIONS if direction==0 else CABLE_STATIONS[::-1]
        raw=[{"osm_id":"way/"+str(ident),"sequence":i,"pickup_type":0 if i<len(ids) else 1,"drop_off_type":0 if i>1 else 1} for i,(ident,_) in enumerate(ids,1)]
        add_pattern(7964,"MG",pattern_id("gondola",CABLE_WAY,direction),direction,stops[-1]["name"],path if direction==0 else path[::-1],stops,raw,CABLE_TRAVEL_SECONDS)
    tables["feed_info.txt"][0]["feed_version"]=VERSION
    # Preserve the exact existing rows semantically, including ordered stop occurrences.
    for name,rows in before.items():
        if name!="feed_info.txt" and tables[name][:len(rows)]!=rows:raise ValueError(f"Feeder rows changed: {name}")
    if mapping["patterns"]!=old_patterns:raise ValueError("Feeder RT mapping changed")
    if len(tables["routes.txt"])!=43 or len(tables["trips.txt"])!=255 or len(mapping["other_source_patterns"])!=7:raise ValueError("Unexpected full nominal scope")
    for name,key in (("routes.txt","route_id"),("stops.txt","stop_id"),("trips.txt","trip_id")):
        values=[r[key] for r in tables[name]]
        if len(set(values))!=len(values):raise ValueError(f"Duplicate ID {name}")
    with zipfile.ZipFile(out/"pereira-nominal-research.zip","w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,rows in sorted(tables.items()):z.writestr(name,csv_bytes(rows))
    def save(name,obj):(out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    save("rt-identity-map.json",mapping)
    save("trunk-cable-provenance.json",diagnostics)
    save("service-status.json",{"status":"nominal_research_not_for_passenger_use","T1":"reported partially reactivated 2026-11-30; current geometry unverified","T2":"reported suspended 2026-12-01; no verified restoration date; nominal only","T3":"reported partially reactivated 2026-11-30; current geometry unverified","MG":"reopened 2026-08-24; nominal 2023 hours, actual closing times not verified","additional_bus_routes":"seven excluded pending separate research","sources":["https://ciudadregion.com/regiones/risaralda/pereira/rutas-megabus-pereira-reactivan-operacion-parcial-terremoto","https://www.pereira.gov.co/publicaciones/2247/megabus-ajusta-su-plan-de-servicios-a-partir-del-27-de-abril/","https://megabus.gov.co/atencion-al-ciudadano/preguntas-frecuentes/","https://megabus.gov.co/conoce-nuestra-entidad/","https://caracol.com.co/2023/03/24/sistema-de-megacable-en-pereira-amplia-su-horario-de-servicio/"]})
    summary={"status":"nominal_research_not_for_release","version":VERSION,"routes":len(tables["routes.txt"]),"stops":len(tables["stops.txt"]),"trips":len(tables["trips.txt"]),"frequency_rows":len(tables["frequencies.txt"]),"stop_time_rows":len(tables["stop_times.txt"]),"feeder_rt_mapping_unchanged":True,"new_patterns":len(diagnostics),"new_stop_occurrences":sum(r["stop_count"] for r in diagnostics),"attribution":"© OpenStreetMap contributors; ODbL. Busae and other source reuse approval unresolved.","limitations":"Estimated schedules, nominal geometry. T2 service not confirmed; no current public passenger release. OSM platform IDs not equated to nearby feeder stops; no unverified transfers or fares. Station polygon centroids are candidates. Busae route IDs confirmed but journey and stop aliases for added lines unknown."}
    save("summary.json",summary)
    print("PEREIRA_NOMINAL_GTFS",json.dumps(summary,ensure_ascii=False),flush=True)
    print("TRUNK_CABLE_PATTERNS",json.dumps(diagnostics,ensure_ascii=False),flush=True)

def main():
    p=argparse.ArgumentParser()
    for arg in ("feeder","trunks","cable","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();build(a.feeder,a.trunks,a.cable,a.out)
if __name__=="__main__":main()
