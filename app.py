import streamlit as st
import pandas as pd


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

