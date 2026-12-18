# Node to Self

**Geospatial vulnerability modeling of a critical U.S. supply chain**

Virginia Tech Capstone, Fall 2026, prepared for **Noblis**

Team: Jaden Pathammavong · Artem Belikin · Lily Ehler

![Dashboard overview during the Gulf Coast hurricane scenario](docs/dashboard_hurricane.png)

---

## Overview

Node to Self is a reproducible framework for finding where a supply chain is most exposed to natural disasters and what happens when part of it fails.

We applied it to the **aluminum supply chain behind the F-35**. The chain starts with bauxite mined at Juruti in Brazil. The bauxite is refined and smelted at the Alumar complex in São Luís, shipped to the U.S. Gulf Coast, rolled into aerospace plate, and delivered to **Lockheed Martin's F-35 final assembly plant in Fort Worth, Texas**.

The framework:

1. **Combines disaster records** from EM-DAT (international) and Brazil's Atlas Digital de Desastres into a single dataset.
2. **Scores each disaster's severity** from economic damage, deaths and people affected.
3. **Matches disasters** to each facility (node) and transport leg (edge) in the supply chain.
4. **Ranks every node and edge** by a vulnerability score that combines how severe and how frequent its nearby disasters are.
5. **Simulates disruptions** in an interactive Streamlit dashboard. You can close facilities or hazard zones, then see which plants keep their supply and how routes change.

---

## Important: real and illustrative data

This repository contains two separate datasets. Please read this before using any numbers.

| | Real project data | Illustrative dashboard data |
|---|---|---|
| **Location** | `data/` | `streamlit/mockdata/` |
| **Network** | 12 researched facilities, 13 transport legs | The same 12 and 13, **plus 21 invented facilities and 37 invented legs** |
| **Disasters** | EM-DAT and Atlas Digital records | **242 invented disaster records**, 8 invented hazard zones |
| **Used by** | `full_dataset.py`, `main.py`, `severity_analysis.py` | `streamlit/dashboard.py` |

The dashboard runs **only** on the illustrative data. Its purpose is to show how the finished tool behaves on a full network with alternative sources, ports and assembly plants.

The added facilities are placed at real towns and ports, but their roles, flows, contracts and disaster records are invented. **Vulnerability scores, route distances and route-risk values shown in the dashboard are illustrative and are not findings.** Results based on real data come from `main.py`.

---

## Repository structure

```
NodetoSelf/
├── data/                              Real inputs and outputs
│   ├── nodes.csv                      Researched facilities (supply chain nodes)
│   ├── edges.csv                      Researched transport legs (supply chain edges)
│   ├── emdat.xlsx                     EM-DAT disaster records (see Data sources)
│   ├── brazil.xlsx                    Atlas Digital de Desastres no Brasil records
│   ├── combined_disasters.csv         Output of full_dataset.py
│   └── sdn.csv, add.csv,              OFAC sanctions list files from early exploration;
│       sdn_with_addresses.csv         not used by the current pipeline
│
├── full_dataset.py                    Step 1: build combined_disasters.csv
├── natural_disaster_calculation.py    Step 2: disaster severity scoring
├── main.py                            Step 3: match disasters and score vulnerability
├── severity_analysis.py               Sensitivity analysis of the severity weights
├── simple_vulnerability_table_svg.py  Renders the vulnerability ranking as an SVG table
│
├── streamlit/
│   ├── dashboard.py                   Interactive dashboard
│   └── mockdata/
│       ├── build_mockdata.py          Regenerates the illustrative dataset
│       ├── nodes.csv, edges.csv       Illustrative network (33 facilities, 50 legs)
│       ├── disasters.csv              Illustrative disaster records
│       ├── hazard_zones.geojson       Illustrative hazard zones
│       └── scenarios.csv              Preset disruption scenarios
│
├── data_dictionary_updated.md         Field definitions, assumptions and status codes
├── Testing.py                         Environment check
└── requirements.txt                   Python dependencies
```

---

## Installation

**Requirements:** Python 3.10 or later, and Git.

```bash
git clone https://github.com/japath59/NodetoSelf.git
cd NodetoSelf

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python Testing.py          # prints "Everything is Working!" if the environment is ready
```

GeoPandas depends on compiled geospatial libraries. If `pip install` fails on Windows, install GeoPandas through conda (`conda install -c conda-forge geopandas`), then run `pip install -r requirements.txt` again.

---

## Running the project

### Option A: launch the dashboard

```bash
streamlit run streamlit/dashboard.py
```

The dashboard opens in your browser at `http://localhost:8501`. It reads the illustrative data in `streamlit/mockdata/` and needs no other preparation.

### Option B: run the analysis on the real data

Run the steps in order from the repository root:

```bash
python full_dataset.py                    # 1. Combine EM-DAT and Atlas Digital into data/combined_disasters.csv
python main.py                            # 2. Score disasters, match them, rank nodes and edges
python simple_vulnerability_table_svg.py  # 3. (Optional) Render the ranking as vulnerability_table.svg
python severity_analysis.py               # 4. (Optional) Print the severity-weight sensitivity report
```

| Step | Output |
|---|---|
| `full_dataset.py` | `data/combined_disasters.csv` |
| `main.py` | `data/scored_disasters.csv`, `data/nodes_vulnerability.csv`, `data/edges_vulnerability.csv`, `data/node_summary.csv`, `data/edge_summary.csv`, plus a ranking printed to the console |
| `simple_vulnerability_table_svg.py` | `vulnerability_table.svg` (needs the outputs of `main.py`) |
| `severity_analysis.py` | A sensitivity report printed to the console |

`full_dataset.py` converts Brazilian real to U.S. dollars using annual exchange rates from the Banco Central do Brasil API, so the first run needs an internet connection. To run offline, place a file at `data/exchange_rates.csv` with the columns `year,brl_per_usd`.

### Option C: regenerate the illustrative data

```bash
python streamlit/mockdata/build_mockdata.py
```

This rebuilds every file in `streamlit/mockdata/` from the real nodes and edges in `data/`, using a fixed random seed so the result is reproducible.

---

## Methodology

The full derivation is in the final report. In summary:

### 1. Disaster severity

Each impact is placed on a 0–100 logarithmic scale, so a single catastrophic event does not dominate the scale:

```
norm(x) = 100 × ln(1 + x) / ln(1 + max x)
```

The three impacts are then combined:

```
S = 0.75 × Damage + 0.25 × (0.70 × Deaths + 0.30 × Affected)
```

Missing impact values are filled with medians from records of the same source, disaster type, country and five-year period. The analysis covers natural disasters in the Americas from 2000 to 2025.

### 2. Matching disasters to the supply chain

- **`main.py`** matches disasters to facilities and routes by place name: country, state or region, and city, including the cities along each transport route.
- **The dashboard** matches by distance. A disaster counts toward a facility within **100 km** and toward a transport leg within **50 km** of its path. It uses a GeoPandas spatial join.

### 3. Vulnerability

For each node or edge, with *N* matched disasters:

```
F = N / (Y_last − Y_first + 1)          frequency, in events per year
V = mean S × F / (1 + F)                vulnerability
```

A location is vulnerable when the disasters near it are both **severe** (high S) and **frequent** (high F).

### 4. Disruption simulation (dashboard)

The supply chain is modeled as a directed NetworkX graph. When a scenario closes facilities or legs, the dashboard removes them and recalculates each assembly plant's route. The route search starts from every bauxite mine, so each plant gets the best available mine. The **Route by** setting controls how a route is chosen:

| Setting | A route is chosen by |
|---|---|
| **Lowest risk** (default) | The smallest sum of leg vulnerability V |
| **Contracted first** | Distance, with each leg outside the plant's contracted route counted at 10 times its length |
| **Shortest distance** | Total kilometers |

**Route risk (ΣV)** is the sum of V along a plant's route. The dashboard's KPI shows this value averaged across the assembly plants that still have a route.

---

## Using the dashboard

### Sidebar
- **Pages:** Overview, Analysis and Data.
- **Disruption scenario:** six presets (Gulf Coast hurricane, Port of Itaqui closure, Guyana export restriction, Mississippi low water, Amazon flooding, St. Lawrence freeze-up) or a custom shutdown of any facilities.
- **Route by:** the routing rule described above.
- **Map layers:** show or hide hazard zones and individual disaster records.
- **Severity weighting:** adjust the damage weight and the deaths share to test how sensitive the results are.

### Overview
The header shows the network status: Operational, Rerouted, Partially severed or Severed. Below it, five KPI cards show plants supplied, facilities and legs offline, mean route distance, mean route risk and facilities cut off. Under those are an interactive map and a left-to-right network diagram. Click any zone, facility or leg on the map to see its details.

| Map and network colors | Meaning |
|---|---|
| Green line or dot | On a route in use |
| Grey line | Available leg, not in use |
| Light blue dot (map) or grey dot (network) | Facility available but not on any current route |
| Red dashed line | Leg closed or severed |
| Solid red dot | Facility offline: hit directly by the disruption |
| Red outline, dark center | Facility cut off: undamaged, but no supply can reach it or leave it |

### Analysis
- **Recovery report:** each plant's new route and its change in distance and risk, the affected legs, and recommended actions.
- **Hazard exposure:** facilities inside each hazard zone, legs crossing it, and the kilometers inside it.
- **Robustness:** closes each facility one at a time and reports whether every plant is still supplied.
- **Scoring details:** N, mean S, F/(1+F) and V for every facility and leg.

### Data
Summary counts of real, illustrative and user-added data, with full tables of each input. You can add facilities and legs with forms, or upload CSVs of facilities, legs or disasters (templates are provided). New rows are checked for unknown IDs, duplicates, coordinates out of range, years outside 2000–2025, and loops. They are saved separately to `streamlit/mockdata/user_*.csv` and never overwrite the generated files. **Remove all added data** restores the original state.

---

## Configuration notes

- **Severity weights.** `DAMAGE_WEIGHT = 0.75` and `DEATH_WEIGHT = 0.70` are set at the top of `natural_disaster_calculation.py` and match the final report. `main.py` and `severity_analysis.py` use them by default. The dashboard starts from the same values, and its sidebar sliders let users change them.
- **Zero damage.** In `full_dataset.py`, `ZERO_DAMAGE_IS_MISSING = True` treats Atlas records with zero recorded damage as missing, so they can be imputed.
- **Hazard zone likelihoods** in the dashboard (for example, "annual likelihood 45%") are illustrative values set in `build_mockdata.py`. They are shown for context only and do not enter any score.

Field definitions, status codes (`confirmed`, `historical`, `assumed`) and the matching rules are documented in [`data_dictionary_updated.md`](data_dictionary_updated.md).

---

## Data sources

| Source | Used for | Notes |
|---|---|---|
| **EM-DAT**, the International Disaster Database (CRED, UCLouvain) | International disaster records | Free for non-commercial use with registration at [emdat.be](https://www.emdat.be). Check EM-DAT's terms before redistributing the raw file. |
| **Atlas Digital de Desastres no Brasil** | Brazilian municipal disaster records | Original BRL values, converted to USD and inflation-adjusted in `full_dataset.py` |
| **Banco Central do Brasil**, SGS series 3694 | Annual BRL per USD exchange rates | Downloaded automatically by `full_dataset.py` |
| Company, port and government publications | Facilities and transport connections | Each record in `data/nodes.csv` and `data/edges.csv` has a `source_url` |

---

## Limitations

- **Reporting bias.** Disaster databases record some regions and periods more completely than others, and EM-DAT only includes events above minimum impact thresholds. Fewer records does not always mean less exposure.
- **Imputed impacts.** About a third of impact values, and more than half of damage values, are imputed.
- **Assumed connections.** Several links in the researched chain, including the export and receiving ports, are assumed rather than confirmed. See `connection_status` in `data/edges.csv`.
- **Frequency formula.** F divides by the span of years with recorded events, so a location with a single event gets F = 1. A fixed observation window would compare locations more evenly.
- **Natural disasters only.** Geopolitical and economic disruptions appear only as illustrative dashboard scenarios and are not scored.
- **No capacity or volume.** Routes are checked for connectivity, not for whether they can carry the required volume.
- **Relative scores.** Vulnerability scores rank locations against each other. They are not validated disruption probabilities.

---

## Future work

- Replace the illustrative alternatives with verified suppliers and transport connections, including capacity and volume.
- Validate the rankings against an observable measure of disruption, such as days of shipment delay.
- Host the dashboard on a cloud platform (AWS or Azure) with a secure spatial database (for example, PostgreSQL with PostGIS), sign-in and role-based access.
- Automate data collection with an agentic AI pipeline that finds facilities, routes and new disaster records, with analyst review before scoring.
- Extend the framework to other critical materials and to geopolitical and economic disruptions.

---

## Acknowledgments

We thank **Dana McCarren, Brooke Brown and Rich Jacques of Noblis** for sponsoring this project and for their guidance throughout, and our faculty coach for advising the team.

## License and use

Prepared for Noblis as part of the Virginia Tech Capstone program. Please contact the team before reusing or redistributing this code or data.
