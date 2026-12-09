"""
Supply Chain Control Tower - Pan-American aluminum chain
Juruti Bauxite Mine (BR) -> Lockheed Martin Fort Worth (TX)

Uses only the project pipeline in the NodetoSelf folder:
    data/nodes.csv, data/edges.csv          -> network (coordinates approximate)
    data/combined_disasters.csv             -> disasters (built by full_dataset.py)
    natural_disaster_calculation.py         -> severity score per disaster (0-100)
    main.py                                 -> node / edge vulnerability
    severity_analysis.py                    -> weighting sensitivity panel
    data/sdn_with_addresses.csv             -> sanctions (trade-restriction) layer

Scores (0-100):
    Severity  S = damage_w * damage + (1 - damage_w) * (death_w * deaths + (1 - death_w) * affected)
    Frequency F = disasters / years spanned;  Likelihood L = F / (1 + F)
    Node   V = mean S x L
    Edge   V = mean S x L x log10(1 + km) / log10(1 + longest km)

Run from the NodetoSelf folder:  streamlit run streamlit/streamlit.py
"""

import json
import math
import os
import re
import sys
import unicodedata
import textwrap
from pathlib import Path

import folium
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

# --------------------------------------------------------------------------
# Page setup & minimalist styling
# --------------------------------------------------------------------------
st.set_page_config(
    page_title="Supply Chain Control Tower",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Dark "control tower" styling. Pair with .streamlit/config.toml (base = "dark").
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap');
      html, body, [class*="css"] {font-family: 'IBM Plex Sans', sans-serif;}
      /* Remove Streamlit's top bar (it overlapped the header) and the sidebar hide/show buttons */
      #MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"],
      [data-testid="stDecoration"], [data-testid="stSidebarCollapseButton"],
      [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"],
      [data-testid="stExpandSidebarButton"] {display: none !important;}
      section[data-testid="stSidebar"] {transform: none !important; margin-left: 0 !important;
                                        min-width: 300px !important; visibility: visible !important;}
      .block-container {padding-top: 24px; padding-bottom: 24px; max-width: 1600px;}

      /* Dark theme (works even if .streamlit/config.toml isn't loaded) */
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
      [data-baseweb="radio"] div {color: #e6edf3;}
      .stDownloadButton button, .stButton button {background: #111821; color: #e6edf3;
          border: 1px solid #263040; border-radius: 6px; transition: border-color .15s, transform .1s;}
      .stDownloadButton button:hover, .stButton button:hover {border-color: #58a6ff; color: #e6edf3;}
      .stDownloadButton button:active, .stButton button:active {transform: translateY(1px);}
      hr {border-color: #263040 !important;}
      [data-testid="stImage"] img, [data-testid="stPyplot"] img {border: 1px solid #263040; border-radius: 6px;}
      [data-testid="stSidebar"] h2 {font-size: 15px; font-weight: 600;}

      .app-header {display:flex; align-items:flex-end; justify-content:space-between; gap:16px;
                   border-bottom:1px solid #263040; padding-bottom:12px; margin-bottom:16px;}
      .app-title {font-size:22px; font-weight:600; color:#e6edf3; line-height:1.3;}
      .app-sub {font-size:14px; color:#8b949e; margin-top:4px;}
      .status {display:inline-flex; align-items:center; gap:8px; font-size:14px; font-weight:500;
               color:#e6edf3; white-space:nowrap;}
      .status::before {content:""; width:8px; height:8px; border-radius:50%; background:currentColor;}
      .status-ok {color:#3fb950;} .status-warn {color:#d29922;} .status-bad {color:#f85149;}
      .status span {color:#e6edf3;}
      .kpi-row {display:grid; grid-template-columns:repeat(5, 1fr); gap:12px; margin-bottom:16px;}
      .kpi {background:#111821; border:1px solid #263040; border-radius:6px; padding:12px 16px;}
      .kpi-label {font-size:13px; font-weight:500; color:#8b949e;}
      .kpi-value {font-size:22px; font-weight:600; color:#e6edf3; margin-top:4px; line-height:1.3;
                  font-variant-numeric: tabular-nums;
                  white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
      .kpi-delta {font-size:13px; color:#8b949e; margin-top:2px; font-variant-numeric: tabular-nums;}
      .panel-title {font-size:15px; font-weight:600; color:#e6edf3; margin:0 0 8px 0;}
      .legend {font-size:13px; color:#8b949e; margin-top:8px; display:flex; flex-wrap:wrap; gap:8px 24px;}
      .sw {display:inline-block; width:16px; height:3px; vertical-align:middle; margin-right:8px; border-radius:2px;}
      .ring {display:inline-block; width:10px; height:10px; border:2px solid #ef4444; border-radius:50%;
             vertical-align:middle; margin-right:8px;}
      iframe {border: 1px solid #263040 !important; border-radius: 6px;}
    </style>
    """,
    unsafe_allow_html=True,
)

# --------------------------------------------------------------------------
# Project pipeline (scripts in the NodetoSelf folder)
# --------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REQUIRED = ["nodes.csv", "edges.csv", "combined_disasters.csv"]
_missing = [f for f in REQUIRED if not (DATA / f).exists()]
if _missing:
    st.error(f"Missing in `{DATA}`: {', '.join(_missing)}. "
             "combined_disasters.csv is built by `python full_dataset.py`.")
    st.stop()

import severity_analysis as sa                                        # noqa: E402
from main import compute_vulnerability, match_disasters               # noqa: E402
from natural_disaster_calculation import DAMAGE_WEIGHT, DEATH_WEIGHT  # noqa: E402

COUNTRY_ALIAS = {"united states": "united states of america", "usa": "united states of america",
                 "us": "united states of america", "u s": "united states of america"}


def norm(text) -> str:
    """Accent/case-insensitive key: 'São Luís' -> 'sao luis'."""
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return ""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def norm_country(text) -> str:
    c = norm(text)
    return COUNTRY_ALIAS.get(c, c)


@st.cache_data(show_spinner="Scoring disasters and network…")
def run_pipeline(damage_weight: float, death_weight: float) -> dict:
    """main.py + natural_disaster_calculation.py, in memory."""
    return compute_vulnerability(damage_weight=damage_weight, death_weight=death_weight)


@st.cache_data(show_spinner="Running severity analysis…")
def run_analysis(damage_weight: float, death_weight: float) -> dict:
    """severity_analysis.py, with the app's current weights as the baseline."""
    df = sa.load_analysis_data(damage_weight=damage_weight, death_weight=death_weight)

    human_weights = sorted(set(sa.HUMAN_WEIGHTS) | {round(death_weight, 2)})
    human_models = sa.add_humanitarian_models(df, human_weights)
    human_base = sa.humanitarian_name(death_weight)
    h_corr, h_overlap = sa.humanitarian_sensitivity(df, human_models, human_base)
    h_damage, h_by_type, n_damage = sa.humanitarian_vs_damage(df, human_models, human_base)

    overall_weight = round((1 - damage_weight) * 100)
    overall_weights = sorted(set(sa.OVERALL_WEIGHTS) | {overall_weight})
    overall_models = sa.add_overall_models(df, human_base, overall_weights)
    overall_base = sa.overall_name(overall_weight)
    o_corr, o_overlap, complete = sa.overall_sensitivity(df, overall_models, overall_base)

    frequency = sa.top100_frequency(complete, overall_models)
    check = sa.imputation_check(complete, overall_models, overall_base)

    return {
        "n_records": len(df), "n_complete": len(complete), "n_damage": n_damage,
        "human_base": human_base, "overall_base": overall_base,
        "h_corr": h_corr, "h_overlap": h_overlap, "h_damage": h_damage, "h_by_type": h_by_type,
        "o_corr": o_corr, "o_overlap": o_overlap,
        "top": sa.top_disasters(complete, overall_base, human_base),
        "stable": int((frequency == len(overall_models)).sum()),
        "max_diff": float((complete[overall_base] - complete["severity_score"]).abs().max()),
        "n_reported": len(check["reported_df"]), "r_overlap": check["overlap"],
        "imputed_in_top100": check["imputed_in_top100"],
    }


@st.cache_data(show_spinner="Loading sanctions list…")
def load_sanctions() -> pd.DataFrame:
    path = DATA / "sdn_with_addresses.csv"
    if not path.exists():
        return pd.DataFrame(columns=["ent_num", "name", "program", "country"])
    return pd.read_csv(path, dtype=str, usecols=["ent_num", "name", "program", "country"])


def sanctions_hits(nodes: pd.DataFrame, sdn: pd.DataFrame) -> dict:
    """Whole-word name screen of each node's company and facility name against OFAC SDN names."""
    names = sdn["name"].dropna().str.upper().drop_duplicates()
    hits = {}
    for r in nodes.itertuples():
        found = set()
        for value in (r.company, r.node_name):
            if not isinstance(value, str):
                continue
            key = re.split(r"\s+-\s+|\(", value)[0].strip().upper()
            if len(key) < 4:
                continue
            mask = names.str.contains(r"\b" + re.escape(key) + r"\b", regex=True)
            found |= set(names[mask].head(10))
        if found:
            hits[r.node_id] = "; ".join(sorted(found))
    return hits


@st.cache_data(show_spinner="Building network…")
def build_graph(damage_weight: float, death_weight: float):
    res = run_pipeline(damage_weight, death_weight)
    nodes, edges = res["nodes"], res["edges"]
    ns = res["node_summary"].set_index("node_id")
    es = res["edge_summary"].set_index("edge_id")
    hits = sanctions_hits(nodes, load_sanctions())

    G = nx.DiGraph()
    for r in nodes.itertuples():
        has_pos = pd.notna(r.latitude) and pd.notna(r.longitude)
        s = ns.loc[r.node_id]
        G.add_node(r.node_id, name=r.node_name,
                   pos=(float(r.latitude), float(r.longitude)) if has_pos else None,
                   approx="approximate" in str(r.notes).lower(),
                   ftype=str(r.node_type).replace("_", " ").title(),
                   info=f"{r.city}, {r.region}, {r.country}",
                   country=r.country, region=r.region, city=r.city,
                   company=r.company if pd.notna(r.company) else "Operator unknown",
                   verification=r.verification_status,
                   sanctions=hits.get(r.node_id),
                   events=int(s.disaster_count),
                   severity=float(s.average_severity),
                   frequency=float(s.annual_frequency),
                   likelihood=float(s.annual_frequency / (1 + s.annual_frequency)),
                   vulnerability=float(s.vulnerability_score))

    for r in edges.itertuples():
        s = es.loc[r.edge_id]
        G.add_edge(r.From, r.To, edge_id=r.edge_id,
                   transport=str(r.transport_mode).replace("_", " "),
                   material=r.material, distance_km=float(r.distance_km),
                   status=r.connection_status,
                   n_places=len(json.loads(r.cities_along_route)),
                   events=int(s.disaster_count),
                   severity=float(s.average_severity),
                   frequency=float(s.annual_frequency),
                   likelihood=float(s.annual_frequency / (1 + s.annual_frequency)),
                   hazard=float(s.hazard_score),
                   dist_factor=float(s.distance_factor),
                   vulnerability=float(s.vulnerability_score),
                   risk_weight=float(s.vulnerability_score) + 1e-6)

    meta = {"n_approx": sum(G.nodes[n]["approx"] for n in G),
            "disasters": res["disasters"], "n_scored": len(res["disasters"]),
            "n_total": len(res["scored"])}
    return G, meta


def endpoints(G: nx.DiGraph) -> tuple[str, str]:
    """Source = node with no inputs, destination = node with no outputs."""
    srcs = sorted(n for n in G if G.in_degree(n) == 0)
    dsts = sorted(n for n in G if G.out_degree(n) == 0)
    return (srcs[0] if srcs else min(G)), (dsts[-1] if dsts else max(G))


ROUTE_WEIGHTS = {
    "Shortest distance": "distance_km",
    "Lowest risk": "risk_weight",   # sum of edge vulnerability along the route
}


def simulate(G: nx.DiGraph, disrupted: str | None, src: str, dst: str,
             weight: str = "distance_km") -> dict:
    """Remove a node, recompute the best route, and score the severed downstream edges."""
    active = G.copy()
    if disrupted:
        active.remove_node(disrupted)

    try:
        path = nx.shortest_path(active, src, dst, weight=weight)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        path = []

    path_edges = set(zip(path, path[1:]))

    if not disrupted:
        severed = set()
    else:
        reach_src = (nx.descendants(active, src) | {src} if src in active else set())
        reach_dst = (nx.ancestors(active, dst) | {dst} if dst in active else set())
        severed = {(u, v) for u, v in G.edges
                   if disrupted in (u, v) or u not in reach_src or v not in reach_dst}
        severed -= path_edges

    scored = severed if disrupted else path_edges
    vuln = max((G.edges[e]["vulnerability"] for e in scored), default=0.0)

    status = "Operational" if not disrupted else "Rerouted" if path else "Severed"

    # Every remaining source -> destination route, for comparison
    alternatives = []
    if src in active and dst in active:
        for p in nx.all_simple_paths(active, src, dst):
            es = list(zip(p, p[1:]))
            alternatives.append({
                "path": p,
                "km": sum(G.edges[e]["distance_km"] for e in es),
                "risk": sum(G.edges[e]["vulnerability"] for e in es),
                "max_v": max(G.edges[e]["vulnerability"] for e in es),
                "scenario_legs": sum(G.edges[e]["status"] != "confirmed" for e in es),
            })

    return {
        "alternatives": alternatives,
        "path": path, "path_edges": path_edges, "severed": severed,
        "status": status, "vulnerability": vuln,
        "likelihood": G.nodes[disrupted]["likelihood"] if disrupted else None,
        "impact": G.nodes[disrupted]["severity"] if disrupted else None,
    }


def robustness_table(G: nx.DiGraph, src: str, dst: str, weight: str) -> pd.DataFrame:
    """Shut down every facility in turn and record what happens to supply at the destination."""
    baseline = simulate(G, None, src, dst, weight)
    base_path = baseline["path"]
    base_km = sum(G.edges[e]["distance_km"] for e in baseline["path_edges"])
    base_risk = sum(G.edges[e]["vulnerability"] for e in baseline["path_edges"])

    rows = []
    for n in nx.topological_sort(G):
        res = simulate(G, n, src, dst, weight)
        active = G.copy()
        active.remove_node(n)
        reachable = nx.descendants(active, src) | {src} if src in active else set()
        downstream = nx.descendants(G, n)
        cut = [d for d in downstream if d not in reachable]

        if not res["path"]:
            outcome = "Severed"
        elif res["path"] == base_path:
            outcome = "Unaffected"
        else:
            outcome = "Rerouted"

        km = sum(G.edges[e]["distance_km"] for e in res["path_edges"]) if res["path"] else None
        risk = sum(G.edges[e]["vulnerability"] for e in res["path_edges"]) if res["path"] else None
        via = [G.nodes[x]["name"].split(" - ")[0] for x in res["path"] if x not in base_path]

        rows.append({
            "Facility": G.nodes[n]["name"],
            "Type": G.nodes[n]["ftype"],
            "Outcome": outcome,
            "Recovery via": ", ".join(via) if via else ("None" if outcome == "Severed" else "Current route"),
            "Δ km": None if km is None else round(km - base_km),
            "Route ΣV": None if risk is None else round(risk, 1),
            "Δ ΣV": None if risk is None else round(risk - base_risk, 1),
            "Downstream cut off": f"{len(cut)} / {len(downstream)}",
            "Facility V": round(G.nodes[n]["vulnerability"], 1),
            "_id": n,
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Disruption state shared by the map, the link chart and the report
# --------------------------------------------------------------------------
COLORS = {
    "active": "#22c55e",    # green  - current / recovery route
    "severed": "#ef4444",   # red    - offline facility, severed or stranded legs
    "idle": "#4b5563",      # grey   - available but unused
    "node": "#93c5fd",      # blue   - operating facility
    "sanction": "#f59e0b",  # amber  - possible sanctions-list match
}


def edge_state(u, v, result) -> str:
    if (u, v) in result["severed"]:
        return "severed"
    if (u, v) in result["path_edges"]:
        return "active"
    return "idle"


def node_state(n, result, disrupted) -> str:
    if n == disrupted:
        return "offline"
    if n in result.get("cut_off", set()):
        return "cut_off"
    if n in result["path"]:
        return "active"
    return "idle"


def recovery_report(G, disrupted, src, dst, result, baseline, weight) -> dict:
    """Trace downstream dependencies of a shutdown with NetworkX."""
    active = G.copy()
    active.remove_node(disrupted)
    reach_src = nx.descendants(active, src) | {src} if src in active else set()
    can_reach_dst = nx.ancestors(active, dst) | {dst} if dst in active else set()

    downstream = nx.descendants(G, disrupted)
    upstream = nx.ancestors(G, disrupted)

    facilities = []
    for n in sorted(downstream, key=lambda n: nx.shortest_path_length(G, disrupted, n)):
        d = G.nodes[n]
        is_plant = "assembly" in d["ftype"].lower() or G.out_degree(n) == 0
        if n in reach_src:
            alt = nx.shortest_path(active, src, n, weight=weight)
            via = [G.nodes[x]["name"] for x in alt if x not in baseline["path"]]
            if result["path"] == baseline["path"]:
                status, note = "Unaffected", "active route does not use the offline facility"
            else:
                status, note = "Rerouted", ("via " + ", ".join(via)) if via else "same route"
        else:
            status, note = "Cut off", "no remaining supply path"
        facilities.append({
            "Facility": d["name"], "Type": d["ftype"], "Assembly plant": "yes" if is_plant else "",
            "Hops downstream": nx.shortest_path_length(G, disrupted, n),
            "Status": status, "Detail": note,
        })

    stranded_ids = [n for n in sorted(upstream, key=lambda n: nx.shortest_path_length(G, src, n))
                    if n not in can_reach_dst]
    stranded = [G.nodes[n]["name"] for n in stranded_ids]

    routes = []
    for u, v, d in G.edges(data=True):
        if disrupted in (u, v):
            effect = "Offline: endpoint shut down"
        elif (u, v) in result["severed"] and v in stranded_ids:
            effect = "Stranded: no outlet downstream"
        elif (u, v) in result["severed"]:
            effect = "Severed: no supply reaches it"
        elif (u, v) in result["path_edges"] and (u, v) not in baseline["path_edges"]:
            effect = "Activated: recovery route"
        elif (u, v) in baseline["path_edges"] and (u, v) not in result["path_edges"]:
            effect = "Standby: dropped from the route"
        else:
            continue
        routes.append({"_uv": (u, v), "Edge": d["edge_id"], "Route": f"{G.nodes[u]['name']} → {G.nodes[v]['name']}",
                       "Mode": d["transport"], "km": round(d["distance_km"]), "Effect": effect})

    def totals(path):
        es = list(zip(path, path[1:]))
        return (sum(G.edges[e]["distance_km"] for e in es), sum(G.edges[e]["vulnerability"] for e in es))

    base_km, base_risk = totals(baseline["path"])
    new_km, new_risk = totals(result["path"]) if result["path"] else (None, None)
    cut = [f for f in facilities if f["Status"] == "Cut off"]
    plants_cut = [f["Facility"] for f in cut if f["Assembly plant"]]

    if not result["path"]:
        headline = (f"{G.nodes[disrupted]['name']} is a single point of failure: "
                    f"{len(cut)} downstream facilities lose supply"
                    + (f", including assembly at {', '.join(plants_cut)}." if plants_cut else "."))
        actions = [
            "No alternative path exists in the modeled network. Add a parallel facility or lane "
            f"that bypasses {G.nodes[disrupted]['name']}.",
            "Quantify inventory buffer at downstream plants to estimate time-to-impact.",
        ]
        if stranded:
            actions.append(f"Upstream output is stranded at {', '.join(stranded)}; "
                           "identify storage or alternate buyers.")
    elif result["path"] == baseline["path"]:
        standby = [r["Edge"] for r in routes if r["Effect"].startswith("Offline")]
        headline = (f"{G.nodes[disrupted]['name']} is not on the active route. Supply to "
                    f"{G.nodes[dst]['name']} continues unchanged. Backup capacity is reduced.")
        actions = [
            "No change to current shipments.",
            f"Alternative legs {', '.join(standby)} are unavailable as backups while "
            f"{G.nodes[disrupted]['name']} is offline, so the network has less redundancy.",
        ]
    else:
        via = [G.nodes[x]["name"] for x in result["path"] if x not in baseline["path"]]
        headline = (f"Supply to {G.nodes[dst]['name']} continues"
                    + (f" via {', '.join(via)}" if via else " on the existing route")
                    + f" ({new_km - base_km:+,.0f} km, risk ΣV {base_risk:.1f} → {new_risk:.1f}).")
        actions = [f"Activate recovery legs: {', '.join(r['Edge'] for r in routes if r['Effect'].startswith('Activated')) or 'none needed'}."]
        unconfirmed = [r["Edge"] for r in routes if r["Effect"].startswith("Activated")
                       and G.edges[r["_uv"]]["status"] != "confirmed"]
        if unconfirmed:
            actions.append(f"Recovery legs {', '.join(unconfirmed)} are scenario routes. Confirm carrier "
                           "capacity and port handling for aluminum before relying on them.")
        delta_km = new_km - base_km
        if delta_km > 0:
            actions.append(f"The recovery route is {delta_km:,.0f} km longer, which implies a longer "
                           "lead time; re-check delivery schedules at downstream plants.")
        elif delta_km < 0:
            actions.append(f"The recovery route is {-delta_km:,.0f} km shorter, but it was not the "
                           "preferred route under the current objective. Check why before switching "
                           "(risk ΣV changes from {:.1f} to {:.1f}).".format(base_risk, new_risk))
        else:
            actions.append("Route length is unchanged; re-check capacity on the recovery legs.")

    routes_df = pd.DataFrame(routes, columns=["_uv", "Edge", "Route", "Mode", "km", "Effect"]).drop(columns="_uv")
    return {"headline": headline, "facilities": pd.DataFrame(facilities), "routes": routes_df,
            "stranded": stranded, "actions": actions, "base_km": base_km, "new_km": new_km,
            "base_risk": base_risk, "new_risk": new_risk, "n_cut": len(cut),
            "n_downstream": len(downstream), "plants_cut": plants_cut,
            "cut_ids": {n for n in downstream if n not in reach_src}}


def report_markdown(G, disrupted, rep, route_by) -> str:
    lines = [f"# Recovery report: {G.nodes[disrupted]['name']} offline", "",
             f"Routing objective: {route_by}", "", f"**Assessment:** {rep['headline']}", "",
             "## Downstream facilities"]
    lines += [f"- {r.Facility} ({r.Type}). {r.Status}: {r.Detail}" for r in rep["facilities"].itertuples()] or ["- none"]
    lines += ["", "## Impacted transit routes"]
    lines += [f"- {r.Edge} {r.Route} ({r.Mode}, {r.km} km). {r.Effect}" for r in rep["routes"].itertuples()] or ["- none"]
    if rep["stranded"]:
        lines += ["", "## Stranded upstream", *[f"- {s}" for s in rep["stranded"]]]
    lines += ["", "## Recommended actions", *[f"{i}. {a}" for i, a in enumerate(rep["actions"], 1)]]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Link chart (abstract relationship graph)
# --------------------------------------------------------------------------
def link_chart(G, result, disrupted):
    # Layered top-to-bottom layout: one row per topological generation
    pos = {}
    for depth, layer in enumerate(nx.topological_generations(G)):
        layer = sorted(layer, key=lambda n: G.nodes[n]["name"])
        for i, n in enumerate(layer):
            pos[n] = ((i - (len(layer) - 1) / 2) * 1.6, -depth)
    n_rows = -min(y for _, y in pos.values()) + 1

    fig, ax = plt.subplots(figsize=(6.4, max(6.2, n_rows * 0.68)), dpi=150)
    bg = "#0d1117"
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    for state, width, style, z in (("idle", 1.0, "solid", 1), ("active", 2.6, "solid", 3),
                                   ("severed", 2.0, "dashed", 2)):
        es = [(u, v) for u, v in G.edges if edge_state(u, v, result) == state]
        if es:
            nx.draw_networkx_edges(G, pos, edgelist=es, ax=ax, edge_color=COLORS[state],
                                   width=width, style=style, arrows=True, arrowsize=9,
                                   arrowstyle="-|>", node_size=260, alpha=0.95)

    fills, edges_c, sizes = [], [], []
    for n in G:
        s = node_state(n, result, disrupted)
        fills.append({"offline": COLORS["severed"], "cut_off": bg, "active": COLORS["active"],
                      "idle": "#1f2937"}[s] if not G.nodes[n]["sanctions"] else COLORS["sanction"])
        edges_c.append(COLORS["severed"] if s in ("offline", "cut_off") else
                       COLORS["active"] if s == "active" else "#6b7280")
        sizes.append(300 if s == "offline" else 200)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_color=fills, edgecolors=edges_c,
                           linewidths=1.6, node_size=sizes)

    for n, (x, y) in pos.items():
        s = node_state(n, result, disrupted)
        ax.text(x, y - 0.2, textwrap.fill(G.nodes[n]["name"].split(" - ")[0], 20), ha="center", va="top",
                fontsize=6.8, family="sans-serif", zorder=5,
                color="#f87171" if s in ("offline", "cut_off") else "#c9d1d9",
                bbox=dict(boxstyle="round,pad=0.25", facecolor=bg, edgecolor="none", alpha=0.92))

    xs = [p[0] for p in pos.values()]
    ax.set_xlim(min(xs) - 1.1, max(xs) + 1.1)
    ax.set_ylim(-n_rows + 0.35, 0.45)
    ax.axis("off")
    fig.tight_layout(pad=0.2)
    return fig


# --------------------------------------------------------------------------
# Sidebar controls
# --------------------------------------------------------------------------
with st.sidebar:
    st.header("Disruption controls")
    _nodes = pd.read_csv(DATA / "nodes.csv", usecols=["node_id", "node_name"])
    labels = dict(zip(_nodes["node_id"], _nodes["node_name"]))
    choice = st.selectbox("Facility or port to shut down", ["None"] + list(labels),
                          format_func=lambda k: "None" if k == "None" else labels[k], index=0)
    disrupted_node = None if choice == "None" else choice

    route_by = st.radio("Route by", list(ROUTE_WEIGHTS), index=0, horizontal=True,
                        help="Shortest distance picks the fewest km; Lowest risk picks the "
                             "route with the smallest total edge vulnerability (V).")

    with st.expander("Severity weighting", expanded=False):
        damage_w = st.slider(
            "Economic damage weight", 0.20, 0.80, float(DAMAGE_WEIGHT), 0.05,
            help="Humanitarian weight = 1 − damage weight. The severity analysis "
                 "tests 20/80 to 80/20.")
        death_w = st.slider(
            "Deaths share of humanitarian", 0.10, 0.90, float(DEATH_WEIGHT), 0.05,
            help="Affected share = 1 − deaths share.")
        st.caption(f"Severity = {damage_w:.2f}·damage + {1 - damage_w:.2f}·humanitarian · "
                   f"humanitarian = {death_w:.2f}·deaths + {1 - death_w:.2f}·affected. "
                   f"Project default (natural_disaster_calculation.py): damage "
                   f"{DAMAGE_WEIGHT:.2f}, deaths {DEATH_WEIGHT:.2f}.")

G, meta = build_graph(damage_w, death_w)
SRC, DST = endpoints(G)
WEIGHT = ROUTE_WEIGHTS[route_by]
baseline = simulate(G, None, SRC, DST, WEIGHT)
result = simulate(G, disrupted_node, SRC, DST, WEIGHT)
if disrupted_node and result["path"] and result["path"] == baseline["path"]:
    result["status"] = "Unaffected"
name = lambda n: G.nodes[n]["name"]

report = None
if disrupted_node:
    report = recovery_report(G, disrupted_node, SRC, DST, result, baseline, WEIGHT)
    result["cut_off"] = report["cut_ids"]

    STATUS_CLASS_SB = {"Unaffected": "status-ok", "Rerouted": "status-warn", "Severed": "status-bad"}
    with st.sidebar:
        st.divider()
        st.header("Recovery report")
        st.markdown(f"<div class='status {STATUS_CLASS_SB[result['status']]}'>{result['status']}</div>",
                    unsafe_allow_html=True)
        st.caption(report["headline"])
        st.markdown(f"{report['n_cut']} of {report['n_downstream']} downstream facilities lose supply. "
                    f"{len(report['routes'])} transport legs change state.")
        if report["plants_cut"]:
            st.markdown("**Assembly plants without supply:** " + ", ".join(report["plants_cut"]))

# --------------------------------------------------------------------------
# Header & KPI strip
# --------------------------------------------------------------------------
STATUS_CLASS = {"Operational": "status-ok", "Unaffected": "status-ok", "Rerouted": "status-warn",
                "Severed": "status-bad"}
chip_cls = STATUS_CLASS[result["status"]]
st.markdown(
    f"""<div class='app-header'>
          <div><div class='app-title'>Aluminum supply chain disruption model</div>
               <div class='app-sub'>{name(SRC)} to {name(DST)}, {G.number_of_nodes()} facilities and
               {G.number_of_edges()} transport legs</div></div>
          <div class='status {chip_cls}'>{result['status']}<span>{(': ' + name(disrupted_node).split(' - ')[0] + ' offline') if disrupted_node else ''}</span></div>
        </div>""",
    unsafe_allow_html=True,
)

ports_on_path = [name(n) for n in result["path"] if n not in set.intersection(
    *(set(a["path"]) for a in (baseline["alternatives"] or [{"path": result["path"]}])))]
km_now = sum(G.edges[e]["distance_km"] for e in result["path_edges"]) if result["path"] else None
km_base = sum(G.edges[e]["distance_km"] for e in baseline["path_edges"])
risk_now = sum(G.edges[e]["vulnerability"] for e in result["path_edges"]) if result["path"] else None


def kpi(label, value, delta=""):
    return (f"<div class='kpi'><div class='kpi-label'>{label}</div>"
            f"<div class='kpi-value'>{value}</div><div class='kpi-delta'>{delta}</div></div>")


st.markdown(
    "<div class='kpi-row'>"
    + kpi("Active route via", ", ".join(p.split(" - ")[0] for p in ports_on_path) or ("None" if not result["path"] else "Single lane"))
    + kpi("Route distance", f"{km_now:,.0f} km" if km_now else "No route",
          f"{km_now - km_base:+,.0f} km against the normal route" if km_now and disrupted_node else "Normal route")
    + kpi("Route risk (ΣV)", f"{risk_now:.1f}" if risk_now is not None else "No route",
          "Sum of leg vulnerability, 0 to 100 each")
    + kpi("Offline facility exposure",
          f"L {result['likelihood']:.2f}, S {result['impact']:.1f}" if disrupted_node else "None offline",
          "Likelihood and mean severity")
    + kpi("Facilities cut off",
          f"{report['n_cut']} / {report['n_downstream']}" if report else "0",
          "Downstream facilities without supply")
    + "</div>",
    unsafe_allow_html=True,
)

if st.get_option("theme.base") != "dark":
    st.caption("Tables stay light until Streamlit starts in dark mode: "
               "`streamlit run streamlit/streamlit.py --theme.base dark`.")

missing_pos = [name(n) for n in G if G.nodes[n]["pos"] is None]
if missing_pos:
    st.warning("No coordinates for: " + ", ".join(missing_pos) +
               ". Add latitude and longitude in data/nodes.csv.")
elif meta["n_approx"]:
    st.caption(f"{meta['n_approx']} of {G.number_of_nodes()} map positions are approximate "
               "(see the notes column in nodes.csv).")

flagged = [n for n in G if G.nodes[n]["sanctions"]]
if flagged:
    st.error("Possible sanctions-list name match: " + ", ".join(name(n) for n in flagged) +
             ". Details are under Scoring details.")

# --------------------------------------------------------------------------
# Split screen: geographic map | link chart
# --------------------------------------------------------------------------
col_map, col_graph = st.columns([1.35, 1], gap="medium")

with col_map:
    st.markdown("<div class='panel-title'>Map</div>", unsafe_allow_html=True)

    # OpenStreetMap needs no key; a CSS filter darkens it to match the dashboard.
    # CARTO's dark style requires a free key (carto.com/basemaps/apikey) via CARTO_API_KEY.
    _carto_key = os.environ.get("CARTO_API_KEY")
    if _carto_key:
        m = folium.Map(location=[15.0, -70.0], zoom_start=3, zoom_control=True,
                       tiles=f"https://basemaps.cartocdn.com/rastertiles/dark_all/{{z}}/{{x}}/{{y}}.png?key={_carto_key}",
                       attr="&copy; OpenStreetMap contributors &copy; CARTO")
    else:
        m = folium.Map(location=[15.0, -70.0], zoom_start=3, tiles="OpenStreetMap", zoom_control=True)
        m.get_root().header.add_child(folium.Element(
            "<style>.leaflet-tile-pane{filter:invert(1) hue-rotate(180deg) brightness(.9) "
            "contrast(.85) saturate(.5);} .leaflet-container{background:#0d1117;}</style>"))

    for u, v, d in G.edges(data=True):
        pu, pv = G.nodes[u]["pos"], G.nodes[v]["pos"]
        if pu is None or pv is None:
            continue
        state = edge_state(u, v, result)
        folium.PolyLine(
            [pu, pv], color=COLORS[state],
            weight={"active": 4, "severed": 3, "idle": 2}[state],
            opacity=0.95 if state != "idle" else 0.6,
            dash_array="6 6" if state == "severed" else None,
            tooltip=(f"<b>{d['edge_id']} · {name(u)} → {name(v)}</b><br>{d['material']} · "
                     f"{d['transport']} · {d['distance_km']:,.0f} km<br>Connection: {d['status']}"
                     f"<br>{d['events']:,} recorded disasters along route"
                     f"<br>Vulnerability {d['vulnerability']:.1f} of 100. <b>{state.capitalize()}</b>"),
        ).add_to(m)

    for n, d in G.nodes(data=True):
        if d["pos"] is None:
            continue
        s = node_state(n, result, disrupted_node)
        fill = (COLORS["sanction"] if d["sanctions"] else
                {"offline": COLORS["severed"], "cut_off": "#0d1117",
                 "active": COLORS["active"], "idle": COLORS["node"]}[s])
        folium.CircleMarker(
            location=d["pos"], radius=9 if s == "offline" else 6,
            color=COLORS["severed"] if s in ("offline", "cut_off") else "#0d1117",
            weight=2, fill=True, fill_color=fill, fill_opacity=1,
            tooltip=f"{d['name']}: {s.replace('_', ' ')}",
            popup=folium.Popup(
                f"<b>{d['name']}</b><br>{d['ftype']} · {d['company']}<br>{d['info']}<br>"
                f"Verification: {str(d['verification']).replace('_', ' ')}<br>"
                f"Status: <b>{s.replace('_', ' ').capitalize()}</b><br>"
                f"{d['events']:,} recorded disasters · Likelihood {d['likelihood']:.2f} · "
                f"Mean severity {d['severity']:.1f} · Vulnerability {d['vulnerability']:.1f}"
                + ("<br><i>Approximate location</i>" if d["approx"] else "")
                + (f"<br><b>Sanctions screen:</b> {d['sanctions']}" if d["sanctions"] else ""),
                max_width=300,
            ),
        ).add_to(m)

    st_folium(m, height=600, use_container_width=True, returned_objects=[])

with col_graph:
    st.markdown("<div class='panel-title'>Network</div>", unsafe_allow_html=True)
    fig = link_chart(G, result, disrupted_node)
    st.pyplot(fig, use_container_width=True)
    plt.close(fig)

st.markdown(
    f"<div class='legend'>"
    f"<span><i class='sw' style='background:{COLORS['active']}'></i>Route in use</span>"
    f"<span><i class='sw' style='background:{COLORS['severed']}'></i>Offline or severed</span>"
    f"<span><i class='sw' style='background:{COLORS['idle']}'></i>Available, not in use</span>"
    f"<span><i class='sw' style='background:{COLORS['sanction']}'></i>Sanctions-list name match</span>"
    f"<span><i class='ring'></i>Cut off from supply</span></div>",
    unsafe_allow_html=True,
)

# --------------------------------------------------------------------------
# Recovery report
# --------------------------------------------------------------------------
if report:
    with st.expander(f"Recovery report: {name(disrupted_node)} offline", expanded=True):
        st.markdown(report["headline"])

        r1, r2 = st.columns(2)
        with r1:
            st.markdown("<div class='panel-title'>Downstream facilities</div>", unsafe_allow_html=True)
            if len(report["facilities"]):
                st.dataframe(report["facilities"], hide_index=True, use_container_width=True)
            else:
                st.caption("Nothing is downstream of this facility.")
        with r2:
            st.markdown("<div class='panel-title'>Affected transport legs</div>", unsafe_allow_html=True)
            st.dataframe(report["routes"], hide_index=True, use_container_width=True)

        if report["stranded"]:
            st.markdown("**Stranded upstream:** " + ", ".join(report["stranded"]))

        st.markdown("<div class='panel-title'>Recommended actions</div>", unsafe_allow_html=True)
        st.markdown("\n".join(f"{i}. {a}" for i, a in enumerate(report["actions"], 1)))

        st.download_button("Download report (.md)",
                           report_markdown(G, disrupted_node, report, route_by),
                           file_name=f"recovery_report_{disrupted_node}.md", mime="text/markdown")

# --------------------------------------------------------------------------
# Alternative routes
# --------------------------------------------------------------------------
alts = result["alternatives"]
with st.expander(f"Available routes ({len(alts)})", expanded=not disrupted_node):
    if alts:
        chosen = tuple(result["path"])
        shared = set.intersection(*(set(a["path"]) for a in alts))   # stops every route uses
        st.dataframe(pd.DataFrame([
            {
                "In use": "Yes" if tuple(a["path"]) == chosen else "",
                "Via": " → ".join(name(n) for n in a["path"] if n not in shared) or "only route",
                "Legs": len(a["path"]) - 1,
                "Total km": round(a["km"]),
                "Total risk (ΣV)": round(a["risk"], 1),
                "Worst leg (max V)": round(a["max_v"], 1),
                "Unconfirmed legs": a["scenario_legs"],
            }
            for a in sorted(alts, key=lambda a: a["km"] if route_by == "Shortest distance" else a["risk"])
        ]), hide_index=True, use_container_width=True)
    else:
        st.caption("No route remains. This facility is a single point of failure.")

# --------------------------------------------------------------------------
# Robustness: every single-facility shutdown
# --------------------------------------------------------------------------
rob = robustness_table(G, SRC, DST, WEIGHT)
spof = rob[rob["Outcome"] == "Severed"]
with st.expander(f"Robustness: {len(spof)} of {len(rob)} facilities are single points of failure"):
    st.caption(
        f"Each facility is shut down on its own and the best remaining route is recalculated "
        f"({route_by.lower()}). Δ values compare against the undisrupted route. "
        "Severed = no supply path to the final assembly plant remains."
    )
    view = rob.assign(**{"Offline now": rob["_id"].map(lambda i: "Yes" if i == disrupted_node else "")})
    st.dataframe(view.drop(columns="_id"), hide_index=True, use_container_width=True)
    c1, c2, c3 = st.columns(3)
    for col, label in ((c1, "Severed"), (c2, "Rerouted"), (c3, "Unaffected")):
        names = rob.loc[rob["Outcome"] == label, "Facility"].map(lambda x: x.split(" - ")[0])
        col.markdown(f"**{label} ({len(names)})**")
        col.caption(", ".join(names) or "none")

# --------------------------------------------------------------------------
# Severity analysis (severity_analysis.py, current weights as baseline)
# --------------------------------------------------------------------------
with st.expander("Severity weighting sensitivity"):
    an = run_analysis(damage_w, death_w)
    hb, ob = an["human_base"], an["overall_base"]

    st.caption(
        f"{an['n_records']:,} disasters (Americas, natural, 2000–2025) · "
        f"{an['n_complete']:,} with a complete severity score · baseline = current sidebar weights "
        f"({ob}, {hb}). Baseline matches the production score to within {an['max_diff']:.2g} points."
    )

    def mark(table):
        return table.assign(model=table["model"].where(
            ~table["model"].isin([hb, ob]), table["model"] + " (current)"))

    t1, t2, t3, t4 = st.tabs(["Overall weights", "Humanitarian split",
                              "Top disasters", "Imputation check"])
    with t1:
        st.markdown("**Top-100 overlap with the current model** (humanitarian % / damage %)")
        st.dataframe(mark(an["o_overlap"]).round(1), hide_index=True, use_container_width=True)
        st.markdown("**Spearman rank correlations**")
        st.dataframe(an["o_corr"].round(3), use_container_width=True)
        st.caption(f"{an['stable']} disasters stay in the top 100 under every weighting.")
    with t2:
        st.markdown("**Top-100 overlap with the current deaths/affected split**")
        st.dataframe(mark(an["h_overlap"]).round(1), hide_index=True, use_container_width=True)
        st.markdown("**Spearman rank correlations**")
        st.dataframe(an["h_corr"].round(3), use_container_width=True)
        st.markdown(f"**Humanitarian vs reported damage** ({an['n_damage']:,} records "
                    "with positive reported damage)")
        c1, c2 = st.columns(2)
        c1.dataframe(mark(an["h_damage"]).round(3), hide_index=True, use_container_width=True)
        c2.dataframe(an["h_by_type"].round(3), hide_index=True, use_container_width=True)
    with t3:
        st.markdown("**Ten most severe disasters under the current weights**")
        st.dataframe(an["top"].round(1), hide_index=True, use_container_width=True)
    with t4:
        st.markdown(f"**Top-100 overlap using only fully reported records** "
                    f"({an['n_reported']:,} records, no imputed values)")
        st.dataframe(mark(an["r_overlap"]).round(1), hide_index=True, use_container_width=True)
        st.caption(f"{an['imputed_in_top100']} of the current top 100 have at least one "
                   "imputed impact.")

# --------------------------------------------------------------------------
# Scoring details
# --------------------------------------------------------------------------
with st.expander("Scoring details"):
    st.markdown("**Routes**")
    st.dataframe(pd.DataFrame([
        {
            "Edge": d["edge_id"], "Route": f"{name(u)} → {name(v)}", "Mode": d["transport"],
            "km": round(d["distance_km"]), "Connection": d["status"], "Places": d["n_places"],
            "Disasters": d["events"], "Mean S": round(d["severity"], 1),
            "F / yr": round(d["frequency"], 2), "L": round(d["likelihood"], 3),
            "Hazard (S×L)": round(d["hazard"], 1), "Dist. factor": round(d["dist_factor"], 3),
            "V": round(d["vulnerability"], 1), "State": edge_state(u, v, result).title(),
        }
        for u, v, d in G.edges(data=True)
    ]), hide_index=True, use_container_width=True)

    st.markdown("**Facilities**")
    st.dataframe(pd.DataFrame([
        {
            "Node": n, "Facility": d["name"], "Type": d["ftype"], "Disasters": d["events"],
            "Mean S": round(d["severity"], 1), "F / yr": round(d["frequency"], 2),
            "L": round(d["likelihood"], 3), "V": round(d["vulnerability"], 1),
            "Location": "approximate" if d["approx"] else "nodes.csv",
        }
        for n, d in G.nodes(data=True)
    ]), hide_index=True, use_container_width=True)

    if disrupted_node:
        d = G.nodes[disrupted_node]
        ev = match_disasters(meta["disasters"], d["country"], d["region"], d["city"])
        st.markdown(f"**Most severe recorded disasters matched to {d['name']}**")
        if len(ev):
            cols = ["DisNo.", "Source", "Disaster Type", "Location", "Start Year",
                    "death_score", "affected_score", "damage_score", "severity_score"]
            st.dataframe(ev.nlargest(10, "severity_score")[cols].round(1),
                         hide_index=True, use_container_width=True)
        else:
            st.caption("No matching disaster records.")

    sdn = load_sanctions()
    if len(sdn):
        route_countries = {norm_country(G.nodes[n]["country"]) for n in G}
        for v in pd.read_csv(DATA / "edges.csv", usecols=["countries_visited"])["countries_visited"].dropna():
            route_countries |= {norm_country(re.sub(r"\(.*?\)", "", x)) for x in re.split(r"[;,|/]", v) if x.strip()}
        by_country = (sdn[sdn["country"].map(norm_country).isin(route_countries)]
                      .groupby("country")["ent_num"].nunique()
                      .rename("SDN entries").sort_values(ascending=False).reset_index())
        st.markdown("**Trade restrictions:** OFAC SDN entries with an address in a route country")
        st.dataframe(by_country, hide_index=True, use_container_width=True)

    st.caption(
        f"{meta['n_scored']:,} of {meta['n_total']:,} disasters have a severity score "
        "(the rest lack damage data that could be imputed). "
        "Node V = mean S × L · Edge V = mean S × L × log10(1+km) / log10(1+longest km) · L = F/(1+F). "
        "Distance scaling is logarithmic: longer routes score higher, but a 6,200 km route scores "
        "about 1.2× a 1,500 km route, not 4×."
    )
