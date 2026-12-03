import streamlit as st
import pandas as pd

from validation import validate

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
buildings = pd.read_csv("data/buildings.csv")                     # the building list file
known_ids = buildings["building_id"].to_list()                 # the ID column, turned into a plain list

try:
    table, report = validate(source, known_ids)
except ValueError as error:
    st.error(str(error))                           # show the message in a red box
    st.stop()                                      # nothing below can run without a table

st.subheader("Data check")
col1, col2 = st.columns(2)
col1.metric("Rows kept", len(table))                      # how many clean rows?
col2.metric("Problems found", len(report))                 # how many report rows?

if len(report) == 0:
    st.success("No problems found. Every row is usable.")                              # a green "all good" message
else:
    with st.expander("See problem report"):
        st.dataframe(report, hide_index=True)