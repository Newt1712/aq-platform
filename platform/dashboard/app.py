"""Streamlit dashboard: speed view (Redis) merged with the batch views; degraded mode when Redis is down.
Pages: Now (speed + batch), Overview, Trends (analytics.py on the batch daily view), Forecast (ml_predictions).
Only the selected page reads its data.

  streamlit run app.py      (compose service `dashboard`, http://localhost:8501)
"""
import pandas as pd
import pyarrow.compute as pc
import streamlit as st

import analytics as A
import data as D

st.set_page_config(page_title="Air quality platform", layout="wide")
PARAMS = ["pm25", "pm10", "no2", "o3", "co", "so2"]
ALL_COUNTRIES = A.COUNTRIES


@st.cache_data(ttl=3600)
def stations() -> pd.DataFrame:
    return D.read_view("stations", ["country", "station_id", "name", "lat", "lon", "last_utc"])


@st.cache_data(ttl=3600)
def batch_last(parameter: str) -> pd.DataFrame:
    """Newest batch hour per station (the coverage view says which month to read)."""
    scope = (pc.field("parameter") == parameter) & pc.field("country").isin(ALL_COUNTRIES)  # other places: not read
    cov = D.read_view("coverage", ["station_id", "parameter", "month_start"], scope)
    newest = cov.groupby("station_id").month_start.max()
    months = sorted({(m.year, m.month) for m in pd.to_datetime(newest)})
    flt = None
    for y, m in months:
        c = (pc.field("year") == y) & (pc.field("month") == m)
        flt = c if flt is None else flt | c
    h = D.read_view("hourly", ["station_id", "parameter", "hour_start", "value"], flt & scope)
    return h.loc[h.groupby("station_id").hour_start.idxmax()]  # no sort: millions of rows


@st.cache_data(ttl=3600)
def daily(station: int, parameter: str) -> pd.DataFrame:
    d = D.read_view("daily", ["station_id", "parameter", "date", "value", "n_hours"],
                    (pc.field("station_id") == station) & (pc.field("parameter") == parameter))
    return d.sort_values("date")


@st.cache_data(ttl=3600)
def monthly(parameter: str) -> pd.DataFrame:
    return D.read_view("monthly", ["country", "parameter", "month_start", "value", "stations"],
                       pc.field("parameter") == parameter)


@st.cache_data(ttl=3600)
def pm25_days() -> pd.DataFrame:
    return A.valid_days(D.read_view("daily", ["country", "station_id", "date", "value"],
                                    (pc.field("parameter") == "pm25") & pc.field("country").isin(ALL_COUNTRIES)))


@st.cache_data(ttl=3600)
def pm25_station_months() -> pd.DataFrame:
    return A.station_months(pm25_days())


@st.cache_data(ttl=3600)
def station_tests() -> pd.DataFrame:
    return A.station_trends(pm25_station_months())


@st.cache_data(ttl=3600)
def fire_months() -> pd.DataFrame:
    return A.fire_months(pm25_days(), D.read_view("fire_exposure", ["station_id", "date", "fires_r100"]))


@st.cache_data(ttl=3600)
def predictions() -> pd.DataFrame:
    return D.read_view("ml_predictions", ["country", "station_id", "date", "limit", "pm25", "label",
                                          "persistence", "probability", "pred", "model"])


def page_now(countries: list[str]) -> None:
    parameter = st.sidebar.selectbox("Parameter", PARAMS)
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
    points = table.dropna(subset=["lat", "lon"])
    if parameter == "pm25" and len(points):
        colour = pd.cut(points.value_1h, [float("-inf"), 25, 50, float("inf")],
                        labels=["#2e9e4f", "#f0a020", "#d13438"]).astype(str)
        st.map(points.assign(colour=colour), latitude="lat", longitude="lon", size=300, color="colour")
        st.caption("Colour of the newest hourly value: green up to 25, orange up to 50, red above 50 µg/m³. "
                   "Stations differ in how old that value is (column age_h).")
    else:
        st.map(points, latitude="lat", longitude="lon", size=300)
    st.dataframe(table[["country", "station_id", "name", "hour", "value_1h", "mean_24h", "source", "age_h"]],
                 hide_index=True, width="stretch")

    st.subheader("Station history (batch daily view)")
    options = [f"{r.station_id} — {r.name}" for r in table.sort_values("name").itertuples()]  # [] if no station
    if options:
        pick = st.selectbox("Station", options)
        d = daily(int(pick.split(" — ")[0]), parameter)
        st.line_chart(d.set_index("date")["value"], y_label=f"daily mean {parameter}")
        st.caption("Daily mean of the station's hours; empty when the day has fewer than 18 hours.")

    st.subheader("Monthly mean by country (batch monthly view)")
    m = monthly(parameter)
    m = m[m.country.isin(countries)].pivot_table(index="month_start", columns="country", values="value")
    st.line_chart(m)
    st.caption("Mean over whichever stations reported that month: the station set changes, so do not read a "
               "trend from this line (see the Trends page).")


def page_overview(countries: list[str]) -> None:
    days = pm25_days()
    days = days[days.country.isin(countries)]
    if days.empty:
        st.info("No PM2.5 data for the selected countries.")
        return
    st.caption("PM2.5, daily means from the batch layer (days with at least 18 hours).")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Stations with PM2.5", days.station_id.nunique())
    c2.metric("Valid station-days", f"{len(days):,}")
    c3.metric("First day", f"{days.date.min():%Y-%m-%d}")
    c4.metric("Last day", f"{days.date.max():%Y-%m-%d}")

    st.subheader("Data coverage: stations reporting per month")
    st.line_chart(A.stations_per_month(days).pivot_table(index="month_start", columns="country", values="stations"))

    months = pm25_station_months()
    months = months[months.country.isin(countries)]
    st.subheader("Season: typical station by calendar month")
    st.line_chart(A.season_profile(months).pivot_table(index="month", columns="country", values="value"),
                  x_label="calendar month", y_label="µg/m³")
    st.caption("Median over stations of each station's mean for that month (months with at least 15 valid days).")

    st.subheader("Distribution of daily means (share of station-days, µg/m³)")
    st.bar_chart(A.distribution(days), stack=False, sort=False)

    st.subheader(f"Days above {A.LIMIT:g} µg/m³ (%)")
    years = A.country_years(days)
    st.dataframe((years.pivot_table(index="year", columns="country", values="share_above_limit") * 100).round(1),
                 width="stretch")
    st.caption("WHO 2021 interim target 3 for the 24-hour mean, the same for every country and year. All reporting "
               "stations, so years are not like for like.")

    st.subheader("Highest stations over the last 12 months")
    top = A.top_stations(days, stations())
    st.dataframe(top.round({"mean_pm25": 1}), hide_index=True, width="stretch")
    st.caption("At least 180 valid days in the window.")

    st.subheader("PM2.5 and satellite fire detections near the stations")
    options = sorted(days.country.unique())
    country = st.selectbox("Country", options, index=options.index("TH") if "TH" in options else 0)
    f = fire_months()
    f = f[f.country == country].set_index("month_start")
    left, right = st.columns(2)
    left.line_chart(f["pm25"], y_label="mean PM2.5")
    right.line_chart(f["fires_r100"], y_label="fires within 100 km, previous 48 h")
    st.caption("Same station-days in both charts. An association, not proof of cause.")


def page_trends(countries: list[str]) -> None:
    st.caption("The station set changes a lot, so each station is only compared with itself: the same calendar "
               "month, different years.")
    months = pm25_station_months()
    months = months[months.country.isin(countries)]

    st.subheader("Change against the same station-months a year earlier (median, µg/m³)")
    y = A.year_on_year(months)
    enough = y[y.enough_stations]
    if len(enough):
        st.bar_chart(enough.pivot_table(index="year", columns="country", values="median_change"), stack=False)
    st.caption(f"Bars only where at least {A.MIN_STATIONS} stations exist in both years. Each year uses its own set "
               "of stations and months, so the bars do not add up to a long-term change.")
    st.dataframe(y.round(2), hide_index=True, width="stretch")

    st.subheader("Station-by-station test (seasonal Mann-Kendall, p < 0.05)")
    tests = station_tests()
    st.dataframe(A.trend_summary(tests[tests.country.isin(countries)]).round(2), hide_index=True, width="stretch")
    st.caption(f"Stations with at least {A.MIN_YEARS} years. significant_by_chance = how many would pass the test "
               "with no trend at all; neighbouring stations share the same weather, so they are not independent.")

    st.subheader("For comparison: plain mean over all reporting stations")
    days = pm25_days()
    years = A.country_years(days[days.country.isin(countries)])
    st.dataframe(years[["country", "year", "mean_all_stations", "stations"]].round(1), hide_index=True,
                 width="stretch")


def page_forecast(countries: list[str]) -> None:
    p = predictions()
    p = p[p.country.isin(countries)]
    if p.empty:
        st.info("No forecast rows for the selected countries.")
        return
    st.caption(f"Question: will tomorrow's daily PM2.5 at this station exceed {p.limit.iloc[0]:g} µg/m³ "
               f"(WHO 2021 interim target 3, one limit for every country)? Model: "
               f"{p.model.iloc[0]} (Spark MLlib). Persistence = tomorrow is like today. Test period "
               f"{p.date.min()} to {p.date.max()}, not used for training.")
    s = A.scores(p)
    st.subheader("Scores on the test period")
    st.dataframe(s.round(3), hide_index=True, width="stretch")

    st.subheader("Highest probabilities for the last target day in the data")
    last = p[p.date == p.date.max()].merge(stations()[["station_id", "name"]], on="station_id", how="left")
    st.caption(f"Target day {p.date.max()} (historical: the newest day of the batch views, not a live forecast).")
    st.dataframe(last.nlargest(15, "probability")[["country", "station_id", "name", "probability", "pred", "pm25",
                                                   "limit"]].round(3), hide_index=True, width="stretch")


page = st.sidebar.radio("Page", ["Now", "Overview", "Trends", "Forecast"])
countries = st.sidebar.multiselect("Countries", ALL_COUNTRIES, default=ALL_COUNTRIES)
{"Now": page_now, "Overview": page_overview, "Trends": page_trends, "Forecast": page_forecast}[page](countries)
