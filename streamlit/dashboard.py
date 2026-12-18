"""
Aluminum supply chain disruption model: vision dashboard (illustrative data).

Shows what the finished product does, on a wider mock network built from the
real Juruti -> Fort Worth chain plus illustrative mines, refineries, smelters,
ports, mills and assembly plants across the Americas.

Data (streamlit/mockdata/, rebuilt by build_mockdata.py if missing):
    nodes.csv, edges.csv      network, same columns as data/nodes.csv and data/edges.csv
    disasters.csv             EM-DAT-compatible disaster records (all illustrative)
    hazard_zones.geojson      hazard and risk zones for the hazard layer
    scenarios.csv             preset disruption scenarios

Scoring follows the final report, sections 5.5 and 5.6:
    severity    S = 0.75 Dm + 0.25 (0.70 Ds + 0.30 As)   per disaster, via
                natural_disaster_calculation.calculate_severity (0-100 scale)
    frequency   F = N / (Y_last - Y_first + 1)
    vulnerability V = mean(S) x F / (1 + F)               per facility and per leg,
                via main.calculate_vulnerability (no distance factor)
    best route  the path with the lowest combined leg vulnerability (Lowest risk)
Exposure is spatial (GeoPandas / Shapely): disasters within 100 km of a facility
or 50 km of a leg's route count toward it, and facilities and legs inside a hazard
zone are flagged.

Pages (sidebar): Overview (KPIs, map, network), Analysis (recovery report, hazard
exposure, robustness, scoring tables), Data (what is loaded, and forms / CSV upload to
add facilities, legs and disasters; additions are saved to mockdata/user_*.csv).

Run from the NodetoSelf folder:  streamlit run streamlit/dashboard.py
"""

import json
import math
import sys
import textwrap
from pathlib import Path

import folium
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

st.set_page_config(page_title="Aluminum supply chain disruption model",
                   layout="wide", initial_sidebar_state="expanded")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MOCK = HERE / "mockdata"
for p in (str(ROOT), str(MOCK)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import geopandas as gpd
    from shapely.geometry import LineString, Point
except ImportError:
    st.error("The hazard layer needs GeoPandas. Install it in the project environment with "
             "`pip install geopandas`, then restart Streamlit.")
    st.stop()

from main import calculate_vulnerability                                   # noqa: E402
from natural_disaster_calculation import DAMAGE_WEIGHT, calculate_severity  # noqa: E402

# Report section 5.5: deaths take 70% and people affected 30% of the humanitarian quarter.
# (natural_disaster_calculation.py still defaults to 0.25; the dashboard passes 0.70 explicitly.)
DEATH_WEIGHT = 0.70

FILES = ["nodes.csv", "edges.csv", "disasters.csv", "hazard_zones.geojson", "scenarios.csv"]
if any(not (MOCK / f).exists() for f in FILES):
    import build_mockdata                                                   # noqa: E402
    build_mockdata.main()

# Distance-preserving projection centred on the Caribbean, for buffers and lengths.
PROJ = "+proj=aeqd +lat_0=15 +lon_0=-75 +datum=WGS84 +units=m +no_defs"
NODE_RADIUS_KM = 100
ROUTE_CORRIDOR_KM = 50

# --------------------------------------------------------------------------
# Styling
# --------------------------------------------------------------------------
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap');
      html, body, [class*="css"] {font-family: 'IBM Plex Sans', sans-serif;}
      #MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"],
      [data-testid="stDecoration"], [data-testid="stSidebarCollapseButton"],
      [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"],
      [data-testid="stExpandSidebarButton"] {display: none !important;}
      section[data-testid="stSidebar"] {transform: none !important; margin-left: 0 !important;
                                        min-width: 300px !important; visibility: visible !important;}
      .block-container {padding-top: 24px; padding-bottom: 24px; max-width: 1600px;}
      .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {background: #0d1117; color: #e6edf3;}
      section[data-testid="stSidebar"], section[data-testid="stSidebar"] > div {background: #111821;}
      section[data-testid="stSidebar"] {border-right: 1px solid #263040;}
      .stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp li, .stApp label,
      [data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] p,
      [data-testid="stExpander"] summary, [data-testid="stExpander"] summary p {color: #e6edf3;}
      [data-testid="stCaptionContainer"], .stApp small {color: #8b949e !important; font-size: 13px !important;}
      [data-testid="stExpander"] details {background: #111821; border: 1px solid #263040; border-radius: 6px;}
      [data-testid="stExpander"] summary p {font-size: 15px; font-weight: 500;}
      [data-baseweb="select"] > div, [data-baseweb="input"] > div {background: #0d1117 !important;
          border-color: #263040 !important; color: #e6edf3 !important;}
      [data-baseweb="select"] svg {fill: #8b949e;}
      [data-baseweb="popover"] ul, [data-baseweb="menu"] {background: #111821 !important;}
      [data-baseweb="popover"] li {color: #e6edf3 !important;}
      [data-baseweb="popover"] li:hover {background: #1f2937 !important;}
      [data-baseweb="tag"] {background: #1f2937 !important;}
      .stDownloadButton button, .stButton button {background: #111821; color: #e6edf3;
          border: 1px solid #263040; border-radius: 6px; transition: border-color .15s, transform .1s;}
      .stDownloadButton button:hover, .stButton button:hover {border-color: #58a6ff; color: #e6edf3;}
      .stDownloadButton button:active, .stButton button:active {transform: translateY(1px);}
      hr {border-color: #263040 !important;}
      [data-testid="stImage"] img, [data-testid="stPyplot"] img {border: 1px solid #263040; border-radius: 6px;}
      [data-testid="stSidebar"] h2 {font-size: 15px; font-weight: 600;}

      .app-header {display:flex; align-items:flex-end; justify-content:space-between; gap:16px;
                   border-bottom:1px solid #263040; padding-bottom:12px; margin-bottom:16px;}
      .app-title {font-size:22px; font-weight:600; color:#e6edf3; line-height:1.3;
                  display:flex; align-items:center; gap:12px;}
      .app-sub {font-size:14px; color:#8b949e; margin-top:4px;}
      .tag {font-size:13px; font-weight:500; color:#d29922; border:1px solid #6e5413;
            background:rgba(210,153,34,.08); border-radius:6px; padding:2px 8px;}
      .status {display:inline-flex; align-items:center; gap:8px; font-size:14px; font-weight:500;
               white-space:nowrap;}
      .status::before {content:""; width:8px; height:8px; border-radius:50%; background:currentColor;}
      .status-ok {color:#3fb950;} .status-warn {color:#d29922;} .status-bad {color:#f85149;}
      .status span {color:#e6edf3;}
      .kpi-row {display:grid; grid-template-columns:repeat(5, 1fr); gap:12px; margin-bottom:16px;}
      .kpi {background:#111821; border:1px solid #263040; border-radius:6px; padding:12px 16px;}
      .kpi-label {font-size:13px; font-weight:500; color:#8b949e;}
      .kpi-value {font-size:22px; font-weight:600; color:#e6edf3; margin-top:4px; line-height:1.3;
                  font-variant-numeric: tabular-nums; white-space:nowrap; overflow:hidden;
                  text-overflow:ellipsis;}
      .kpi-delta {font-size:13px; color:#8b949e; margin-top:2px; font-variant-numeric: tabular-nums;}
      .panel-title {font-size:15px; font-weight:600; color:#e6edf3; margin:0 0 8px 0;}
      .legend {font-size:13px; color:#8b949e; margin-top:8px; display:flex; flex-wrap:wrap; gap:8px 24px;}
      .sw {display:inline-block; width:16px; height:3px; vertical-align:middle; margin-right:8px; border-radius:2px;}
      .box {display:inline-block; width:12px; height:12px; vertical-align:middle; margin-right:8px;
            border-radius:3px; opacity:.85;}
      .ring {display:inline-block; width:10px; height:10px; border:2px solid #ef4444; border-radius:50%;
             vertical-align:middle; margin-right:8px;}
      iframe {border: 1px solid #263040 !important; border-radius: 6px;}
      .st-key-nav div[role="radiogroup"] {gap: 2px;}
      .st-key-nav div[role="radiogroup"] label {padding: 8px 12px; border-radius: 6px; width: 100%;
                                                margin: 0; cursor: pointer;}
      .st-key-nav div[role="radiogroup"] label > div:first-child {display: none;}
      .st-key-nav div[role="radiogroup"] label p {font-size: 15px; font-weight: 500;}
      .st-key-nav div[role="radiogroup"] label:hover {background: #1a2230;}
      .st-key-nav div[role="radiogroup"] label:has(input:checked) {background: #1f2937;}
      .stat-row {display:grid; grid-template-columns:repeat(5, 1fr); gap:12px; margin-bottom:16px;}
    </style>
    """,
    unsafe_allow_html=True,
)

COLORS = {"active": "#22c55e", "severed": "#ef4444", "idle": "#4b5563",
          "node": "#93c5fd", "bg": "#0d1117"}
ZONE_COLORS = {"Storm": "#58a6ff", "Flood": "#39c5cf", "Drought": "#bb8009",
               "Extreme temperature": "#a5d6ff", "Geopolitical": "#f778ba"}
STATUS_CLASS = {"Operational": "status-ok", "Unaffected": "status-ok", "Rerouted": "status-warn",
                "Partially severed": "status-bad", "Severed": "status-bad"}
# Report section 5.6: the best route has the lowest combined leg vulnerability, so it is the default.
ROUTE_WEIGHTS = {"Lowest risk": "risk_weight", "Contracted first": "contract_weight",
                 "Shortest distance": "distance_km"}
BACKUP_PENALTY = 10.0  # outside a plant's contract, a leg "costs" ten times its length


def short(name: str) -> str:
    return str(name).split(" - ")[0]


# --------------------------------------------------------------------------
# Data and scoring (cached)
# --------------------------------------------------------------------------
USER_FILES = {"nodes": MOCK / "user_nodes.csv", "edges": MOCK / "user_edges.csv",
              "disasters": MOCK / "user_disasters.csv"}


def read_with_user(name: str) -> pd.DataFrame:
    """A mock table plus any rows added on the Data page."""
    base_df = pd.read_csv(MOCK / f"{name}.csv")
    if USER_FILES[name].exists():
        extra = pd.read_csv(USER_FILES[name])
        base_df = pd.concat([base_df, extra], ignore_index=True)
    return base_df


@st.cache_data(show_spinner="Loading illustrative data…")
def load_data():
    nodes = read_with_user("nodes")
    edges = read_with_user("edges")
    disasters = read_with_user("disasters")
    edges["route_waypoints"] = edges["route_waypoints"].fillna("[]")
    edges["flow_role"] = edges["flow_role"].fillna("backup")
    edges["contract_plants"] = edges["contract_plants"].fillna("")
    scenarios = pd.read_csv(MOCK / "scenarios.csv", keep_default_na=False)
    zones = gpd.read_file(MOCK / "hazard_zones.geojson").set_crs(4326, allow_override=True)
    return nodes, edges, disasters, scenarios, zones


def edge_coords(edges: pd.DataFrame, pos: dict) -> dict:
    """(lat, lon) points along each leg: origin, waypoints, destination."""
    return {r.edge_id: [pos[r.From], *[tuple(p) for p in json.loads(r.route_waypoints)], pos[r.To]]
            for r in edges.itertuples()}



@st.cache_data(show_spinner="Scoring exposure…")
def score(damage_weight: float, death_weight: float):
    nodes, edges, disasters, scenarios, zones = load_data()
    pos = {r.node_id: (r.latitude, r.longitude) for r in nodes.itertuples()}
    coords = edge_coords(edges, pos)

    # Severity per disaster: the project's own function, unchanged
    scored = calculate_severity(disasters, damage_weight=damage_weight, death_weight=death_weight)
    scored = scored.dropna(subset=["severity_score"]).copy()

    nodes_g = gpd.GeoDataFrame(nodes[["node_id"]],
                               geometry=[Point(lon, lat) for lat, lon in
                                         zip(nodes.latitude, nodes.longitude)], crs=4326).to_crs(PROJ)
    edges_g = gpd.GeoDataFrame(edges[["edge_id", "transport_mode"]],
                               geometry=[LineString([(lon, lat) for lat, lon in coords[e]])
                                         for e in edges.edge_id], crs=4326).to_crs(PROJ)
    dis_g = gpd.GeoDataFrame(scored, geometry=[Point(xy) for xy in
                                               zip(scored.Longitude, scored.Latitude)], crs=4326).to_crs(PROJ)
    zones_p = zones.to_crs(PROJ)

    # Spatial exposure: disasters near a facility or along a leg's route
    node_buf = nodes_g.assign(geometry=nodes_g.buffer(NODE_RADIUS_KM * 1000))
    edge_buf = edges_g.assign(geometry=edges_g.buffer(ROUTE_CORRIDOR_KM * 1000))
    node_hits = gpd.sjoin(dis_g, node_buf, predicate="within")
    edge_hits = gpd.sjoin(dis_g, edge_buf[["edge_id", "geometry"]], predicate="within")
    node_summary = calculate_vulnerability([pd.DataFrame(node_hits.drop(columns="geometry"))],
                                           nodes, "node_id")
    edge_summary = calculate_vulnerability([pd.DataFrame(edge_hits.drop(columns="geometry"))],
                                           edges, "edge_id")

    # Hazard-zone intersection: which facilities sit inside, which legs cross, and how far
    in_zone = gpd.sjoin(nodes_g, zones_p[["zone_id", "geometry"]], predicate="within")
    node_zones = in_zone.groupby("node_id")["zone_id"].apply(list).to_dict()
    cross = gpd.sjoin(edges_g, zones_p[["zone_id", "geometry"]], predicate="intersects")
    edge_zones, km_inside = {}, {}
    zone_geom = zones_p.set_index("zone_id").geometry
    for r in cross.itertuples():
        km = r.geometry.intersection(zone_geom[r.zone_id]).length / 1000
        edge_zones.setdefault(r.edge_id, []).append(r.zone_id)
        km_inside[(r.edge_id, r.zone_id)] = km

    return {
        "node_summary": node_summary.set_index("node_id"),
        "edge_summary": edge_summary.set_index("edge_id"),
        "disasters": scored, "node_zones": node_zones, "edge_zones": edge_zones,
        "km_inside": km_inside, "coords": coords,
        "node_hits": node_hits.groupby("node_id")["DisNo."].apply(list).to_dict(),
    }


@st.cache_data(show_spinner="Building network…")
def build_graph(damage_weight: float, death_weight: float):
    nodes, edges, *_ = load_data()
    sc = score(damage_weight, death_weight)
    ns, es = sc["node_summary"], sc["edge_summary"]
    G = nx.DiGraph()
    for r in nodes.itertuples():
        s = ns.loc[r.node_id]
        G.add_node(r.node_id, name=r.node_name, short=short(r.node_name),
                   pos=(r.latitude, r.longitude), ftype=str(r.node_type).replace("_", " ").capitalize(),
                   place=f"{r.city}, {r.region}, {r.country}", country=r.country,
                   company=r.company if isinstance(r.company, str) else "Operator unknown",
                   origin=r.data_origin, events=int(s.disaster_count),
                   severity=float(s.average_severity), frequency=float(s.annual_frequency),
                   likelihood=float(s.annual_frequency / (1 + s.annual_frequency)),
                   vulnerability=float(s.vulnerability_score),
                   zones=sc["node_zones"].get(r.node_id, []))
    for r in edges.itertuples():
        s = es.loc[r.edge_id]
        G.add_edge(r.From, r.To, edge_id=r.edge_id, transport=str(r.transport_mode).replace("_", " "),
                   mode=r.transport_mode, material=r.material, distance_km=float(r.distance_km),
                   origin=r.data_origin, status=r.connection_status, coords=sc["coords"][r.edge_id],
                   events=int(s.disaster_count), severity=float(s.average_severity),
                   likelihood=float(s.annual_frequency / (1 + s.annual_frequency)),
                   vulnerability=float(s.vulnerability_score),
                   risk_weight=float(s.vulnerability_score) + 1e-6,
                   primary=r.flow_role == "primary",
                   contract_plants=set(str(r.contract_plants).split(";")) if isinstance(r.contract_plants, str) else set(),
                   zones=sc["edge_zones"].get(r.edge_id, []))
    return G


# --------------------------------------------------------------------------
# Disruption model
# --------------------------------------------------------------------------
def sources(G):
    return [n for n in G if G.nodes[n]["ftype"] == "Mine"]


def plants(G):
    return [n for n in G if G.nodes[n]["ftype"] == "Final assembly"]


def scenario_cut(G, scenario, edge_ids_by_uv) -> tuple[set, set]:
    """Facilities and legs a preset scenario takes offline."""
    removed_n, removed_e = set(), set()
    if scenario.get("node_ids"):
        removed_n |= set(scenario["node_ids"].split(";"))
    zone = scenario.get("zone_id")
    if zone:
        if str(scenario.get("affects_nodes")).lower() == "true":
            removed_n |= {n for n in G if zone in G.nodes[n]["zones"]}
        modes = [m for m in str(scenario.get("edge_modes", "")).split(";") if m]
        if modes:
            removed_e |= {(u, v) for u, v, d in G.edges(data=True)
                          if zone in d["zones"] and d["mode"] in modes}
    return removed_n, removed_e


def simulate(G, removed_n: set, removed_e: set, weight: str) -> dict:
    H = G.copy()
    H.remove_edges_from([e for e in removed_e if H.has_edge(*e)])
    H.remove_nodes_from([n for n in removed_n if n in H])
    srcs = [n for n in sources(G) if n in H]
    for s in srcs:
        H.add_edge("_SRC", s, distance_km=0.0, risk_weight=0.0, vulnerability=0.0, contract_plants=None)

    paths = {}
    for p in plants(G):
        if p in H and "_SRC" in H:
            try:
                if weight == "contract_weight":
                    def w(u, v, d, plant=p):
                        if d.get("contract_plants") is None:
                            return 0.0
                        return d["distance_km"] * (1 if plant in d["contract_plants"] else BACKUP_PENALTY)
                    paths[p] = nx.shortest_path(H, "_SRC", p, weight=w)[1:]
                else:
                    paths[p] = nx.shortest_path(H, "_SRC", p, weight=weight)[1:]
            except nx.NetworkXNoPath:
                paths[p] = []
        else:
            paths[p] = []

    active = {e for path in paths.values() for e in zip(path, path[1:])}
    reach_src = nx.descendants(H, "_SRC") if "_SRC" in H else set()
    reach_plant = set()
    for p in plants(G):
        if p in H:
            reach_plant |= nx.ancestors(H, p) | {p}
    severed = {(u, v) for u, v in G.edges
               if (u, v) in removed_e or u in removed_n or v in removed_n
               or u not in reach_src or v not in reach_plant}
    severed -= active
    cut_off = {n for n in G if n not in removed_n and (n not in reach_src or n not in reach_plant)}
    unreached = {n for n in G if n not in removed_n and n not in reach_src}

    def totals(path):
        es = list(zip(path, path[1:]))
        return (sum(G.edges[e]["distance_km"] for e in es), sum(G.edges[e]["vulnerability"] for e in es))

    per_plant = {p: (totals(path) if path else (None, None)) for p, path in paths.items()}
    return {"paths": paths, "active": active, "severed": severed, "cut_off": cut_off,
            "removed_n": set(removed_n), "removed_e": set(removed_e), "per_plant": per_plant,
            "unreached": unreached}


def classify(G, res, base) -> str:
    if not res["removed_n"] and not res["removed_e"]:
        return "Operational"
    supplied = [p for p, path in res["paths"].items() if path]
    if not supplied:
        return "Severed"
    if len(supplied) < len(res["paths"]):
        return "Partially severed"
    if any(res["paths"][p] != base["paths"][p] for p in res["paths"]):
        return "Rerouted"
    return "Unaffected"


def edge_state(e, res):
    if e in res["severed"]:
        return "severed"
    if e in res["active"]:
        return "active"
    return "idle"


def node_state(n, res):
    if n in res["removed_n"]:
        return "offline"
    if n in res["cut_off"]:
        return "cut_off"
    if any(n in path for path in res["paths"].values()):
        return "active"
    return "idle"


def robustness_table(G, weight) -> pd.DataFrame:
    base = simulate(G, set(), set(), weight)
    rows = []
    for n in nx.topological_sort(G):
        res = simulate(G, {n}, set(), weight)
        supplied = sum(bool(p) for p in res["paths"].values())
        outcome = classify(G, res, base)
        added = [res["per_plant"][p][0] - base["per_plant"][p][0]
                 for p in plants(G) if res["paths"][p] and base["paths"][p]]
        rows.append({
            "Facility": G.nodes[n]["short"], "Type": G.nodes[n]["ftype"], "Outcome": outcome,
            "Plants supplied": f"{supplied} of {len(res['paths'])}",
            "Facilities cut off": len(res["cut_off"]),
            "Max added km": round(max(added)) if added else None,
            "Facility V": round(G.nodes[n]["vulnerability"], 1),
            "In hazard zones": len(G.nodes[n]["zones"]),
            "Data": G.nodes[n]["origin"],
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Link chart
# --------------------------------------------------------------------------
def link_chart(G, res):
    """Left-to-right link chart: one column per supply-chain stage (mines on the left)."""
    layers = [sorted(layer) for layer in nx.topological_generations(G)]
    x_gap, y_gap = 2.0, 0.95
    pos = {}
    for depth, layer in enumerate(layers):
        if depth:  # order by the mean height of predecessors, to reduce crossings
            layer.sort(key=lambda n: -sum(pos[p][1] for p in G.predecessors(n)) / max(1, G.in_degree(n)))
        for i, n in enumerate(layer):
            pos[n] = (depth * x_gap, -(i - (len(layer) - 1) / 2) * y_gap)
    tallest = max(len(layer) for layer in layers)

    fig, ax = plt.subplots(figsize=(15, max(4.6, tallest * 0.95)), dpi=150)
    fig.patch.set_facecolor(COLORS["bg"])
    ax.set_facecolor(COLORS["bg"])
    for state, width, style in (("idle", 0.9, "solid"), ("severed", 1.6, "dashed"), ("active", 2.4, "solid")):
        es = [e for e in G.edges if edge_state(e, res) == state]
        if es:
            nx.draw_networkx_edges(G, pos, edgelist=es, ax=ax, edge_color=COLORS[state], width=width,
                                   style=style, arrows=True, arrowsize=7, arrowstyle="-|>",
                                   node_size=150, alpha=0.95)
    fills, outlines, sizes = [], [], []
    for n in G:
        s = node_state(n, res)
        fills.append({"offline": COLORS["severed"], "cut_off": COLORS["bg"],
                      "active": COLORS["active"], "idle": "#1f2937"}[s])
        outlines.append(COLORS["severed"] if s in ("offline", "cut_off")
                        else COLORS["active"] if s == "active" else "#6b7280")
        sizes.append(170 if s == "offline" else 110)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_color=fills, edgecolors=outlines,
                           linewidths=1.4, node_size=sizes)
    for n, (x, y) in pos.items():
        s = node_state(n, res)
        ax.text(x, y - 0.13, textwrap.fill(G.nodes[n]["short"], 16), ha="center", va="top",
                fontsize=9, fontweight="semibold", family="sans-serif", zorder=5, linespacing=1.15,
                color="#f87171" if s in ("offline", "cut_off") else "#c9d1d9",
                bbox=dict(boxstyle="round,pad=0.2", facecolor=COLORS["bg"], edgecolor="none", alpha=0.9))
    ys = [p[1] for p in pos.values()]
    ax.set_xlim(-0.9, (len(layers) - 1) * x_gap + 0.9)
    ax.set_ylim(min(ys) - 0.55, max(ys) + 0.3)
    ax.axis("off")
    fig.tight_layout(pad=0.2)
    return fig


def figure_svg(fig) -> str:
    """Vector SVG with real (not outlined) text, so the chart stays sharp at any width."""
    import io
    buf = io.StringIO()
    with plt.rc_context({"svg.fonttype": "none"}):
        fig.savefig(buf, format="svg", facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.05)
    svg = buf.getvalue()
    svg = svg[svg.index("<svg"):]
    # Shown as an image, the SVG cannot use the page's web font: prefer IBM Plex Sans if it is
    # installed, then Segoe UI (Windows) and other system sans-serif fonts.
    stack = "'IBM Plex Sans','Segoe UI','Helvetica Neue',Arial,sans-serif"
    for old in ("'DejaVu Sans'", "DejaVu Sans"):
        svg = svg.replace(f"font-family:{old}", f"font-family:{stack}") \
                 .replace(f"font-family: {old}", f"font-family:{stack}")
    return svg


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
nodes_df, edges_df, disasters_df, scenarios_df, zones_df = load_data()
labels = dict(zip(nodes_df["node_id"], nodes_df["node_name"].map(short)))

with st.sidebar:
    page = st.radio("Page", ["Overview", "Analysis", "Data"], key="nav", label_visibility="collapsed")
    st.divider()

DEFAULTS = {"scenario": "S01", "extra": ["N007"], "route_by": list(ROUTE_WEIGHTS)[0],
            "show_zones": True, "show_events": False,
            "damage_w": float(DAMAGE_WEIGHT), "death_w": float(DEATH_WEIGHT)}


def keep(key):
    """Restore a control's last value. Streamlit drops widget state on pages that hide it."""
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get(f"_kept_{key}", DEFAULTS[key])
    return key


options = ["None"] + list(scenarios_df["scenario_id"]) + ["custom"]
names = dict(zip(scenarios_df["scenario_id"], scenarios_df["name"]))

if page != "Data":
    with st.sidebar:
        st.header("Disruption scenario")
        st.selectbox(
            "Scenario", options, key=keep("scenario"),
            format_func=lambda k: {"None": "No disruption",
                                   "custom": "Shut down chosen facilities"}.get(k, names.get(k, k)))
        if st.session_state["scenario"] == "custom":
            st.multiselect("Facilities to shut down", list(labels), key=keep("extra"),
                           format_func=lambda k: labels.get(k, k))
        elif st.session_state["scenario"] != "None":
            st.caption(scenarios_df.set_index("scenario_id").loc[st.session_state["scenario"], "description"])

        st.radio("Route by", list(ROUTE_WEIGHTS), key=keep("route_by"),
                 help="Lowest risk (the report's method) picks the route with the smallest total leg "
                      "vulnerability. Contracted first keeps each plant on its primary supply route and "
                      "uses backup legs only when it must. Shortest distance picks the fewest km.")

        st.header("Map layers")
        st.toggle("Hazard zones", key=keep("show_zones"))
        st.toggle("Recorded disasters", key=keep("show_events"))

        with st.expander("Severity weighting", expanded=False):
            st.slider("Economic damage weight", 0.20, 0.80, step=0.05, key=keep("damage_w"))
            st.slider("Deaths share of humanitarian", 0.10, 0.90, step=0.05, key=keep("death_w"))
            st.caption(f"Severity = {st.session_state['damage_w']:.2f}·damage + "
                       f"{1 - st.session_state['damage_w']:.2f}·humanitarian; humanitarian = "
                       f"{st.session_state['death_w']:.2f}·deaths + {1 - st.session_state['death_w']:.2f}·affected.")

ctl = {k: st.session_state.get(k, st.session_state.get(f"_kept_{k}", v)) for k, v in DEFAULTS.items()}
for k, v in ctl.items():
    st.session_state[f"_kept_{k}"] = v
if ctl["scenario"] not in options:
    ctl["scenario"] = "None"
scenario_id, extra, route_by = ctl["scenario"], [n for n in ctl["extra"] if n in labels], ctl["route_by"]
show_zones, show_events, damage_w, death_w = (ctl["show_zones"], ctl["show_events"],
                                              ctl["damage_w"], ctl["death_w"])

with st.sidebar:
    st.divider()
    st.caption("Illustrative data. The 12 Juruti to Fort Worth facilities come from the project "
               "dataset; every other facility, leg, disaster and hazard zone is invented to show "
               "how the finished product works.")

G = build_graph(damage_w, death_w)
sc = score(damage_w, death_w)
WEIGHT = ROUTE_WEIGHTS[route_by]
uv_by_id = {d["edge_id"]: (u, v) for u, v, d in G.edges(data=True)}

if scenario_id == "custom":
    removed_n, removed_e = set(extra), set()
    scenario_name = "Shut down: " + (", ".join(labels[n] for n in extra) or "nothing selected")
elif scenario_id == "None":
    removed_n, removed_e = set(), set()
    scenario_name = "No disruption"
else:
    row = scenarios_df.set_index("scenario_id").loc[scenario_id].to_dict()
    removed_n, removed_e = scenario_cut(G, row, uv_by_id)
    scenario_name = row["name"]

base = simulate(G, set(), set(), WEIGHT)
res = simulate(G, removed_n, removed_e, WEIGHT)
status = classify(G, res, base)
PLANTS = plants(G)

# --------------------------------------------------------------------------
# Header and KPIs
# --------------------------------------------------------------------------
st.markdown(
    f"""<div class='app-header'>
          <div><div class='app-title'>Aluminum supply chain disruption model with added mock data
               </div>
               <div class='app-sub'>{len(sources(G))} bauxite sources to {len(PLANTS)} aircraft
               assembly plants across the Americas, {G.number_of_nodes()} facilities and
               {G.number_of_edges()} transport legs</div></div>
          <div class='status {STATUS_CLASS[status]}'>{status}<span>{': ' + scenario_name if scenario_id != 'None' else ''}</span></div>
        </div>""",
    unsafe_allow_html=True,
)

supplied = [p for p in PLANTS if res["paths"][p]]
mean_km = (sum(res["per_plant"][p][0] for p in supplied) / len(supplied)) if supplied else None
base_km = sum(base["per_plant"][p][0] for p in PLANTS) / len(PLANTS)
mean_risk = (sum(res["per_plant"][p][1] for p in supplied) / len(supplied)) if supplied else None
base_risk = sum(base["per_plant"][p][1] for p in PLANTS) / len(PLANTS)
offline_legs = len(res["removed_e"]) + sum(1 for u, v in G.edges if u in removed_n or v in removed_n)



def kpi(label, value, sub=""):
    return (f"<div class='kpi'><div class='kpi-label'>{label}</div>"
            f"<div class='kpi-value'>{value}</div><div class='kpi-delta'>{sub}</div></div>")


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_overview():


    st.markdown(
        "<div class='kpi-row'>"
        + kpi("Assembly plants supplied", f"{len(supplied)} of {len(PLANTS)}",
              ("Cut off: " + ", ".join(G.nodes[p]["short"] for p in PLANTS if not res["paths"][p]))
              if len(supplied) < len(PLANTS) else "All plants have a supply route")
        + kpi("Offline", f"{len(res['removed_n'])} facilities", f"{offline_legs} transport legs closed")
        + kpi("Mean route distance", f"{mean_km:,.0f} km" if mean_km else "No route",
              f"{mean_km - base_km:+,.0f} km against normal" if mean_km and status != "Operational" else "Normal routes")
        + kpi("Mean route risk (ΣV)", f"{mean_risk:.1f}" if mean_risk is not None else "No route",
              f"{mean_risk - base_risk:+.1f} against normal" if mean_risk is not None and status != "Operational"
              else "Sum of leg vulnerability per plant")
        + kpi("Facilities cut off", f"{len(res['cut_off'])}", "Upstream or downstream of the outage")
        + "</div>",
        unsafe_allow_html=True,
    )


    col_map, col_graph = st.container(), st.container()  # map on top, network below, both full width

    with col_map:
        st.markdown("<div class='panel-title'>Map</div>", unsafe_allow_html=True)
        m = folium.Map(location=[18, -72], zoom_start=3, tiles="OpenStreetMap", zoom_control=True)
        m.get_root().header.add_child(folium.Element(
            "<style>.leaflet-tile-pane{filter:invert(1) hue-rotate(180deg) brightness(.9) "
            "contrast(.85) saturate(.5);} .leaflet-container{background:#0d1117;}</style>"))

        if show_zones:
            active_zone = None if scenario_id in ("None", "custom") else \
                scenarios_df.set_index("scenario_id").loc[scenario_id, "zone_id"]
            for z in zones_df.itertuples():
                color = ZONE_COLORS.get(z.hazard_type, "#8b949e")
                hit = z.zone_id == active_zone
                folium.GeoJson(
                    z.geometry.__geo_interface__,
                    style_function=lambda _, c=color, h=hit: {"color": c, "weight": 2.5 if h else 1,
                                                              "dashArray": None if h else "4 4",
                                                              "fillColor": c, "fillOpacity": .28 if h else .12},
                    tooltip=f"<b>{z.name}</b><br>{z.hazard_type} · annual likelihood {z.annual_likelihood:.0%}"
                            f"<br>{z.description}",
                ).add_to(m)

        if show_events:
            ev = sc["disasters"]
            for lat, lon, dtype, year, sev in zip(ev["Latitude"], ev["Longitude"], ev["Disaster Type"],
                                                  ev["Start Year"], ev["severity_score"]):
                folium.CircleMarker(location=(lat, lon), radius=2 + sev / 25, color="#e3b341", weight=0,
                                    fill=True, fill_opacity=.55,
                                    tooltip=f"{dtype}, {int(year)} · severity {sev:.0f} (illustrative)").add_to(m)

        for u, v, d in G.edges(data=True):
            state = edge_state((u, v), res)
            zones_txt = ", ".join(zones_df.set_index("zone_id").loc[z, "name"] for z in d["zones"]) or "none"
            folium.PolyLine(
                d["coords"], color=COLORS[state],
                weight={"active": 4, "severed": 3, "idle": 2}[state],
                opacity=.95 if state != "idle" else .55,
                dash_array="6 6" if state == "severed" else None,
                tooltip=(f"<b>{d['edge_id']} · {G.nodes[u]['short']} → {G.nodes[v]['short']}</b><br>"
                         f"{d['material']} · {d['transport']} · {d['distance_km']:,.0f} km<br>"
                         f"{d['events']} recorded disasters along the route · vulnerability "
                         f"{d['vulnerability']:.1f} of 100<br>Hazard zones crossed: {zones_txt}<br>"
                         f"<b>{state.capitalize()}</b>{' · illustrative' if d['origin'] == 'mock' else ''}"),
            ).add_to(m)

        for n, d in G.nodes(data=True):
            s = node_state(n, res)
            fill = {"offline": COLORS["severed"], "cut_off": COLORS["bg"],
                    "active": COLORS["active"], "idle": COLORS["node"]}[s]
            zones_txt = ", ".join(zones_df.set_index("zone_id").loc[z, "name"] for z in d["zones"]) or "none"
            folium.CircleMarker(
                location=d["pos"], radius=9 if s == "offline" else 6,
                color=COLORS["severed"] if s in ("offline", "cut_off") else COLORS["bg"],
                weight=2, fill=True, fill_color=fill, fill_opacity=1,
                tooltip=f"{d['short']}: {s.replace('_', ' ')}",
                popup=folium.Popup(
                    f"<b>{d['name']}</b><br>{d['ftype']} · {d['company']}<br>{d['place']}<br>"
                    f"Status: <b>{s.replace('_', ' ').capitalize()}</b><br>"
                    f"{d['events']} recorded disasters within {NODE_RADIUS_KM} km · "
                    f"vulnerability {d['vulnerability']:.1f}<br>Hazard zones: {zones_txt}"
                    + ("<br><i>Illustrative facility</i>" if d["origin"] == "mock" else ""),
                    max_width=320),
            ).add_to(m)

        st_folium(m, height=710, use_container_width=True, returned_objects=[])

    with col_graph:
        legend = (
            f"<span><i class='sw' style='background:{COLORS['active']}'></i>Route in use</span>"
            f"<span><i class='sw' style='background:{COLORS['severed']}'></i>Offline or severed</span>"
            f"<span><i class='sw' style='background:{COLORS['idle']}'></i>Available, not in use</span>"
            f"<span><i class='ring'></i>Cut off from supply</span>"
        )
        if show_zones:
            legend += "".join(f"<span><i class='box' style='background:{c}'></i>{t}</span>"
                              for t, c in ZONE_COLORS.items())
        st.markdown(f"<div class='legend' style='margin:4px 0 18px 0'>{legend}</div>",
                    unsafe_allow_html=True)
        st.markdown("<div class='panel-title'>Network</div>", unsafe_allow_html=True)
        fig = link_chart(G, res)
        st.image(figure_svg(fig), width="stretch")
        plt.close(fig)



    st.caption("Recovery report, hazard exposure, robustness and scoring tables are on the Analysis page.")


def page_analysis():
    t1, t2, t3, t4 = st.tabs(["Recovery report", "Hazard exposure", "Robustness", "Scoring details"])
    with t1:
        if status == "Operational":
            st.caption("No disruption is selected. Choose a scenario in the sidebar to see a recovery report.")
        else:
            cut_plants = [G.nodes[p]["short"] for p in PLANTS if not res["paths"][p]]
            rerouted = [p for p in PLANTS if res["paths"][p] and res["paths"][p] != base["paths"][p]]
            if cut_plants:
                st.markdown(f"{len(cut_plants)} of {len(PLANTS)} assembly plants lose supply: "
                            f"{', '.join(cut_plants)}. No alternative route exists in the network.")
            elif rerouted:
                st.markdown(f"All {len(PLANTS)} assembly plants keep supply. {len(rerouted)} reroute; "
                            f"the mean route changes by {mean_km - base_km:+,.0f} km.")
            else:
                st.markdown("All assembly plants keep their normal routes. The outage removes backup "
                            "capacity only.")

            plant_rows = []
            for p in PLANTS:
                path, bpath = res["paths"][p], base["paths"][p]
                km, risk = res["per_plant"][p]
                bkm, brisk = base["per_plant"][p]
                new = [G.nodes[x]["short"] for x in path if x not in bpath]
                plant_rows.append({
                    "Assembly plant": G.nodes[p]["short"],
                    "Status": "Cut off" if not path else ("Rerouted" if path != bpath else "Unchanged"),
                    "Route now via": ", ".join(new) if new else ("None" if not path else "Normal route"),
                    "km": None if km is None else round(km), "Δ km": None if km is None else round(km - bkm),
                    "Route ΣV": None if risk is None else round(risk, 1),
                    "Δ ΣV": None if risk is None else round(risk - brisk, 1),
                })
            st.markdown("<div class='panel-title'>Assembly plants</div>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(plant_rows), hide_index=True, width="stretch")

            leg_rows = []
            base_active = base["active"]
            for u, v, d in G.edges(data=True):
                e = (u, v)
                if e in res["removed_e"] or u in removed_n or v in removed_n:
                    effect = "Offline"
                elif e in res["severed"]:
                    effect = ("Severed: no supply reaches it" if u in res["unreached"]
                              else "Stranded: no outlet downstream")
                elif e in res["active"] and e not in base_active:
                    effect = "Activated: recovery route"
                elif e in base_active and e not in res["active"]:
                    effect = "Standby: dropped from the route"
                else:
                    continue
                leg_rows.append({"Edge": d["edge_id"], "Route": f"{G.nodes[u]['short']} → {G.nodes[v]['short']}",
                                 "Mode": d["transport"], "km": round(d["distance_km"]), "Effect": effect,
                                 "Contract": "Primary" if d["primary"] else "Backup", "Data": d["origin"]})
            c1, c2 = st.columns([1.4, 1])
            with c1:
                st.markdown("<div class='panel-title'>Affected transport legs</div>", unsafe_allow_html=True)
                st.dataframe(pd.DataFrame(leg_rows), hide_index=True, width="stretch")
            with c2:
                st.markdown("<div class='panel-title'>Recommended actions</div>", unsafe_allow_html=True)
                actions = []
                activated = [r["Edge"] for r in leg_rows if r["Effect"].startswith("Activated")]
                if activated:
                    actions.append(f"Book capacity on the recovery legs {', '.join(activated)} before "
                                   "competing shippers do.")
                if cut_plants:
                    actions.append(f"Draw down plate inventory at {', '.join(cut_plants)} and estimate "
                                   "days of cover; no network route remains.")
                for p in rerouted:
                    legs = list(zip(res["paths"][p], res["paths"][p][1:]))
                    outside = [G.edges[e] for e in legs if p not in G.edges[e]["contract_plants"]]
                    shared = sorted({G.nodes[q]["short"] for d in outside for q in d["contract_plants"]
                                     if q and q != p})
                    km, _ = res["per_plant"][p]
                    bkm, _ = base["per_plant"][p]
                    text = (f"{G.nodes[p]['short']} reroutes onto {len(outside)} "
                            f"{'leg' if len(outside) == 1 else 'legs'} outside its contract "
                            f"({km - bkm:+,.0f} km)")
                    if shared:
                        text += f" and shares supply with {', '.join(shared)}; confirm there is capacity for both"
                    actions.append(text + ".")
                if res["cut_off"]:
                    k = len(res["cut_off"])
                    actions.append(f"{k} {'facility is' if k == 1 else 'facilities are'} cut off; redirect "
                                   "output to storage or other buyers.")
                if not actions:
                    actions.append("No change to current shipments. Review the backup capacity this "
                                   "outage removes.")
                st.markdown("\n".join(f"{i}. {a}" for i, a in enumerate(actions, 1)))
    with t2:
        st.caption("Facilities inside each zone and legs whose route crosses it, from a GeoPandas "
                   "spatial join on the zone polygons. Turn the zones on or off under Map layers.")
        rows = []
        for z in zones_df.itertuples():
            inside = [G.nodes[n]["short"] for n in G if z.zone_id in G.nodes[n]["zones"]]
            legs = [d["edge_id"] for _, _, d in G.edges(data=True) if z.zone_id in d["zones"]]
            km = sum(sc["km_inside"].get((e, z.zone_id), 0) for e in legs)
            rows.append({"Zone": z.name, "Hazard": z.hazard_type,
                         "Annual likelihood": f"{z.annual_likelihood:.0%}",
                         "Facilities inside": len(inside), "Legs crossing": len(legs),
                         "Route km inside": round(km), "Facilities": ", ".join(inside)})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    with t3:
        rob = robustness_table(G, WEIGHT)
        spof = rob[rob["Outcome"].isin(["Severed", "Partially severed"])]
        st.markdown(f"**{len(spof)} of {len(rob)} facilities cut off at least one assembly plant when shut down on their own.**")
        st.caption(f"Each facility is shut down on its own and the best remaining route to each plant "
                   f"is recalculated ({route_by.lower()}).")
        st.dataframe(rob, hide_index=True, width="stretch")
        c1, c2, c3 = st.columns(3)
        for col, label in ((c1, ["Severed", "Partially severed"]), (c2, ["Rerouted"]), (c3, ["Unaffected"])):
            names_ = rob.loc[rob["Outcome"].isin(label), "Facility"]
            col.markdown(f"**{' or '.join(label)} ({len(names_)})**")
            col.caption(", ".join(names_) or "none")
    with t4:
        zname = zones_df.set_index("zone_id")["name"]
        st.markdown("**Transport legs**")
        st.dataframe(pd.DataFrame([{
            "Edge": d["edge_id"], "Route": f"{G.nodes[u]['short']} → {G.nodes[v]['short']}",
            "Mode": d["transport"], "km": round(d["distance_km"]), "Disasters": d["events"],
            "Mean S": round(d["severity"], 1), "L": round(d["likelihood"], 3),
            "V": round(d["vulnerability"], 1),
            "Zones crossed": ", ".join(zname[z] for z in d["zones"]),
            "Contract": "Primary" if d["primary"] else "Backup", "Data": d["origin"],
        } for u, v, d in G.edges(data=True)]), hide_index=True, width="stretch")
        st.markdown("**Facilities**")
        st.dataframe(pd.DataFrame([{
            "Node": n, "Facility": d["short"], "Type": d["ftype"], "Country": d["country"],
            "Disasters": d["events"], "Mean S": round(d["severity"], 1), "L": round(d["likelihood"], 3),
            "V": round(d["vulnerability"], 1), "Zones": ", ".join(zname[z] for z in d["zones"]),
            "Data": d["origin"],
        } for n, d in G.nodes(data=True)]), hide_index=True, width="stretch")
        st.caption(f"{len(sc['disasters'])} illustrative disasters scored with calculate_severity. A disaster "
                   f"counts toward a facility within {NODE_RADIUS_KM} km and toward a leg within "
                   f"{ROUTE_CORRIDOR_KM} km of its route. S = 0.75·damage + 0.25·(0.70·deaths + "
                   "0.30·affected) at the default weights; F = N / (last year − first year + 1); "
                   "V = mean S × F/(1+F) for facilities and legs alike, with no distance factor.")


NODE_TYPES = ["mine", "port", "refinery", "smelter", "plate_mill", "processor", "final_assembly"]
MODES = ["ship", "barge", "rail", "truck", "pipeline", "conveyor"]
CIRCUITY = {"ship": 1.05, "barge": 1.15, "rail": 1.2, "truck": 1.15, "pipeline": 1.05, "conveyor": 1.0}
DAMAGE_COL = "Total Damage, Adjusted ('000 US$)"
REQUIRED = {
    "nodes": ["node_name", "node_type", "country", "region", "city", "latitude", "longitude"],
    "edges": ["From", "To", "transport_mode", "material", "distance_km"],
    "disasters": ["Disaster Type", "Country", "Latitude", "Longitude", "Start Year",
                  "Total Deaths", "Total Affected", DAMAGE_COL],
}
TABLE_LABELS = {"nodes": "Facilities", "edges": "Transport legs", "disasters": "Disasters"}


def haversine_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, [*a, *b])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def next_ids(existing, prefix, n):
    nums = pd.Series(list(existing)).astype(str).str.extract(rf"^{prefix}(\d+)$")[0].dropna().astype(int)
    start = (nums.max() if len(nums) else 0) + 1
    return [f"{prefix}{start + i:03d}" for i in range(n)]


def complete_rows(kind: str, new: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Fill defaults and IDs for added rows; return (rows, problems)."""
    nodes, edges, disasters, *_ = load_data()
    new = new.copy()
    problems = [f"Missing column: {c}" for c in REQUIRED[kind] if c not in new.columns]
    if problems or new.empty:
        return new, problems or ["The file has no rows."]

    if kind == "nodes":
        if "node_id" not in new or new["node_id"].isna().any():
            new["node_id"] = next_ids(nodes["node_id"], "N", len(new))
        bad_type = sorted(set(new["node_type"]) - set(NODE_TYPES))
        if bad_type:
            problems.append(f"Unknown facility type: {', '.join(map(str, bad_type))}. Use one of {', '.join(NODE_TYPES)}.")
        lat, lon = pd.to_numeric(new["latitude"], errors="coerce"), pd.to_numeric(new["longitude"], errors="coerce")
        if (~lat.between(-90, 90)).any() or (~lon.between(-180, 180)).any():
            problems.append("Latitude must be between -90 and 90 and longitude between -180 and 180.")
        if new["node_id"].isin(nodes["node_id"]).any():
            problems.append("A node_id already exists.")
        new = new.assign(data_origin="user", verification_status="user_added",
                         notes=new.get("notes", "Added on the Data page."),
                         company=new.get("company", ""))
        return new.reindex(columns=nodes.columns), problems

    if kind == "edges":
        known = set(nodes["node_id"])
        missing = sorted((set(new["From"]) | set(new["To"])) - known)
        if missing:
            problems.append(f"Unknown facilities in From/To: {', '.join(map(str, missing))}.")
            return new, problems
        if "edge_id" not in new or new["edge_id"].isna().any():
            new["edge_id"] = next_ids(edges["edge_id"], "E", len(new))
        if (new["From"] == new["To"]).any():
            problems.append("A leg cannot start and end at the same facility.")
        pairs = set(zip(edges["From"], edges["To"]))
        dup = [f"{a} → {b}" for a, b in zip(new["From"], new["To"]) if (a, b) in pairs]
        if dup:
            problems.append(f"These legs already exist: {', '.join(dup)}.")
        test = nx.DiGraph(list(zip(edges["From"], edges["To"])) + list(zip(new["From"], new["To"])))
        if not nx.is_directed_acyclic_graph(test):
            problems.append("These legs would create a loop; material must flow from mines toward plants.")
        bad_mode = sorted(set(new["transport_mode"]) - set(MODES))
        if bad_mode:
            problems.append(f"Unknown transport mode: {', '.join(map(str, bad_mode))}. Use one of {', '.join(MODES)}.")
        place = {r.node_id: f"{r.city}, {r.region}, {r.country}" for r in nodes.itertuples()}
        country = dict(zip(nodes["node_id"], nodes["country"]))
        contract = new["contract_plants"].fillna("") if "contract_plants" in new else ""
        new = new.assign(
            data_origin="user", connection_status="user_added", route_status="", carrier="",
            source_url="", notes="Added on the Data page.", route_waypoints="[]",
            contract_plants=contract,
            countries_visited=[ "; ".join(dict.fromkeys([country[a], country[b]])) for a, b in zip(new["From"], new["To"])],
            cities_along_route=[json.dumps([place[a], place[b]], ensure_ascii=False) for a, b in zip(new["From"], new["To"])],
        )
        new["flow_role"] = new["contract_plants"].map(lambda c: "primary" if c else "backup")
        return new.reindex(columns=edges.columns), problems

    # disasters
    if "DisNo." not in new or new["DisNo."].isna().any():
        iso = new.get("ISO", pd.Series(["USR"] * len(new))).fillna("USR")
        new["DisNo."] = [f"{int(y)}-U{i:03d}-{c}" for i, (y, c) in
                         enumerate(zip(new["Start Year"], iso), start=len(disasters) + 1)]
    yrs = pd.to_numeric(new["Start Year"], errors="coerce")
    if (~yrs.between(2000, 2025)).any():
        problems.append("Start Year must be between 2000 and 2025 (the scoring window).")
    new = new.assign(**{"Disaster Group": "Natural", "Region": "Americas", "Source": "User",
                        "Location": new.get("Location", "Added on the Data page"), "hazard_zone": ""})
    return new.reindex(columns=disasters.columns), problems


def save_rows(kind: str, rows: pd.DataFrame):
    path = USER_FILES[kind]
    if path.exists():
        rows = pd.concat([pd.read_csv(path), rows], ignore_index=True)
    rows.to_csv(path, index=False, encoding="utf-8")
    st.cache_data.clear()


def page_data():
    nodes, edges, disasters, scenarios, zones = load_data()
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))

    def counts(df):
        c = df["data_origin"].fillna("mock").value_counts() if "data_origin" in df else pd.Series(dtype=int)
        label = {"mock": "illustrative", "user": "added"}
        return ", ".join(f"{int(v)} {label.get(k, k)}" for k, v in c.items())

    dis_origin = disasters["Source"].map({"Mock": "illustrative", "User": "added"}).fillna("other").value_counts()
    st.markdown(
        "<div class='stat-row'>"
        + kpi("Facilities", f"{len(nodes)}", counts(nodes))
        + kpi("Transport legs", f"{len(edges)}", counts(edges))
        + kpi("Disasters", f"{len(disasters)}", ", ".join(f"{v} {k}" for k, v in dis_origin.items()))
        + kpi("Hazard zones", f"{len(zones)}", f"{(zones['category'] == 'natural').sum()} natural, "
                                               f"{(zones['category'] != 'natural').sum()} geopolitical")
        + kpi("Scenarios", f"{len(scenarios)}", "Preset disruptions")
        + "</div>", unsafe_allow_html=True)

    st.markdown("<div class='panel-title'>Loaded data</div>", unsafe_allow_html=True)
    t1, t2, t3, t4, t5 = st.tabs(["Facilities", "Transport legs", "Disasters", "Hazard zones", "Scenarios"])
    with t1:
        st.dataframe(nodes[["node_id", "node_name", "node_type", "company", "city", "region", "country",
                            "latitude", "longitude", "data_origin"]], hide_index=True, width="stretch")
    with t2:
        st.dataframe(edges[["edge_id", "From", "To", "transport_mode", "material", "distance_km",
                            "flow_role", "contract_plants", "data_origin"]], hide_index=True, width="stretch")
    with t3:
        st.dataframe(disasters[["DisNo.", "Disaster Type", "Country", "Location", "Start Year", "Latitude",
                                "Longitude", "Total Deaths", "Total Affected", DAMAGE_COL, "Source"]],
                     hide_index=True, width="stretch")
    with t4:
        st.dataframe(pd.DataFrame(zones.drop(columns="geometry")), hide_index=True, width="stretch")
    with t5:
        st.dataframe(scenarios, hide_index=True, width="stretch")

    st.markdown("<div class='panel-title'>Add data</div>", unsafe_allow_html=True)
    st.caption("Additions are saved to streamlit/mockdata/user_nodes.csv, user_edges.csv and "
               "user_disasters.csv, kept separate from the generated files, and scored with the rest.")
    a1, a2, a3 = st.tabs(["Add a facility", "Add a transport leg", "Upload a CSV"])

    with a1:
        with st.form("add_node", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("Facility name")
            ntype = c2.selectbox("Type", NODE_TYPES, format_func=lambda t: t.replace("_", " ").capitalize())
            company = c1.text_input("Operator")
            country = c2.text_input("Country")
            region = c1.text_input("State or region")
            city = c2.text_input("City")
            lat = c1.number_input("Latitude", -90.0, 90.0, 0.0, format="%.4f")
            lon = c2.number_input("Longitude", -180.0, 180.0, 0.0, format="%.4f")
            if st.form_submit_button("Add facility"):
                row = pd.DataFrame([{"node_name": name.strip(), "node_type": ntype, "company": company,
                                     "country": country.strip(), "region": region.strip(),
                                     "city": city.strip(), "latitude": lat, "longitude": lon}])
                if not name.strip() or not country.strip():
                    st.error("Name and country are required.")
                else:
                    rows, problems = complete_rows("nodes", row)
                    if problems:
                        st.error(" ".join(problems))
                    else:
                        save_rows("nodes", rows)
                        st.session_state["flash"] = (f"Added {rows.iloc[0]['node_id']} {name}. Connect it "
                                                     "with a transport leg to use it in routing.")
                        st.rerun()

    with a2:
        node_label = {r.node_id: f"{r.node_id} · {short(r.node_name)}" for r in nodes.itertuples()}
        plant_ids = list(nodes.loc[nodes["node_type"] == "final_assembly", "node_id"])
        with st.form("add_edge", clear_on_submit=True):
            c1, c2 = st.columns(2)
            frm = c1.selectbox("From", list(node_label), format_func=node_label.get)
            to = c2.selectbox("To", list(node_label), format_func=node_label.get)
            mode = c1.selectbox("Transport mode", MODES)
            material = c2.text_input("Material", "Aluminum ingots")
            km = c1.number_input("Distance (km)", 0.0, 30000.0, 0.0, step=10.0,
                                 help="Leave at 0 to estimate from the straight-line distance.")
            plant = c2.selectbox("Contracted for", ["Backup leg"] + plant_ids,
                                 format_func=lambda k: k if k == "Backup leg" else node_label[k])
            if st.form_submit_button("Add transport leg"):
                pos = dict(zip(nodes["node_id"], zip(nodes["latitude"], nodes["longitude"])))
                dist = km or round(haversine_km(pos[frm], pos[to]) * CIRCUITY[mode])
                row = pd.DataFrame([{"From": frm, "To": to, "transport_mode": mode, "material": material,
                                     "distance_km": dist,
                                     "contract_plants": "" if plant == "Backup leg" else plant}])
                rows, problems = complete_rows("edges", row)
                if problems:
                    st.error(" ".join(problems))
                else:
                    save_rows("edges", rows)
                    st.session_state["flash"] = (f"Added {rows.iloc[0]['edge_id']}: {node_label[frm]} → "
                                                 f"{node_label[to]}, {dist:,.0f} km.")
                    st.rerun()

    with a3:
        kind = st.radio("Table", list(TABLE_LABELS), format_func=TABLE_LABELS.get, horizontal=True)
        template = pd.DataFrame(columns=REQUIRED[kind] + (["contract_plants"] if kind == "edges" else []))
        st.download_button(f"Download {TABLE_LABELS[kind].lower()} template (.csv)",
                           template.to_csv(index=False), file_name=f"{kind}_template.csv", mime="text/csv")
        upload = st.file_uploader("CSV file", type="csv", key=f"upload_{kind}")
        if upload is not None:
            new = pd.read_csv(upload)
            rows, problems = complete_rows(kind, new)
            st.dataframe(new.head(20), hide_index=True, width="stretch")
            if problems:
                st.error(" ".join(problems))
            elif st.button(f"Add {len(rows)} {TABLE_LABELS[kind].lower()}"):
                save_rows(kind, rows)
                st.session_state["flash"] = f"Added {len(rows)} rows to {TABLE_LABELS[kind].lower()}."
                st.rerun()

    added = [k for k, path in USER_FILES.items() if path.exists()]
    if added:
        st.markdown("<div class='panel-title'>Added data</div>", unsafe_allow_html=True)
        st.caption("Rows added so far: " + ", ".join(
            f"{len(pd.read_csv(USER_FILES[k]))} {TABLE_LABELS[k].lower()}" for k in added))
        if st.button("Remove all added data"):
            for k in added:
                USER_FILES[k].unlink()
            st.cache_data.clear()
            st.session_state["flash"] = "Removed all added data."
            st.rerun()


# --------------------------------------------------------------------------
# Render the selected page
# --------------------------------------------------------------------------
if page == "Overview":
    page_overview()
elif page == "Analysis":
    page_analysis()
else:
    page_data()
