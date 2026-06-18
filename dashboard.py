"""
Swindon Borough Council — Fuel Poverty Dashboard
Cluster 0 Focus | 2026

Run from project root:
    conda activate ds
    python dashboard.py
Open: http://127.0.0.1:8050
"""

import pandas as pd
import numpy as np
import dash
from dash import dcc, html, Input, Output, callback
import dash_bootstrap_components as dbc
import plotly.express as px
import plotly.graph_objects as go

# ── CONFIG ────────────────────────────────────────────────────────────────────
DATA_PATH    = "data/Swindon Insight Lab- Data.xlsx"
SHEET        = "Swindon Insight Lab- Features"
HH_SIZE      = 2.4    # average persons per household (UK)
FP_SHORTFALL = 400    # £ average annual shortfall to exit fuel poverty

CC = {0: "#E63946", 1: "#2A9D8F", 2: "#E9C46A", 3: "#457B9D"}
TIER_C = {
    "Immediate":    "#2A9D8F",
    "Low-Cost":     "#457B9D",
    "Grant-Funded": "#F4A261",
    "Capital":      "#E63946",
}

# ── DATA ──────────────────────────────────────────────────────────────────────
df = pd.read_excel(DATA_PATH, sheet_name=SHEET)
c0 = df[df["Cluster"] == 0].copy().reset_index(drop=True)

c0["households"]   = (c0["pop_total"] / HH_SIZE).round(0).astype(int)
c0["fuel_poor_hh"] = (c0["Households in Fuel Poverty"] * c0["households"]).round(0).astype(int)

df["FP_pct"]  = (df["Households in Fuel Poverty"] * 100).round(1)
df["CLabel"]  = df["Cluster"].map({
    0: "Cluster 0 — Our Focus", 1: "Cluster 1",
    2: "Cluster 2",             3: "Cluster 3",
})

TOTAL_HH   = int(c0["households"].sum())
FUEL_POOR  = int(c0["fuel_poor_hh"].sum())
FP_RATE_C0 = round(c0["Households in Fuel Poverty"].mean() * 100, 1)
FP_RATE_SW = round(df["Households in Fuel Poverty"].mean() * 100, 1)

# ── PRE-COMPUTE RADAR NORMALISATION ──────────────────────────────────────────
RADAR_COLS = [
    ("Households in Fuel Poverty",                             "Fuel Poverty %",     100),
    ("imd_score",                                              "Deprivation",         1),
    ("census_bad_verybad_health_pct",                          "Bad Health %",        1),
    ("Prepayment electricity meters",                          "Prepayment Meters",   0.2),
    ("Social rented housing (Census 2021)",                    "Social Housing %",    100),
    ("Overcrowded housing (Census 2021)",                      "Overcrowding %",      100),
    ("Houses lacking central heating (Census 2021)",           "No Central Heating %",100),
]
for col, lbl, mult in RADAR_COLS:
    mn, mx = c0[col].min() * mult, c0[col].max() * mult
    c0[f"R_{lbl}"] = ((c0[col] * mult) - mn) / (mx - mn + 1e-9) * 100
RADAR_NORM_COLS = [f"R_{lbl}" for _, lbl, _ in RADAR_COLS]
RADAR_LABELS    = [lbl for _, lbl, _ in RADAR_COLS]

# ── VULNERABILITY INDEX ───────────────────────────────────────────────────────
vuln_raw = sum(
    (c0[col] - c0[col].mean()) / (c0[col].std() + 1e-9)
    for col, _, _ in RADAR_COLS
) / len(RADAR_COLS)
c0["vuln_score"] = vuln_raw
c0["vuln_rank"]  = c0["vuln_score"].rank(ascending=False).astype(int)

# ── 20 SOLUTIONS TABLE ────────────────────────────────────────────────────────
SOL = pd.DataFrame([
    (1,  "Smart Meter Installation",          "Immediate",     0,     0,    150,  0,   0.0),
    (2,  "Prepayment → Direct Debit Switch",  "Immediate",     0,     0,    250,  0,   0.0),
    (3,  "Warm Home Discount Enrolment",      "Immediate",     0,     0,    150,  0,   0.0),
    (4,  "Benefits & Energy Advice Visit",    "Immediate",     60,    60,   550,  0,   0.1),
    (5,  "LED Lighting Replacement",          "Low-Cost",      80,    80,   80,   50,  1.0),
    (6,  "Draught Proofing",                  "Low-Cost",      185,   100,  125,  100, 0.8),
    (7,  "Radiator Reflector Panels",         "Low-Cost",      38,    38,   40,   30,  1.0),
    (8,  "Hot Water Cylinder Jacket",         "Low-Cost",      30,    30,   65,   40,  0.5),
    (9,  "Low-Flow Showerheads",              "Low-Cost",      28,    28,   50,   20,  0.5),
    (10, "Thermostatic Radiator Valves",      "Low-Cost",      225,   140,  175,  130, 0.8),
    (11, "Loft Insulation Top-Up",            "Grant-Funded",  450,   50,   275,  300, 0.2),
    (12, "Cavity Wall Insulation",            "Grant-Funded",  850,   100,  300,  600, 0.3),
    (13, "Smart Thermostat",                  "Grant-Funded",  200,   150,  225,  200, 0.7),
    (14, "Annual Boiler Service",             "Grant-Funded",  130,   130,  115,  80,  1.1),
    (15, "Secondary Glazing",                 "Grant-Funded",  240,   125,  105,  90,  1.2),
    (16, "Community Energy Tariff Club",      "Grant-Funded",  250,   25,   275,  0,   0.1),
    (17, "Communal Solar PV (Flats)",         "Capital",       3000,  1500, 140,  280, 10.7),
    (18, "Air Source Heat Pump (Off-grid)",   "Capital",       12500, 5000, 400,  500, 12.5),
    (19, "External Wall Insulation",          "Capital",       11500, 2000, 550,  650, 3.6),
    (20, "Double Glazing",                    "Capital",       4250,  2500, 200,  220, 12.5),
], columns=["id", "name", "tier", "gross", "net", "saving", "co2_kg", "payback"])

# ── IMPACT MODEL ──────────────────────────────────────────────────────────────
# Each row: (slider_id, label, annual_saving_£, co2_kg_per_hh)
IMPACTS = [
    ("ppm",  "Prepayment → Direct Debit",  250, 0),
    ("whd",  "Warm Home Discount",          150, 0),
    ("loft", "Loft Insulation",             275, 300),
    ("wall", "Wall Insulation",             300, 600),
    ("led",  "LED + Draught Proofing",      205, 150),
    ("adv",  "Benefits & Energy Advice",    550, 0),
]
IMP_KEYS = [r[0] for r in IMPACTS]


def calc_impact(pct_vals: list[float]):
    """pct_vals: list of 0-100 values matching IMPACTS order."""
    fracs   = [v / 100 for v in pct_vals]
    saving  = sum(f * s for f, (_, _, s, _) in zip(fracs, IMPACTS))
    co2_kg  = TOTAL_HH * sum(f * co2 for f, (_, _, _, co2) in zip(fracs, IMPACTS))
    money   = TOTAL_HH * saving
    lifted  = min(FUEL_POOR, round(FUEL_POOR * min(1.0, saving / FP_SHORTFALL)))
    new_fp  = max(0.0, FP_RATE_C0 - lifted / TOTAL_HH * 100)
    bdown   = [
        (lbl, round(f * s * TOTAL_HH))
        for f, (_, lbl, s, _) in zip(fracs, IMPACTS) if f > 0
    ]
    return saving, co2_kg / 1000, money, lifted, new_fp, bdown


# ── COMPONENT HELPERS ─────────────────────────────────────────────────────────
def stat_card(value, label, color, icon=""):
    return dbc.Card(dbc.CardBody([
        html.Div(icon, style={"fontSize": "1.7rem", "lineHeight": "1"}),
        html.H3(value, className="mb-1 mt-1",
                style={"color": color, "fontWeight": "800", "fontSize": "1.6rem"}),
        html.P(label, className="mb-0 text-muted", style={"fontSize": "0.8rem"}),
    ]), className="text-center shadow-sm h-100",
       style={"borderTop": f"4px solid {color}", "borderRadius": "10px",
              "backgroundColor": "#fff"})


def section_title(text, sub=None):
    return html.Div([
        html.H5(text, className="fw-bold mb-1"),
        html.P(sub, className="text-muted mb-3", style={"fontSize": "0.85rem"}) if sub else None,
    ])


def slider_block(key, label, hint, color="#457B9D"):
    return html.Div([
        dbc.Row([
            dbc.Col(html.Label(label, style={"fontWeight": "600", "fontSize": "0.88rem"}), width=9),
            dbc.Col(html.Span("0%", id=f"lbl-{key}",
                              style={"color": color, "fontWeight": "700", "fontSize": "0.88rem"}),
                    width=3, className="text-end"),
        ], className="mb-1"),
        dcc.Slider(id=f"sl-{key}", min=0, max=100, step=5, value=0,
                   marks={0: "0%", 50: "50%", 100: "100%"},
                   tooltip={"placement": "top", "always_visible": False}),
        html.Small(hint, className="text-muted d-block mb-4",
                   style={"fontSize": "0.77rem", "lineHeight": "1.4"}),
    ])


# ── STATIC FIGURES (built once at startup) ────────────────────────────────────

# Map — all LSOAs, Cluster 0 highlighted
_map_df = df.copy()
_map_df["size_col"] = _map_df["FP_pct"].clip(lower=3)
fig_map = px.scatter_mapbox(
    _map_df, lat="LAT", lon="LONG",
    color="CLabel", size="size_col",
    hover_name="LSOA Local Name",
    hover_data={"FP_pct": True, "imd_score": True,
                "LAT": False, "LONG": False, "CLabel": False, "size_col": False},
    color_discrete_map={
        "Cluster 0 — Our Focus": CC[0],
        "Cluster 1": CC[1],
        "Cluster 2": CC[2],
        "Cluster 3": CC[3],
    },
    size_max=18, zoom=10.8,
    center={"lat": 51.568, "lon": -1.782},
    mapbox_style="open-street-map",
    labels={"FP_pct": "Fuel Poverty %", "imd_score": "Deprivation Score", "CLabel": ""},
)
fig_map.update_layout(
    height=420, margin={"r": 0, "t": 0, "l": 0, "b": 0},
    legend=dict(x=0.01, y=0.98, bgcolor="rgba(255,255,255,0.88)",
                bordercolor="#ccc", borderwidth=1, font=dict(size=11)),
)

# Comparison bar — Cluster 0 vs Swindon
_cmp_rows = []
for label, col, mult in [
    ("Fuel Poverty Rate (%)", "Households in Fuel Poverty", 100),
    ("Bad / Very Bad Health (%)", "census_bad_verybad_health_pct", 1),
    ("No Central Heating (%)", "Houses lacking central heating (Census 2021)", 100),
    ("Social Housing (%)", "Social rented housing (Census 2021)", 100),
    ("Overcrowded Homes (%)", "Overcrowded housing (Census 2021)", 100),
]:
    _cmp_rows += [
        {"Metric": label, "Group": "Cluster 0",        "Value": round(c0[col].mean() * mult, 1)},
        {"Metric": label, "Group": "Swindon Average",  "Value": round(df[col].mean() * mult, 1)},
    ]
fig_compare = px.bar(
    pd.DataFrame(_cmp_rows), x="Value", y="Metric", color="Group",
    barmode="group", orientation="h",
    color_discrete_map={"Cluster 0": CC[0], "Swindon Average": "#adb5bd"},
    labels={"Value": "%", "Metric": ""},
    title="How Cluster 0 Compares to the Rest of Swindon",
)
fig_compare.update_layout(
    height=310, margin={"t": 40, "b": 10, "l": 0, "r": 10},
    legend=dict(title="", orientation="h", y=-0.18, x=0),
    title_font_size=13,
)
fig_compare.update_traces(marker_line_width=0)

# ── LAYOUT ────────────────────────────────────────────────────────────────────
navbar = dbc.Navbar(
    dbc.Container([
        html.Span("🏠", style={"fontSize": "1.3rem", "marginRight": "8px"}),
        dbc.NavbarBrand("Swindon Fuel Poverty Dashboard",
                        style={"fontWeight": "800", "letterSpacing": "0.3px"}),
        dbc.Badge("Cluster 0 · Most Deprived", color="danger", pill=True,
                  className="ms-2 fs-6"),
    ], fluid=True),
    color="dark", dark=True,
)

# ────────────────────────────────────────────────────────────────────────────
# TAB 1 — OVERVIEW
# ────────────────────────────────────────────────────────────────────────────
tab_overview = dbc.Container([
    html.Div(className="py-3"),
    dbc.Row([
        dbc.Col(stat_card(f"{FP_RATE_C0:.1f}%",
                          "of households in fuel poverty (vs " + f"{FP_RATE_SW:.1f}% Swindon avg)",
                          CC[0], "🔥"), md=3),
        dbc.Col(stat_card(f"{FUEL_POOR:,}",
                          "households struggling to afford heat right now",
                          CC[0], "🏠"), md=3),
        dbc.Col(stat_card(f"~257",
                          "average pay-as-you-go electricity meters per neighbourhood",
                          "#E9A82A", "⚡"), md=3),
        dbc.Col(stat_card(f"41 / 80",
                          "deprivation score — Swindon's highest (80 = worst possible)",
                          "#9C27B0", "📉"), md=3),
    ], className="g-3 mb-4"),
    dbc.Row([
        dbc.Col([
            section_title("📍 Where is Cluster 0?",
                          "Red dots = our 26 neighbourhoods. Bigger dot = higher fuel poverty. "
                          "Hover to see details about each area."),
            dcc.Graph(figure=fig_map, config={"displayModeBar": False}),
        ], md=7),
        dbc.Col([
            section_title("📊 How We Compare",
                          "Cluster 0 is Swindon's most deprived area on almost every measure."),
            dcc.Graph(figure=fig_compare, config={"displayModeBar": False}),
            dbc.Alert([
                html.B("💡 What is fuel poverty? "),
                "A household is in fuel poverty when it must spend more than 10% of its income "
                "on energy bills just to keep warm. In Cluster 0, that affects ",
                html.B(f"{FUEL_POOR:,} families"), " — people choosing between ",
                html.I("heating and eating"), " every winter.",
            ], color="warning", className="mt-3", style={"fontSize": "0.84rem"}),
            dbc.Alert([
                html.B("🔑 Key insight: "),
                "These households often use LESS energy — not because their homes are efficient, "
                "but because they simply can't afford to turn the heating on. "
                "This is called ", html.I("heat rationing"), ".",
            ], color="info", style={"fontSize": "0.84rem"}),
        ], md=5),
    ]),
], fluid=True)

# ────────────────────────────────────────────────────────────────────────────
# TAB 2 — IMPACT SIMULATOR
# ────────────────────────────────────────────────────────────────────────────
tab_simulator = dbc.Container([
    html.Div(className="py-3"),
    dbc.Alert([
        html.B("🎛️ How to use: "),
        "Drag the sliders to choose what percentage of Cluster 0 households receive "
        "each type of support. The results on the right update instantly. "
        "All figures are estimates based on national research averages.",
    ], color="info", className="mb-4", style={"fontSize": "0.86rem"}),
    dbc.Row([
        # ── LEFT: sliders ──────────────────────────────────────────────────
        dbc.Col([
            html.H5("Choose Your Interventions", className="fw-bold mb-3"),
            slider_block("ppm",  "💳  Switch pay-as-you-go meters to direct debit",
                         "Saves ~£250/year per home. The energy supplier pays — zero cost to council or landlord.",
                         CC[0]),
            slider_block("whd",  "💰  Enrol homes in Warm Home Discount (£150 bill credit)",
                         "Many residents already qualify but aren't enrolled. Door-knocking unlocks this instantly.",
                         "#E9A82A"),
            slider_block("loft", "🏠  Provide loft insulation",
                         "Saves ~£275/year. Usually 100% funded via the ECO4 government scheme for low-income homes.",
                         "#2A9D8F"),
            slider_block("wall", "🧱  Provide wall insulation",
                         "Saves ~£300/year. Near-free via ECO4 for eligible homes. One of the most impactful physical changes.",
                         "#457B9D"),
            slider_block("led",  "💡  Install LED lighting & draught proofing",
                         "Combined package: saves ~£205/year. Quick to install, under £200 per home total.",
                         "#6c757d"),
            slider_block("adv",  "🤝  Benefits & energy advice home visits",
                         "On average unlocks £550/year in unclaimed benefits per household. Often the single highest-impact action.",
                         "#9C27B0"),
        ], md=5),
        # ── RIGHT: outputs ─────────────────────────────────────────────────
        dbc.Col([
            html.H5("Community Impact", className="fw-bold mb-3"),
            dbc.Row([
                dbc.Col(dbc.Card(dbc.CardBody([
                    html.Div("🏠", style={"fontSize": "1.6rem"}),
                    html.H2(id="o-lifted", className="mb-0",
                            style={"color": CC[0], "fontWeight": "800"}),
                    html.Small("households lifted out\nof fuel poverty",
                               className="text-muted", style={"whiteSpace": "pre-line"}),
                ]), className="text-center shadow-sm",
                   style={"borderTop": f"4px solid {CC[0]}", "borderRadius": "10px"}), md=6),
                dbc.Col(dbc.Card(dbc.CardBody([
                    html.Div("💷", style={"fontSize": "1.6rem"}),
                    html.H2(id="o-money", className="mb-0",
                            style={"color": "#2A9D8F", "fontWeight": "800"}),
                    html.Small("total annual savings\nacross Cluster 0",
                               className="text-muted", style={"whiteSpace": "pre-line"}),
                ]), className="text-center shadow-sm",
                   style={"borderTop": "4px solid #2A9D8F", "borderRadius": "10px"}), md=6),
            ], className="g-2 mb-3"),
            dbc.Row([
                dbc.Col(dbc.Card(dbc.CardBody([
                    html.Div("🌱", style={"fontSize": "1.6rem"}),
                    html.H2(id="o-co2", className="mb-0",
                            style={"color": "#2A9D8F", "fontWeight": "800"}),
                    html.Small("tonnes of CO₂\navoided per year",
                               className="text-muted", style={"whiteSpace": "pre-line"}),
                ]), className="text-center shadow-sm",
                   style={"borderTop": "4px solid #2A9D8F", "borderRadius": "10px"}), md=6),
                dbc.Col(dbc.Card(dbc.CardBody([
                    html.Div("📉", style={"fontSize": "1.6rem"}),
                    html.H2(id="o-fp-new", className="mb-0",
                            style={"color": "#457B9D", "fontWeight": "800"}),
                    html.Small("new estimated\nfuel poverty rate",
                               className="text-muted", style={"whiteSpace": "pre-line"}),
                ]), className="text-center shadow-sm",
                   style={"borderTop": "4px solid #457B9D", "borderRadius": "10px"}), md=6),
            ], className="g-2 mb-3"),
            dcc.Graph(id="o-gauge",     config={"displayModeBar": False},
                      style={"height": "200px"}),
            dcc.Graph(id="o-breakdown", config={"displayModeBar": False},
                      style={"height": "240px"}),
        ], md=7),
    ]),
], fluid=True)

# ────────────────────────────────────────────────────────────────────────────
# TAB 3 — COST ANALYSIS
# ────────────────────────────────────────────────────────────────────────────
tab_cost = dbc.Container([
    html.Div(className="py-3"),
    dbc.Row([
        dbc.Col([
            html.H5("How many homes do you want to help?", className="fw-bold"),
            html.P("Drag the slider — all figures below update automatically.",
                   className="text-muted", style={"fontSize": "0.86rem"}),
            dcc.Slider(
                id="sl-homes", min=100, max=TOTAL_HH, step=100,
                value=1000,
                marks={100: "100", 1000: "1,000", 5000: "5,000",
                       10000: "10,000", TOTAL_HH: f"All\n({TOTAL_HH:,})"},
                tooltip={"placement": "bottom", "always_visible": True},
            ),
        ], md=8),
        dbc.Col([
            html.H6("Filter by solution type", className="fw-bold"),
            dcc.Checklist(
                id="chk-tier",
                options=[{"label": f"  {t}", "value": t}
                         for t in ["Immediate", "Low-Cost", "Grant-Funded", "Capital"]],
                value=["Immediate", "Low-Cost", "Grant-Funded", "Capital"],
                inputStyle={"marginRight": "6px"},
                style={"fontSize": "0.86rem", "lineHeight": "2"},
            ),
        ], md=4),
    ], className="mb-4"),
    # KPI row
    dbc.Row([
        dbc.Col(stat_card("–", "Total landlord investment needed", CC[0], "💸"),
                id="c-invest-card", md=3),
        dbc.Col(stat_card("–", "Total annual savings to households", "#2A9D8F", "💷"),
                id="c-saving-card", md=3),
        dbc.Col(stat_card("–", "Average payback period", "#457B9D", "📅"),
                id="c-payback-card", md=3),
        dbc.Col(stat_card("–", "Tonnes of CO₂ avoided per year", "#2A9D8F", "🌱"),
                id="c-co2-card", md=3),
    ], id="cost-kpi-row", className="g-3 mb-4"),
    dbc.Row([
        dbc.Col(dcc.Graph(id="cost-bar",     config={"displayModeBar": False}), md=6),
        dbc.Col(dcc.Graph(id="cost-scatter", config={"displayModeBar": False}), md=6),
    ], className="mb-4"),
    html.H6("All 20 Solutions — Scaled to Selected Homes", className="fw-bold mb-2"),
    html.Div(id="cost-table"),
], fluid=True)

# ────────────────────────────────────────────────────────────────────────────
# TAB 4 — LSOA EXPLORER
# ────────────────────────────────────────────────────────────────────────────
lsoa_opts = [
    {"label": row["LSOA Local Name"], "value": row["LSOA21CD"]}
    for _, row in c0.sort_values("LSOA Local Name").iterrows()
]

tab_lsoa = dbc.Container([
    html.Div(className="py-3"),
    dbc.Row([
        dbc.Col([
            html.Label("Select a neighbourhood in Cluster 0:", className="fw-bold"),
            dcc.Dropdown(
                id="dd-lsoa", options=lsoa_opts,
                value=c0.sort_values("LSOA Local Name").iloc[0]["LSOA21CD"],
                clearable=False,
            ),
        ], md=5),
        dbc.Col([
            dbc.Alert(id="lsoa-badge", color="danger", className="mb-0 py-2 mt-3"),
        ], md=7),
    ], className="mb-3"),
    dbc.Row([
        dbc.Col(dcc.Graph(id="lsoa-map",   config={"displayModeBar": False}), md=5),
        dbc.Col(dcc.Graph(id="lsoa-radar", config={"displayModeBar": False}), md=4),
        dbc.Col(html.Div(id="lsoa-stats"),                                     md=3),
    ], className="mb-3"),
    html.H6("Top Recommended Interventions for This Neighbourhood",
            className="fw-bold mt-2"),
    html.Div(id="lsoa-recs"),
], fluid=True)

# ── FULL LAYOUT ───────────────────────────────────────────────────────────────
app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.FLATLY],
    title="Swindon Fuel Poverty | Cluster 0",
)
server = app.server

app.layout = html.Div([
    navbar,
    dbc.Tabs([
        dbc.Tab(tab_overview,  label="🏠  Overview",           tab_id="t1"),
        dbc.Tab(tab_simulator, label="🎛️  Impact Simulator",   tab_id="t2"),
        dbc.Tab(tab_cost,      label="💰  Cost Analysis",      tab_id="t3"),
        dbc.Tab(tab_lsoa,      label="🔍  LSOA Explorer",      tab_id="t4"),
    ], active_tab="t1",
       style={"backgroundColor": "#fff", "paddingLeft": "16px", "paddingRight": "16px"}),
    html.Footer(
        dbc.Container(
            html.Small("Swindon Borough Council Insight Lab · Cluster 0 · Fuel Poverty Analysis · 2026",
                       className="text-muted"),
            fluid=True,
        ),
        className="py-2 bg-light text-center border-top",
    ),
], style={"backgroundColor": "#F8F9FA", "minHeight": "100vh"})


# ══════════════════════════════════════════════════════════════════════════════
# CALLBACKS
# ══════════════════════════════════════════════════════════════════════════════

# ── Tab 2: slider percentage labels ──────────────────────────────────────────
@app.callback(
    [Output(f"lbl-{k}", "children") for k in IMP_KEYS],
    [Input(f"sl-{k}", "value")      for k in IMP_KEYS],
)
def update_labels(*vals):
    return [f"{v}%" for v in vals]


# ── Tab 2: impact calculation ─────────────────────────────────────────────────
@app.callback(
    Output("o-lifted",    "children"),
    Output("o-money",     "children"),
    Output("o-co2",       "children"),
    Output("o-fp-new",    "children"),
    Output("o-gauge",     "figure"),
    Output("o-breakdown", "figure"),
    [Input(f"sl-{k}", "value") for k in IMP_KEYS],
)
def update_impact(*vals):
    saving, co2_t, money, lifted, new_fp, bdown = calc_impact(list(vals))

    # Gauge chart
    gauge = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=new_fp,
        delta={"reference": FP_RATE_C0, "decreasing": {"color": "#2A9D8F"},
               "increasing": {"color": CC[0]}, "suffix": " pp"},
        number={"suffix": "%", "font": {"size": 30, "color": CC[0]}},
        title={"text": "Fuel Poverty Rate<br><span style='font-size:0.78em;color:#888'>"
                       f"Baseline: {FP_RATE_C0}%</span>",
               "font": {"size": 13}},
        gauge={
            "axis": {"range": [0, 20], "ticksuffix": "%", "tickfont": {"size": 10}},
            "bar":  {"color": CC[0]},
            "steps": [
                {"range": [0, 8],  "color": "#d4edda"},
                {"range": [8, 12], "color": "#fff3cd"},
                {"range": [12, 20],"color": "#f8d7da"},
            ],
            "threshold": {
                "line": {"color": "navy", "width": 3},
                "thickness": 0.8, "value": FP_RATE_C0,
            },
        },
    ))
    gauge.update_layout(
        height=200,
        margin={"t": 45, "b": 5, "l": 20, "r": 20},
        paper_bgcolor="#F8F9FA",
    )

    # Breakdown bar
    if bdown:
        bdf = pd.DataFrame(bdown, columns=["Intervention", "Annual £ Saved"])
        bdf = bdf.sort_values("Annual £ Saved")
        bfig = px.bar(
            bdf, x="Annual £ Saved", y="Intervention", orientation="h",
            title="Annual Money Saved per Intervention (total across Cluster 0)",
            color_discrete_sequence=["#457B9D"],
            text="Annual £ Saved",
        )
        bfig.update_traces(
            marker_line_width=0,
            texttemplate="£%{x:,.0f}",
            textposition="outside",
        )
        bfig.update_layout(
            height=240, margin={"t": 40, "b": 10, "l": 10, "r": 80},
            showlegend=False, title_font_size=12,
            xaxis={"tickprefix": "£", "title": ""},
            yaxis={"title": ""},
            paper_bgcolor="#F8F9FA",
        )
    else:
        bfig = go.Figure()
        bfig.add_annotation(
            text="👆 Move a slider above to see the savings breakdown",
            x=0.5, y=0.5, xref="paper", yref="paper",
            showarrow=False, font={"size": 13, "color": "#888"},
        )
        bfig.update_layout(height=240, margin={"t": 10, "b": 10},
                           paper_bgcolor="#F8F9FA",
                           xaxis_visible=False, yaxis_visible=False)

    lifted_str = f"{lifted:,}"
    money_str  = f"£{money/1e6:.1f}M" if money >= 1e6 else f"£{money:,.0f}"
    co2_str    = f"{co2_t:,.0f}t"
    fp_str     = f"{new_fp:.1f}%"

    return lifted_str, money_str, co2_str, fp_str, gauge, bfig


# ── Tab 3: cost analysis ──────────────────────────────────────────────────────
@app.callback(
    Output("cost-kpi-row",  "children"),
    Output("cost-bar",      "figure"),
    Output("cost-scatter",  "figure"),
    Output("cost-table",    "children"),
    Input("sl-homes",  "value"),
    Input("chk-tier",  "value"),
)
def update_cost(n_homes, tiers):
    s = SOL[SOL["tier"].isin(tiers or [])].copy()
    s["t_invest"]  = s["net"]    * n_homes
    s["t_saving"]  = s["saving"] * n_homes
    s["t_co2"]     = s["co2_kg"] * n_homes / 1000
    s["size_plot"] = s["net"].clip(lower=50)

    tot_inv  = s["t_invest"].sum()
    tot_sav  = s["t_saving"].sum()
    tot_co2  = s["t_co2"].sum()
    non_zero = s[s["net"] > 0]
    avg_pb   = (
        round((non_zero["net"] * non_zero["payback"]).sum() / non_zero["net"].sum(), 1)
        if not non_zero.empty else 0
    )

    def fmt(v): return f"£{v/1e6:.1f}M" if v >= 1e6 else f"£{v:,.0f}"

    kpi_row = dbc.Row([
        dbc.Col(stat_card(fmt(tot_inv),  "Total landlord investment needed",     CC[0],     "💸"), md=3),
        dbc.Col(stat_card(fmt(tot_sav),  "Total annual savings to households",   "#2A9D8F", "💷"), md=3),
        dbc.Col(stat_card(f"{avg_pb:.1f} yrs", "Average payback period",         "#457B9D", "📅"), md=3),
        dbc.Col(stat_card(f"{tot_co2:,.0f}t",  "Tonnes of CO₂ avoided per year","#2A9D8F", "🌱"), md=3),
    ], className="g-3 mb-4")

    # Bar: net cost per home
    bar_fig = px.bar(
        s.sort_values("net"),
        x="net", y="name", orientation="h",
        color="tier", color_discrete_map=TIER_C,
        title=f"Net Cost to Landlord per Home — All {n_homes:,} Homes Combined",
        labels={"net": "Net Cost per Home (£)", "name": "", "tier": "Type"},
        text="net",
    )
    bar_fig.update_traces(
        marker_line_width=0,
        texttemplate="£%{x:,}",
        textposition="outside",
    )
    bar_fig.update_layout(
        height=440, margin={"t": 50, "b": 10, "l": 10, "r": 90},
        legend_title_text="Type", xaxis_tickprefix="£",
        xaxis_title="", yaxis_title="",
        paper_bgcolor="#F8F9FA", title_font_size=13,
    )

    # Scatter: annual saving vs payback
    sc_fig = px.scatter(
        s, x="payback", y="saving",
        color="tier", size="size_plot", size_max=35,
        color_discrete_map=TIER_C,
        hover_name="name",
        hover_data={"net": True, "saving": True, "payback": True,
                    "size_plot": False, "tier": False},
        labels={
            "payback": "Payback Period (years)",
            "saving":  "Annual Saving per Home (£/yr)",
            "tier":    "Type", "net": "Net Cost (£)",
        },
        title="Annual Saving vs Payback<br><sub>Bigger bubble = higher upfront cost</sub>",
    )
    sc_fig.update_layout(
        height=440, margin={"t": 55, "b": 20},
        legend_title_text="Type", yaxis_tickprefix="£",
        paper_bgcolor="#F8F9FA", title_font_size=13,
    )

    # Table
    tbl = s[["id", "name", "tier", "net", "saving", "payback", "t_invest", "t_saving"]].copy()
    tbl.columns = ["#", "Solution", "Type",
                   "Cost/Home", "Saving/Home (£/yr)",
                   "Payback (yrs)",
                   f"Total Cost ({n_homes:,} homes)",
                   f"Total Annual Saving"]
    for c_col in ["Cost/Home", "Saving/Home (£/yr)",
                  f"Total Cost ({n_homes:,} homes)", "Total Annual Saving"]:
        tbl[c_col] = tbl[c_col].apply(lambda x: f"£{x:,.0f}")

    table = dbc.Table.from_dataframe(
        tbl.reset_index(drop=True),
        striped=True, bordered=False, hover=True,
        responsive=True, size="sm",
        style={"fontSize": "0.79rem"},
    )
    return kpi_row, bar_fig, sc_fig, table


# ── Tab 4: LSOA explorer ──────────────────────────────────────────────────────
@app.callback(
    Output("lsoa-map",   "figure"),
    Output("lsoa-radar", "figure"),
    Output("lsoa-stats", "children"),
    Output("lsoa-recs",  "children"),
    Output("lsoa-badge", "children"),
    Output("lsoa-badge", "color"),
    Input("dd-lsoa", "value"),
)
def update_lsoa(lsoa_code):
    row  = c0[c0["LSOA21CD"] == lsoa_code].iloc[0]
    name = row["LSOA Local Name"]
    rank = int(row["vuln_rank"])

    # Priority badge
    if rank <= 5:
        badge_color = "danger"
        badge_txt   = f"🔴 HIGH PRIORITY — Ranked #{rank} most vulnerable of 26 in Cluster 0"
    elif rank <= 13:
        badge_color = "warning"
        badge_txt   = f"🟡 MEDIUM PRIORITY — Ranked #{rank} of 26 in Cluster 0"
    else:
        badge_color = "success"
        badge_txt   = f"🟢 LOWER PRIORITY — Ranked #{rank} of 26 in Cluster 0"

    # Map
    sizes  = [16 if cd == lsoa_code else 8 for cd in c0["LSOA21CD"]]
    colors = [CC[0] if cd == lsoa_code else "#ccc" for cd in c0["LSOA21CD"]]
    lsoa_map = go.Figure(go.Scattermapbox(
        lat=c0["LAT"], lon=c0["LONG"],
        mode="markers",
        marker=dict(size=sizes, color=colors, opacity=0.9),
        text=c0["LSOA Local Name"],
        hovertemplate="%{text}<extra></extra>",
    ))
    lsoa_map.update_layout(
        mapbox={"style": "open-street-map",
                "zoom": 12.5,
                "center": {"lat": row["LAT"], "lon": row["LONG"]}},
        height=340,
        margin={"r": 0, "t": 30, "l": 0, "b": 0},
        showlegend=False,
        title={"text": f"📍 {name}", "font": {"size": 12}},
        paper_bgcolor="#F8F9FA",
    )

    # Radar
    this_vals = [row[nc] for nc in RADAR_NORM_COLS]
    mean_vals = [c0[nc].mean() for nc in RADAR_NORM_COLS]
    theta     = RADAR_LABELS + [RADAR_LABELS[0]]

    radar = go.Figure()
    radar.add_trace(go.Scatterpolar(
        r=this_vals + [this_vals[0]], theta=theta,
        fill="toself", fillcolor="rgba(230,57,70,0.18)",
        line=dict(color=CC[0], width=2.5), name=name,
    ))
    radar.add_trace(go.Scatterpolar(
        r=mean_vals + [mean_vals[0]], theta=theta,
        fill="none", line=dict(color="#888", width=1.5, dash="dot"),
        name="Cluster 0 avg",
    ))
    radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, showticklabels=False, range=[0, 100])),
        height=340,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend=dict(x=0, y=0, font=dict(size=10)),
        title=dict(text="vs Cluster 0 Average (normalised 0–100)", font=dict(size=11)),
        paper_bgcolor="#F8F9FA",
    )

    # Stats list
    def _color(val, avg, flip=False):
        worse = val > avg if not flip else val < avg
        return "danger" if worse else "success"

    fp_val = row["Households in Fuel Poverty"] * 100
    stats  = dbc.ListGroup([
        dbc.ListGroupItem([html.B("Fuel Poverty: "), f"{fp_val:.1f}%"],
                          color=_color(fp_val, FP_RATE_C0)),
        dbc.ListGroupItem([html.B("Deprivation: "), f"{row['imd_score']:.0f} / 80"]),
        dbc.ListGroupItem([html.B("Social Rented: "),
                           f"{row['Social rented housing (Census 2021)']*100:.1f}%"]),
        dbc.ListGroupItem([html.B("Prepayment Meters: "),
                           f"{row['Prepayment electricity meters']:.0f}"]),
        dbc.ListGroupItem([html.B("No Central Heating: "),
                           f"{row['Houses lacking central heating (Census 2021)']*100:.1f}%"]),
        dbc.ListGroupItem([html.B("Overcrowded: "),
                           f"{row['Overcrowded housing (Census 2021)']*100:.1f}%"]),
        dbc.ListGroupItem([html.B("Bad Health: "),
                           f"{row['census_bad_verybad_health_pct']:.1f}%"]),
        dbc.ListGroupItem([html.B("Off Gas Grid: "),
                           f"{row['Households not connected to the gas network']*100:.1f}%"]),
    ], flush=True, style={"fontSize": "0.8rem"})

    # Recommendations
    recs = []
    if row["Prepayment electricity meters"] > df["Prepayment electricity meters"].mean():
        recs.append(("💳 Prepayment Meter Switch", "danger",
                     "Above-average pay-as-you-go meters. Target this area first "
                     "for a direct debit switching campaign — zero cost to council."))
    if row["Households in Fuel Poverty"] > c0["Households in Fuel Poverty"].mean():
        recs.append(("🤝 Benefits Maximisation", "warning",
                     "Above-average fuel poverty rate. Door-step energy advice visits "
                     "would unlock ~£550/year in unclaimed support per home."))
    if row["Houses lacking central heating (Census 2021)"] > 0.02:
        recs.append(("🔥 Central Heating Install", "danger",
                     "Higher-than-average share without central heating. "
                     "Grant-funded boiler or heat pump installation should be a priority."))
    if row["Social rented housing (Census 2021)"] > 0.3:
        recs.append(("🏗️ Social Housing Retrofit", "info",
                     "High social rented share means the housing association can mandate "
                     "loft and wall insulation upgrades — often fully ECO4 funded."))
    if row["Households not connected to the gas network"] > 0.1:
        recs.append(("♨️ Heat Pump Programme", "warning",
                     "Many homes off the gas grid rely on expensive electric heating. "
                     "Air source heat pumps (£7,500 grant available) are the answer."))
    recs.append(("💡 LED + Draught Proofing", "secondary",
                 "Universal quick win — cheap, fast to install, saves ~£200/year. "
                 "A good starting action for any Cluster 0 neighbourhood."))

    rec_cards = dbc.Row([
        dbc.Col(dbc.Card([
            dbc.CardHeader(title, className="py-2 px-3",
                           style={"fontWeight": "600", "fontSize": "0.83rem"}),
            dbc.CardBody(html.Small(desc, style={"fontSize": "0.77rem"}),
                         className="py-2 px-3"),
        ], color=col, outline=True, className="mb-2 h-100"), md=4)
        for title, col, desc in recs
    ])

    return lsoa_map, radar, stats, rec_cards, badge_txt, badge_color


# ── RUN ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, port=8050)
