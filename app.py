import streamlit as st
import pandas as pd

from validation import validate
from detection import run_detection

st.set_page_config(page_title="Energy Dash", layout="wide")
st.title("Campus Energy Waste Dashboard")
st.caption("Off-hours waste, ranked by cost, so you know where to act first.")

uploaded = st.sidebar.file_uploader("Upload meter readings", type=["csv", "xlsx"])
use_demo = st.sidebar.checkbox("Use Demo Data")                              
rate = st.sidebar.slider("Electricity rate ($ per kWh)", min_value=0.05, max_value=0.50, value=0.30, step=0.01, format="$%.2f")
if uploaded is not None:
    source = uploaded
elif use_demo:
    source = "data/meter_readings.csv"
else:
    st.info("Upload your meter readings in the sidebar, or tick the box to use demo data")
    st.stop()

# --- 3. Validation ---
buildings = pd.read_csv("data/buildings.csv")                     
known_ids = buildings["building_id"].to_list()                 

try:
    table, report = validate(source, known_ids)
except ValueError as error:
    st.error(str(error))                           
    st.stop()                                      

st.subheader("Data check")
col1, col2 = st.columns(2)
col1.metric("Rows kept", len(table))                      
col2.metric("Problems found", len(report))                 

if len(report) == 0:
    st.success("No problems found. Every row is usable.")                              
else:
    with st.expander("See problem report"):
        st.dataframe(report, hide_index=True)

# --- 4. Headline metrics ---
flagged, ranking = run_detection(table, buildings, rate)     # clean table, building list, slider rate

total_cost = ranking["cost"].sum()                   # add up the cost column
top_name = ranking["building_name"].iloc[0]                   # first row's building name
top_cost = ranking["cost"].iloc[0]
waste_hours = ranking["waste_hours"].sum()                  # add up the waste hours

st.subheader("Estimated waste")
m1, m2, m3 = st.columns(3)
m1.metric("Total wasted cost", f"${total_cost:,.0f}")
m2.metric("Top building", top_name, f"${top_cost:,.0f}", delta_color="red")
m3.metric("Waste hours flagged", f"{waste_hours:,}")