"""
Build the illustrative ("mock") dataset for the vision dashboard.

Writes, next to this file:
    nodes.csv            facilities, same columns as data/nodes.csv
    edges.csv            transport legs, same columns as data/edges.csv + route_waypoints
    disasters.csv        disaster records, EM-DAT-compatible columns (scored by
                         natural_disaster_calculation.calculate_severity)
    hazard_zones.geojson hazard and risk zones (polygons) for the hazard layer
    scenarios.csv        preset disruption scenarios

The 12 real facilities and 13 real legs from data/ are kept as they are; every
other facility, leg, disaster and zone is ILLUSTRATIVE. Places are real towns and
ports, but the facilities, their operators, flows and all disaster records are
invented to show how the finished product behaves on a wider network.

Re-running with the same SEED gives identical files:
    python streamlit/mockdata/build_mockdata.py
"""

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as PolyPath

SEED = 2026
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REAL = ROOT / "data"
rng = np.random.default_rng(SEED)

MOCK_NOTE = ("MOCK DATA: illustrative facility for the vision dashboard. The town is real; "
             "the facility, operator, capacity and flows are invented.")


# --------------------------------------------------------------------------- helpers
def haversine_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, [*a, *b])
    h = (math.sin((la2 - la1) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(h))


def polyline_km(points):
    return sum(haversine_km(a, b) for a, b in zip(points, points[1:]))


# km of route per km of drawn polyline, by mode
CIRCUITY = {"ship": 1.05, "barge": 1.15, "rail": 1.2, "truck": 1.15,
            "pipeline": 1.05, "conveyor": 1.0, "internal_transfer": 1.0}


# --------------------------------------------------------------------------- facilities
# id, name, type, country, region, city, lat, lon, input, output
MOCK_NODES = [
    ("N013", "Trombetas bauxite mine", "mine", "Brazil", "Pará", "Oriximiná", -1.46, -56.38,
     "Bauxite ore in ground", "Washed bauxite"),
    ("N014", "Paragominas bauxite mine", "mine", "Brazil", "Pará", "Paragominas", -3.00, -47.35,
     "Bauxite ore in ground", "Bauxite slurry"),
    ("N015", "Linden bauxite mine", "mine", "Guyana", "Upper Demerara-Berbice", "Linden", 6.00, -58.30,
     "Bauxite ore in ground", "Washed bauxite"),
    ("N016", "St. Ann bauxite mine", "mine", "Jamaica", "Saint Ann", "Discovery Bay", 18.38, -77.42,
     "Bauxite ore in ground", "Washed bauxite"),
    ("N017", "Porto Trombetas bauxite terminal", "port", "Brazil", "Pará", "Oriximiná", -1.47, -56.40,
     "Washed bauxite", "Shipborne bauxite"),
    ("N018", "Linden bauxite wharf", "port", "Guyana", "Upper Demerara-Berbice", "Linden", 6.02, -58.28,
     "Washed bauxite", "Shipborne bauxite"),
    ("N019", "Port Rhoades bauxite terminal", "port", "Jamaica", "Saint Ann", "Discovery Bay", 18.47, -77.41,
     "Washed bauxite", "Shipborne bauxite"),
    ("N020", "Barcarena alumina refinery", "refinery", "Brazil", "Pará", "Barcarena", -1.54, -48.74,
     "Bauxite", "Alumina"),
    ("N021", "Gramercy alumina refinery", "refinery", "United States", "Louisiana", "Gramercy", 30.05, -90.69,
     "Bauxite", "Alumina"),
    ("N022", "Point Comfort alumina refinery", "refinery", "United States", "Texas", "Point Comfort", 28.66, -96.56,
     "Bauxite", "Alumina"),
    ("N023", "Barcarena aluminum smelter", "smelter", "Brazil", "Pará", "Barcarena", -1.56, -48.72,
     "Alumina", "Aluminum ingots"),
    ("N024", "Bécancour aluminum smelter", "smelter", "Canada", "Quebec", "Bécancour", 46.37, -72.43,
     "Alumina", "Aluminum ingots"),
    ("N025", "Mount Holly aluminum smelter", "smelter", "United States", "South Carolina", "Goose Creek", 33.07, -80.05,
     "Alumina", "Aluminum ingots"),
    ("N026", "Sebree aluminum smelter", "smelter", "United States", "Kentucky", "Robards", 37.65, -87.53,
     "Alumina", "Aluminum ingots"),
    ("N027", "Port of Vila do Conde", "port", "Brazil", "Pará", "Barcarena", -1.55, -48.76,
     "Alumina and aluminum ingots", "Shipborne alumina and ingots"),
    ("N028", "Port of Bécancour", "port", "Canada", "Quebec", "Bécancour", 46.40, -72.37,
     "Shipborne alumina", "Landed alumina"),
    ("N029", "Ravenswood plate mill", "plate_mill", "United States", "West Virginia", "Ravenswood", 38.95, -81.76,
     "Aluminum ingots", "Aerospace aluminum plate"),
    ("N030", "Wichita aerospace metals center", "processor", "United States", "Kansas", "Wichita", 37.69, -97.34,
     "Aerospace aluminum plate", "Cut-to-size plate"),
    ("N031", "Atlanta aerospace metals center", "processor", "United States", "Georgia", "Atlanta", 33.75, -84.39,
     "Aerospace aluminum plate", "Cut-to-size plate"),
    ("N032", "Marietta aircraft assembly", "final_assembly", "United States", "Georgia", "Marietta", 33.92, -84.52,
     "Cut-to-size plate", "Aircraft structures"),
    ("N033", "St. Louis aircraft assembly", "final_assembly", "United States", "Missouri", "St. Louis", 38.75, -90.37,
     "Cut-to-size plate", "Aircraft structures"),
]

# Sea and river lanes are drawn through waypoints so the hazard layer intersects
# the water route, not a straight line across land. (lat, lon)
AMAZON_TO_COAST = [(-1.95, -55.5), (-1.6, -53.5), (-0.9, -51.5), (0.3, -50.0), (0.9, -48.0), (-0.6, -46.0)]
AMAZON_TO_PARA = [(-1.95, -55.5), (-1.6, -53.5), (-1.3, -51.8), (-1.0, -50.5), (-1.4, -49.3)]
ITAQUI_TO_CARIB = [(-1.0, -44.0), (1.5, -47.5), (5.0, -51.5), (8.0, -55.5), (11.2, -60.5),
                   (14.5, -68.0), (18.0, -76.0), (21.6, -85.8)]
PARA_TO_CARIB = [(0.6, -48.3), (3.5, -50.5), (8.0, -55.5), (11.2, -60.5),
                 (14.5, -68.0), (18.0, -76.0), (21.6, -85.8)]
TO_NOLA = [(28.9, -89.4)]
TO_MOBILE = [(29.6, -88.1)]
TO_HOUSTON = [(28.0, -93.8), (29.3, -94.7)]
PARA_TO_STLAWRENCE = [(0.6, -48.3), (6.0, -50.0), (18.0, -58.0), (32.0, -66.0), (42.0, -66.5),
                      (44.6, -62.5), (47.4, -61.5), (49.0, -66.0), (48.0, -69.5), (46.8, -71.2)]
GUYANA_TO_GULF = [(6.8, -58.17), (8.5, -58.5), (11.5, -61.0), (14.5, -68.0), (18.0, -76.0),
                  (21.6, -85.8), (26.8, -94.5)]
JAMAICA_TO_GULF = [(19.4, -79.5), (21.6, -85.8)]
MISSISSIPPI_OHIO = [(31.0, -91.5), (32.3, -90.9), (35.1, -90.1), (37.0, -89.2), (37.3, -88.4)]

# Waypoints for the real sea legs (distances stay as recorded in data/edges.csv)
REAL_WAYPOINTS = {
    "E002": AMAZON_TO_COAST,
    "E006": ITAQUI_TO_CARIB + TO_NOLA,
    "E010": ITAQUI_TO_CARIB + TO_HOUSTON,
    "E012": ITAQUI_TO_CARIB + TO_MOBILE,
}

# id, from, to, mode, material, waypoints
MOCK_EDGES = [
    ("E014", "N013", "N017", "conveyor", "Washed bauxite", []),
    ("E015", "N017", "N020", "ship", "Bauxite", AMAZON_TO_PARA),
    ("E016", "N017", "N003", "ship", "Bauxite", AMAZON_TO_COAST),
    ("E017", "N002", "N020", "ship", "Bauxite", AMAZON_TO_PARA),
    ("E018", "N014", "N020", "pipeline", "Bauxite slurry", []),
    ("E019", "N015", "N018", "rail", "Washed bauxite", []),
    ("E020", "N018", "N022", "ship", "Bauxite", GUYANA_TO_GULF),
    ("E021", "N016", "N019", "conveyor", "Washed bauxite", []),
    ("E022", "N019", "N021", "ship", "Bauxite", JAMAICA_TO_GULF + TO_NOLA),
    ("E023", "N019", "N022", "ship", "Bauxite", JAMAICA_TO_GULF + [(26.8, -94.5)]),
    ("E024", "N020", "N023", "conveyor", "Alumina", []),
    ("E025", "N020", "N027", "truck", "Alumina", []),
    ("E026", "N027", "N028", "ship", "Alumina", PARA_TO_STLAWRENCE),
    ("E027", "N028", "N024", "truck", "Alumina", []),
    ("E028", "N021", "N026", "barge", "Alumina", MISSISSIPPI_OHIO),
    ("E029", "N022", "N025", "rail", "Alumina", []),
    ("E030", "N022", "N026", "rail", "Alumina", []),
    ("E031", "N023", "N027", "truck", "Aluminum ingots", []),
    ("E032", "N027", "N007", "ship", "Aluminum ingots", PARA_TO_CARIB + TO_NOLA),
    ("E033", "N027", "N012", "ship", "Aluminum ingots", PARA_TO_CARIB + TO_MOBILE),
    ("E034", "N027", "N011", "ship", "Aluminum ingots", PARA_TO_CARIB + TO_HOUSTON),
    ("E035", "N024", "N008", "rail", "Aluminum ingots", []),
    ("E036", "N024", "N029", "rail", "Aluminum ingots", []),
    ("E037", "N025", "N029", "rail", "Aluminum ingots", []),
    ("E038", "N026", "N008", "truck", "Aluminum ingots", []),
    ("E039", "N026", "N029", "truck", "Aluminum ingots", []),
    ("E040", "N007", "N029", "rail", "Aluminum ingots", []),
    ("E041", "N012", "N029", "rail", "Aluminum ingots", []),
    ("E042", "N008", "N030", "truck", "Aerospace aluminum plate", []),
    ("E043", "N029", "N031", "truck", "Aerospace aluminum plate", []),
    ("E044", "N029", "N009", "rail", "Aerospace aluminum plate", []),
    ("E045", "N030", "N010", "truck", "Cut-to-size plate", []),
    ("E046", "N030", "N033", "truck", "Cut-to-size plate", []),
    ("E047", "N009", "N033", "truck", "Cut-to-size plate", []),
    ("E048", "N031", "N032", "truck", "Cut-to-size plate", []),
    ("E049", "N008", "N031", "truck", "Aerospace aluminum plate", []),
    ("E050", "N009", "N032", "truck", "Cut-to-size plate", []),
]


# Contracted ("primary") flows, one per assembly plant; every other leg is a backup.
#   Lockheed Martin Fort Worth: the real Juruti -> Alumar -> Itaqui -> New Orleans chain
#   Marietta: Paragominas -> Barcarena -> Vila do Conde -> Mobile -> Ravenswood -> Atlanta
#   St. Louis: St. Ann -> Port Rhoades -> Gramercy -> barge to Sebree -> Davenport -> Wichita
PRIMARY = {
    "N010": ["E001", "E002", "E003", "E004", "E005", "E006", "E007", "E008", "E009"],
    "N032": ["E018", "E024", "E031", "E033", "E041", "E043", "E048"],
    "N033": ["E021", "E022", "E028", "E038", "E042", "E046"],
}


def build_network():
    nodes = pd.read_csv(REAL / "nodes.csv", encoding="utf-8-sig")
    edges = pd.read_csv(REAL / "edges.csv", encoding="utf-8-sig")
    nodes["data_origin"] = "real"
    edges["data_origin"] = "real"
    edges["route_waypoints"] = edges["edge_id"].map(lambda e: json.dumps(REAL_WAYPOINTS.get(e, [])))

    mock_nodes = pd.DataFrame([{
        "node_id": i, "node_name": n, "company": "Illustrative operator", "node_type": t,
        "country": c, "region": r, "city": city, "latitude": lat, "longitude": lon,
        "input_material": inp, "output_material": out,
        "annual_capacity": None, "capacity_unit": None,
        "verification_status": "illustrative", "source_url": "", "notes": MOCK_NOTE,
        "data_origin": "mock",
    } for i, n, t, c, r, city, lat, lon, inp, out in MOCK_NODES])
    nodes = pd.concat([nodes, mock_nodes], ignore_index=True)

    pos = {r.node_id: (r.latitude, r.longitude) for r in nodes.itertuples()}
    place = {r.node_id: f"{r.city}, {r.region}, {r.country}" for r in nodes.itertuples()}
    country = dict(zip(nodes["node_id"], nodes["country"]))

    rows = []
    for eid, u, v, mode, material, wps in MOCK_EDGES:
        km = round(polyline_km([pos[u], *wps, pos[v]]) * CIRCUITY[mode])
        countries = list(dict.fromkeys([country[u], country[v]]))
        rows.append({
            "edge_id": eid, "From": u, "To": v, "countries_visited": "; ".join(countries),
            "material": material, "transport_mode": mode, "carrier": "", "distance_km": km,
            "connection_status": "illustrative", "route_status": "illustrative", "source_url": "",
            "notes": f"MOCK DATA: illustrative {mode} leg; distance modeled from the drawn route "
                     f"x {CIRCUITY[mode]} circuity.",
            "cities_along_route": json.dumps([place[u], place[v]], ensure_ascii=False),
            "data_origin": "mock", "route_waypoints": json.dumps(wps),
        })
    edges = pd.concat([edges, pd.DataFrame(rows)], ignore_index=True)
    contract = {}
    for plant, legs in PRIMARY.items():
        for e in legs:
            contract.setdefault(e, []).append(plant)
    edges["contract_plants"] = edges["edge_id"].map(lambda e: ";".join(contract.get(e, [])))
    edges["flow_role"] = edges["contract_plants"].map(lambda c: "primary" if c else "backup")
    return nodes, edges


# --------------------------------------------------------------------------- hazard zones
# id, name, hazard_type, category, centre (lat, lon), semi-axes (deg lon, deg lat), rotation deg,
# countries (weighted), annual likelihood, description
ZONES = [
    ("Z01", "Gulf Coast hurricane corridor", "Storm", "natural", (29.3, -90.5), (8.0, 2.4), 0,
     {"United States of America": 1.0}, 0.45,
     "Landfalling hurricanes and storm surge, June to November."),
    ("Z02", "Lower Amazon seasonal flooding", "Flood", "natural", (-1.8, -52.4), (5.2, 1.5), 0,
     {"Brazil": 1.0}, 0.60,
     "River flooding and low-water periods that close river terminals."),
    ("Z03", "Caribbean hurricane belt", "Storm", "natural", (17.0, -72.0), (11.0, 4.2), -8,
     {"Jamaica": 0.35, "Cuba": 0.25, "Haiti": 0.2, "Dominican Republic": 0.2}, 0.55,
     "Tropical cyclones crossing the shipping lanes into the Gulf."),
    ("Z04", "Northeast Brazil drought", "Drought", "natural", (-5.8, -42.2), (4.6, 4.4), 0,
     {"Brazil": 1.0}, 0.30,
     "Multi-year drought affecting water and power for refining and smelting."),
    ("Z05", "Mississippi and Ohio low-water corridor", "Drought", "natural", (33.8, -89.6), (4.8, 1.0), 68,
     {"United States of America": 1.0}, 0.35,
     "Low river stages that limit barge drafts, mainly late summer and autumn."),
    ("Z06", "Midwest severe convective storms", "Storm", "natural", (39.0, -94.0), (6.6, 3.6), 0,
     {"United States of America": 1.0}, 0.70,
     "Tornadoes, hail and derechos affecting mills and road and rail freight."),
    ("Z07", "St. Lawrence winter ice", "Extreme temperature", "natural", (47.0, -71.6), (4.0, 1.5), 20,
     {"Canada": 1.0}, 0.50,
     "Ice cover and extreme cold that restrict shipping to the upper river."),
    ("Z08", "Guyana and Venezuela border tension", "Geopolitical", "geopolitical", (6.4, -60.0), (2.3, 2.5), 0,
     {}, 0.15,
     "Territorial dispute; illustrative export-restriction risk for Guyanese bauxite."),
]

ISO = {"United States of America": "USA", "Brazil": "BRA", "Jamaica": "JAM", "Cuba": "CUB",
       "Haiti": "HTI", "Dominican Republic": "DOM", "Canada": "CAN"}


def zone_polygon(centre, axes, rotation, n=28):
    lat0, lon0 = centre
    ax, ay = axes
    rot = math.radians(rotation)
    pts = []
    jitter = rng.uniform(0.88, 1.08, n)
    for k in range(n):
        t = 2 * math.pi * k / n
        x, y = ax * math.cos(t) * jitter[k], ay * math.sin(t) * jitter[k]
        xr = x * math.cos(rot) - y * math.sin(rot)
        yr = x * math.sin(rot) + y * math.cos(rot)
        pts.append((round(lon0 + xr, 3), round(lat0 + yr, 3)))
    pts.append(pts[0])
    return pts  # GeoJSON order: (lon, lat)


def build_zones():
    features = []
    for zid, name, htype, cat, centre, axes, rot, countries, like, desc in ZONES:
        ring = zone_polygon(centre, axes, rot)
        features.append({
            "type": "Feature",
            "properties": {"zone_id": zid, "name": name, "hazard_type": htype, "category": cat,
                           "annual_likelihood": like, "description": desc, "data_origin": "mock"},
            "geometry": {"type": "Polygon", "coordinates": [ring]},
        })
    return {"type": "FeatureCollection", "name": "hazard_zones", "features": features}


# --------------------------------------------------------------------------- disasters
# (median deaths, sd), (median affected, sd), (median damage '000 USD, sd)
IMPACT = {
    "Storm": ((3, 1.6), (6000, 1.8), (60000, 1.9)),
    "Flood": ((4, 1.4), (15000, 1.6), (20000, 1.8)),
    "Drought": ((0.5, 1.0), (200000, 1.2), (90000, 1.5)),
    "Extreme temperature": ((5, 1.2), (2500, 1.5), (12000, 1.6)),
    "Earthquake": ((10, 1.8), (10000, 1.6), (30000, 2.0)),
}
SUBGROUP = {"Storm": "Meteorological", "Flood": "Hydrological", "Drought": "Climatological",
            "Extreme temperature": "Meteorological", "Earthquake": "Geophysical"}
SEASON = {"Storm": [6, 7, 8, 9, 10, 11], "Flood": [1, 2, 3, 4, 5, 6], "Drought": [7, 8, 9, 10],
          "Extreme temperature": [12, 1, 2], "Earthquake": list(range(1, 13))}

# zone -> list of (disaster type, count)
EVENTS = {
    "Z01": [("Storm", 45), ("Flood", 12)],
    "Z02": [("Flood", 40)],
    "Z03": [("Storm", 30), ("Earthquake", 6)],
    "Z04": [("Drought", 20)],
    "Z05": [("Drought", 14), ("Flood", 16)],
    "Z06": [("Storm", 35), ("Flood", 8)],
    "Z07": [("Extreme temperature", 10), ("Flood", 6)],
}


def random_points_in(ring, k):
    path = PolyPath(np.array(ring))
    xs, ys = zip(*ring)
    out = []
    while len(out) < k:
        p = (rng.uniform(min(xs), max(xs)), rng.uniform(min(ys), max(ys)))
        if path.contains_point(p):
            out.append(p)
    return out


def lognormal(median, sd):
    return float(rng.lognormal(math.log(max(median, 1e-6)), sd))


def build_disasters(zones):
    rings = {f["properties"]["zone_id"]: f["geometry"]["coordinates"][0] for f in zones["features"]}
    names = {f["properties"]["zone_id"]: f["properties"]["name"] for f in zones["features"]}
    weights = {z[0]: z[7] for z in ZONES}
    rows, seq = [], 0
    for zid, spec in EVENTS.items():
        for dtype, count in spec:
            for lon, lat in random_points_in(rings[zid], count):
                seq += 1
                countries = list(weights[zid])
                country = rng.choice(countries, p=list(weights[zid].values()))
                year = int(rng.integers(2000, 2026))
                (dm, ds), (am, asd), (gm, gsd) = IMPACT[dtype]
                deaths = round(lognormal(dm, ds)) if rng.random() > 0.10 else None
                affected = round(lognormal(am, asd)) if rng.random() > 0.08 else None
                damage = round(lognormal(gm, gsd)) if rng.random() > 0.15 else None
                rows.append({
                    "DisNo.": f"{year}-M{seq:03d}-{ISO[country]}",
                    "Disaster Group": "Natural",
                    "Disaster Subgroup": SUBGROUP[dtype],
                    "Disaster Type": dtype,
                    "Event Name": f"Mock {dtype.lower()} {seq:03d}",
                    "ISO": ISO[country],
                    "Country": country,
                    "Region": "Americas",
                    "Location": f"{names[zid]} (illustrative)",
                    "Latitude": round(lat, 3),
                    "Longitude": round(lon, 3),
                    "Start Year": year,
                    "Start Month": int(rng.choice(SEASON[dtype])),
                    "Total Deaths": deaths,
                    "Total Affected": affected,
                    "Total Damage, Adjusted ('000 US$)": damage,
                    "Source": "Mock",
                    "hazard_zone": zid,
                })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- scenarios
SCENARIOS = [
    ("S01", "Category 4 hurricane on the Gulf Coast", "Z01", "", True, "ship;barge",
     "Gulf ports and refineries inside the corridor close; sea and barge legs into it stop."),
    ("S02", "Port of Itaqui closure", "", "N006", False, "",
     "The São Luís export terminal stops loading aluminum."),
    ("S03", "Guyana bauxite export restriction", "Z08", "", True, "",
     "Bauxite exports from Linden stop for the duration of a border dispute."),
    ("S04", "Mississippi River low water", "Z05", "", False, "barge",
     "Barge traffic on the Mississippi and Ohio stops; ports stay open."),
    ("S05", "Lower Amazon flood season", "Z02", "", False, "ship;barge",
     "River terminals stay open but river shipping out of the Amazon stops."),
    ("S06", "St. Lawrence freeze-up", "Z07", "", False, "ship",
     "Shipping to the upper St. Lawrence stops for the winter."),
]


def build_scenarios():
    return pd.DataFrame(SCENARIOS, columns=["scenario_id", "name", "zone_id", "node_ids",
                                            "affects_nodes", "edge_modes", "description"])


def main():
    nodes, edges = build_network()
    zones = build_zones()
    disasters = build_disasters(zones)
    scenarios = build_scenarios()

    nodes.to_csv(HERE / "nodes.csv", index=False, encoding="utf-8")
    edges.to_csv(HERE / "edges.csv", index=False, encoding="utf-8")
    disasters.to_csv(HERE / "disasters.csv", index=False, encoding="utf-8")
    (HERE / "hazard_zones.geojson").write_text(json.dumps(zones, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    scenarios.to_csv(HERE / "scenarios.csv", index=False, encoding="utf-8")

    print(f"nodes {len(nodes)} ({(nodes.data_origin == 'mock').sum()} mock) | "
          f"edges {len(edges)} ({(edges.data_origin == 'mock').sum()} mock) | "
          f"disasters {len(disasters)} | zones {len(zones['features'])} | scenarios {len(scenarios)}")


if __name__ == "__main__":
    main()
