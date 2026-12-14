"""Streamlit dashboard: speed view (Redis) merged with the batch views; degraded mode when Redis is down.

  streamlit run app.py      (compose service `dashboard`, http://localhost:8501)
"""
import pandas as pd
import pyarrow.compute as pc
import streamlit as st

import data as D

st.set_page_config(page_title="Air quality platform", layout="wide")
PARAMS = ["pm25", "pm10", "no2", "o3", "co", "so2"]


@st.cache_data(ttl=3600)
def stations() -> pd.DataFrame:
    return D.read_view("stations", ["country", "station_id", "name", "lat", "lon", "last_utc"])


@st.cache_data(ttl=3600)
def batch_last(parameter: str) -> pd.DataFrame:
    """Newest batch hour per station (the coverage view says which month to read)."""
    cov = D.read_view("coverage", ["station_id", "parameter", "month_start"], pc.field("parameter") == parameter)
    newest = cov.groupby("station_id").month_start.max()
    months = sorted({(m.year, m.month) for m in pd.to_datetime(newest)})
    flt = None
    for y, m in months:
        c = (pc.field("year") == y) & (pc.field("month") == m)
        flt = c if flt is None else flt | c
    h = D.read_view("hourly", ["station_id", "parameter", "hour_start", "value"], flt & (pc.field("parameter") == parameter))
    return h.sort_values("hour_start").groupby("station_id").tail(1)


@st.cache_data(ttl=3600)
def daily(station: int, parameter: str) -> pd.DataFrame:
    d = D.read_view("daily", ["station_id", "parameter", "date", "value", "n_hours"],
                    (pc.field("station_id") == station) & (pc.field("parameter") == parameter))
    return d.sort_values("date")


@st.cache_data(ttl=3600)
def monthly(parameter: str) -> pd.DataFrame:
    return D.read_view("monthly", ["country", "parameter", "month_start", "value", "stations"],
                       pc.field("parameter") == parameter)


parameter = st.sidebar.selectbox("Parameter", PARAMS)
countries = st.sidebar.multiselect("Countries", ["VN", "LA", "KH", "TH"], default=["VN", "LA", "KH", "TH"])
speed, reason = D.try_speed(parameter)
if speed is None:
    st.warning(f"Degraded mode: speed view unavailable ({reason}); showing the newest batch hour per station.")
elif not len(speed):
    st.info("Speed view is empty (no stream data yet); batch values shown.")

table = D.merge(stations(), speed, batch_last(parameter))
table = table[table.country.isin(countries)]
c1, c2, c3 = st.columns(3)
c1.metric("Stations shown", len(table))
c2.metric("From speed view", int((table.source == "speed").sum()))
c3.metric("From batch view", int((table.source == "batch").sum()))

st.subheader("Hanoi pollution-episode alerts (speed layer)")
alerts, why = D.try_alerts()
if alerts is None:
    st.caption(f"Alerts unavailable while the speed view is down ({why}).")
elif alerts.empty:
    st.caption("No episode raised yet: rolling 24 h mean of Hanoi PM2.5 above the QCVN limit for 3 hours in a row.")
else:
    st.dataframe(alerts, hide_index=True, width="stretch")

st.subheader(f"Newest hourly {parameter} per station")
st.map(table.dropna(subset=["lat", "lon"]), latitude="lat", longitude="lon", size=300)
st.dataframe(table[["country", "station_id", "name", "hour", "value_1h", "mean_24h", "source", "age_h"]],
             hide_index=True, width="stretch")

st.subheader("Station history (batch daily view)")
options = table.sort_values("name")[["station_id", "name"]].astype(str).agg(" — ".join, axis=1).tolist()
if options:
    pick = st.selectbox("Station", options)
    d = daily(int(pick.split(" — ")[0]), parameter)
    st.line_chart(d.set_index("date")["value"], y_label=f"daily mean {parameter}")
    st.caption("Daily mean of the station's hours; empty when the day has fewer than 18 hours.")

st.subheader("Monthly mean by country (batch monthly view)")
m = monthly(parameter)
m = m[m.country.isin(countries)].pivot_table(index="month_start", columns="country", values="value")
st.line_chart(m)
