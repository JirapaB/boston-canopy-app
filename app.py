"""Where should Boston act first?  A heat and tree canopy screening tool.

Run locally:   streamlit run app.py
Data: City of Boston Canopy Change Assessment (Analyze Boston), ALY6980 Group 6.
"""
import json
import pandas as pd
import plotly.express as px
import streamlit as st

DATA_FILE = "boston_canopy_tool.geojson"
GREEN, ORANGE, GRAY, RED = "#2EE59D", "#FF9F1C", "#3A3F4B", "#FF4D6D"
BOSTON = {"lat": 42.32, "lon": -71.07}

# How much each measure counts under each priority (weights add up to 1).
PRIORITIES = {
    "All four equally": {"heat": 0.25, "few_trees": 0.25, "tree_loss": 0.25, "pavement": 0.25},
    "Heat first": {"heat": 0.55, "few_trees": 0.15, "tree_loss": 0.15, "pavement": 0.15},
    "Tree cover first": {"heat": 0.15, "few_trees": 0.55, "tree_loss": 0.15, "pavement": 0.15},
    "Tree loss first": {"heat": 0.15, "few_trees": 0.15, "tree_loss": 0.55, "pavement": 0.15},
}

LABELS = {
    "neighborhood": "Neighborhood",
    "afternoon_heat_index_f": "Afternoon heat index (°F)",
    "tree_cover_2024_pct": "Tree cover 2024 (%)",
    "tree_change_2019_2024_pts": "Tree cover change since 2019 (points)",
    "pavement_roof_pct": "Pavement and roofs (%)",
    "open_ground_pct": "Open ground (%)",
    "need_score": "Need score (0-100)",
    "action": "Action",
    "certainty_pct": "Certainty (%)",
}


@st.cache_data
def load_data():
    with open(DATA_FILE) as f:
        geo = json.load(f)
    df = pd.DataFrame([feat["properties"] for feat in geo["features"]])
    # Turn each measure into a 0-1 scale where 1 = most need.
    raw = pd.DataFrame({
        "heat": df["afternoon_heat_index_f"],
        "few_trees": 100 - df["tree_cover_2024_pct"],
        "tree_loss": -df["tree_change_2019_2024_pts"],
        "pavement": df["pavement_roof_pct"],
    })
    scaled = (raw - raw.min()) / (raw.max() - raw.min())
    return geo, df, scaled


def score_areas(df, scaled, weights):
    """Need score, high-need flag (top 10%), and action for each area."""
    out = df.copy()
    score = sum(scaled[name] * w for name, w in weights.items())
    out["need_score"] = (score * 100).round(1)
    out["high_need"] = score >= score.quantile(0.9)
    out["action"] = "Lower need"
    out.loc[out["high_need"] & (out["open_ground_pct"] >= 10), "action"] = "Plant"
    out.loc[out["high_need"] & (out["open_ground_pct"] < 10), "action"] = "Protect"
    out["watch"] = out["high_need"] & (out["tree_change_2019_2024_pts"] < 0)
    return out


def draw_map(geo, data, color, **kwargs):
    hover = ["neighborhood", "afternoon_heat_index_f", "tree_cover_2024_pct",
             "tree_change_2019_2024_pts", "open_ground_pct", "action"]
    fig = px.choropleth_mapbox(
        data, geojson=geo, locations="area_id", featureidkey="properties.area_id",
        color=color, hover_name="neighborhood", hover_data={c: True for c in hover} | {"area_id": False},
        labels=LABELS, mapbox_style="carto-darkmatter", center=BOSTON, zoom=10.6,
        opacity=0.8, **kwargs,
    )
    fig.update_traces(marker_line_width=0.3, marker_line_color="#0B0D10")
    fig.update_layout(height=600, margin=dict(l=0, r=0, t=0, b=0),
                      paper_bgcolor="#0B0D10", font_color="#F2F2F2",
                      legend=dict(bgcolor="rgba(11,13,16,0.7)"))
    st.plotly_chart(fig, use_container_width=True)


# ---------------- Page ----------------
st.set_page_config(page_title="Where should Boston act first?", page_icon="🌳", layout="wide")
geo, df, scaled = load_data()

st.title("Where should Boston act first?")
st.write("Boston split into about 650 areas of roughly 62 acres each. Each area is scored on "
         "heat, tree cover, tree loss, and pavement. The top 10% are **high need**.")

with st.sidebar:
    st.header("Choose")
    priority = st.selectbox("What matters most to you?", list(PRIORITIES))
    hoods = ["All of Boston"] + sorted(df["neighborhood"].unique())
    hood = st.selectbox("Neighborhood", hoods)
    st.caption("Plant: high need with at least 10% open ground (grass or bare soil).  \n"
               "Protect: high need with less open ground.  \n"
               "Watch: high need and lost trees since 2019.")

scored = score_areas(df, scaled, PRIORITIES[priority])
view = scored if hood == "All of Boston" else scored[scored["neighborhood"] == hood]

c1, c2, c3, c4 = st.columns(4)
c1.metric("High-need areas", int(view["high_need"].sum()))
c2.metric("Can plant", int((view["action"] == "Plant").sum()))
c3.metric("Should protect", int((view["action"] == "Protect").sum()))
c4.metric("Need watching (losing trees)", int(view["watch"].sum()))

tab1, tab2, tab3 = st.tabs(["1. Where Boston gets hottest",
                            "2. Where trees are missing or lost",
                            "3. What each area needs"])

with tab1:
    st.write("Afternoon heat index on a July 2019 day. Brighter means hotter.")
    draw_map(geo, view, "afternoon_heat_index_f", color_continuous_scale="Inferno")

with tab2:
    measure = st.radio("Show", ["Tree cover today", "Change since 2019"], horizontal=True)
    if measure == "Tree cover today":
        st.write("Share of each area covered by trees in 2024. Darker means fewer trees.")
        draw_map(geo, view, "tree_cover_2024_pct", color_continuous_scale="Greens")
    else:
        st.write("Change in tree cover from 2019 to 2024. Red lost trees, blue gained.")
        draw_map(geo, view, "tree_change_2019_2024_pts",
                 color_continuous_scale="RdBu", color_continuous_midpoint=0)

with tab3:
    only_watch = st.checkbox("Show only high-need areas that are losing trees")
    shown = view[view["watch"]] if only_watch else view
    st.write("Green: plant new trees. Orange: protect existing trees. Gray: lower need.")
    draw_map(geo, shown, "action",
             color_discrete_map={"Plant": GREEN, "Protect": ORANGE, "Lower need": GRAY},
             category_orders={"action": ["Plant", "Protect", "Lower need"]})

    st.subheader("High-need areas, highest score first")
    table = (shown[shown["high_need"]]
             .sort_values("need_score", ascending=False)
             [["neighborhood", "need_score", "action", "afternoon_heat_index_f",
               "tree_cover_2024_pct", "open_ground_pct"]]
             .rename(columns=LABELS))
    st.dataframe(table, hide_index=True, use_container_width=True)

st.divider()
st.caption("This tool shows where to look, not where to plant. Heat is a modeled estimate from "
           "July 2019; results are not City of Boston recommendations. Data: City of Boston Canopy "
           "Change Assessment, Analyze Boston. Student project, ALY6980 Group 6, Northeastern University.")
