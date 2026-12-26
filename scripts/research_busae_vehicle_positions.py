"""Offline-only GTFS-RT position gate. No fetching, polling or publication."""
import csv
import hashlib
import io
import math
import zipfile


def shapes_by_route(gtfs):
    with zipfile.ZipFile(gtfs) as z:
        def rows(n):
            return list(csv.DictReader(io.StringIO(z.read(n).decode("utf-8-sig"))))
        trips=rows("trips.txt")
        points={}
        for p in rows("shapes.txt"):
            points.setdefault(p["shape_id"],[]).append((int(p["shape_pt_sequence"]), float(p["shape_pt_lat"]),float(p["shape_pt_lon"])))
        shapes={sid:[(lat,lon) for _,lat,lon in sorted(seq)] for sid,seq in points.items()}
        result={}
        for t in trips:
            if t.get("shape_id") in shapes:
                result.setdefault(t["route_id"],{})[t["shape_id"]]=shapes[t["shape_id"]]
        return {rid:list(s.values()) for rid,s in result.items()}


def route_distance(lat,lon,shapes):
    """Minimum equirectangular point-to-segment distance (metres, local scope)."""
    if not shapes:return math.inf
    sx=111195*math.cos(math.radians(lat));sy=111195
    best=math.inf
    for shape in shapes:
        points=[((xlon-lon)*sx,(xlat-lat)*sy) for xlat,xlon in shape]
        for (ax,ay),(bx,by) in zip(points,points[1:]):
            dx,dy=bx-ax,by-ay
            denom=dx*dx+dy*dy
            t=max(0,min(1,-(ax*dx+ay*dy)/denom)) if denom else 0
            best=min(best,math.hypot(ax+t*dx,ay+t*dy))
    return best


def validate(record, route_shapes, now):
    rid=record.get("route_id")
    if rid not in route_shapes:return "route_unmapped",None
    if not record.get("vehicle_id"):return "vehicle_id_missing",None
    try:lat,lon=float(record["latitude"]),float(record["longitude"])
    except (KeyError,TypeError,ValueError):return "invalid_coordinates",None
    if not (math.isfinite(lat) and math.isfinite(lon) and 4.5<=lat<=5.2 and -76.2<=lon<=-75.3):
        return "invalid_coordinates",None
    ts=record.get("log_time")
    if isinstance(ts,bool) or not isinstance(ts,int) or ts<=0 or not 0<=now-ts<=90:
        return "timestamp_missing_stale_or_future",None
    dist=route_distance(lat,lon,route_shapes[rid])
    if dist>200:return "outside_route_geometry",dist
    return "eligible",dist


def build_feed(records, route_shapes, now, salt):
    """Research only; ephemeral pseudonyms must not be used in a production feed."""
    from google.transit import gtfs_realtime_pb2 as pb
    if not salt:raise ValueError("Provide ephemeral session salt")
    feed=pb.FeedMessage()
    feed.header.gtfs_realtime_version="2.0"
    feed.header.incrementality=pb.FeedHeader.FULL_DATASET
    feed.header.timestamp=now
    results=[]
    # Reject duplicate vehicle sightings instead of picking an arbitrary route.
    counts={}
    for record in records:
        vid=str(record.get("vehicle_id",""))
        counts[vid]=counts.get(vid,0)+1
    for record in records:
        vid=str(record.get("vehicle_id",""))
        reason,dist=validate(record,route_shapes,now)
        if vid and counts[vid]>1:reason="duplicate_vehicle"
        results.append({"route_id":record.get("route_id"),"result":reason,
                        "distance_metres":round(dist,1) if dist is not None and math.isfinite(dist) else None})
        if reason!="eligible":continue
        pid=hashlib.sha256(salt+vid.encode()).hexdigest()[:20]
        e=feed.entity.add(id="research-"+pid)
        e.vehicle.vehicle.id=pid
        e.vehicle.trip.route_id=record["route_id"]
        e.vehicle.position.latitude=float(record["latitude"])
        e.vehicle.position.longitude=float(record["longitude"])
        e.vehicle.timestamp=record["log_time"]
        # No guessed trip_id, start_time, stop status or stop_sequence.
    if not feed.IsInitialized():raise ValueError("Invalid protobuf")
    return feed,results
