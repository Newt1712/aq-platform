"""Streamlit dashboard: speed view (Redis) merged with the batch views; degraded mode when Redis is down.
Pages: Now (speed + batch), Overview, Trends (analytics.py on the batch daily view), Forecast (ml_predictions).
Only the selected page reads its data. Theme and drawing helpers: ui.py, .streamlit/config.toml.

  streamlit run app.py      (compose service `dashboard`, http://localhost:8501)
"""
import pandas as pd
import pyarrow.compute as pc
import streamlit as st

import analytics as A
import data as D
import ui

st.set_page_config(page_title="Air quality platform", page_icon=":material/air:", layout="wide")
PARAMS = list(ui.POLLUTANTS)
ALL_COUNTRIES = list(ui.COUNTRIES)
PERIODS = {"30 days": 30, "90 days": 90, "1 year": 365, "All": None}


@st.cache_data(ttl=3600)
def stations() -> pd.DataFrame:
    return D.read_view("stations", ["country", "station_id", "name", "lat", "lon", "last_utc"])


@st.cache_data(ttl=3600)
def batch_last(parameter: str) -> pd.DataFrame:
    """Newest batch hour per station (the batch layer has it ready: view `latest`, rule V12 in views.py)."""
    d = D.read_view("latest", ["station_id", "parameter", "units", "hour_start", "value"],
                    (pc.field("parameter") == parameter) & pc.field("country").isin(ALL_COUNTRIES))
    return d.loc[d.groupby("station_id").hour_start.idxmax()]  # a station can have the parameter in two units


@st.cache_data(ttl=3600)
def daily(station: int, parameter: str) -> pd.DataFrame:
    d = D.read_view("daily", ["station_id", "parameter", "units", "date", "value", "n_hours"],
                    (pc.field("station_id") == station) & (pc.field("parameter") == parameter))
    return d.sort_values("date")


@st.cache_data(ttl=3600)
def monthly(parameter: str) -> pd.DataFrame:
    return D.read_view("monthly", ["country", "parameter", "units", "month_start", "value", "stations"],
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


def by_country(frame: pd.DataFrame, index: str, value: str) -> pd.DataFrame:
    """Long rows -> one column per place in the order of ui.COUNTRIES, as the charts take them."""
    wide = frame.pivot_table(index=index, columns="country", values=value)
    return wide[[c for c in ui.COUNTRIES if c in wide]].rename(columns=ui.COUNTRIES)


def names_of(codes) -> str:
    return ", ".join(ui.COUNTRIES[c] for c in codes)


def table_of(frame: pd.DataFrame, column_config: dict | None = None, **kwargs) -> None:
    names = {c: frame[c].replace(ui.COUNTRIES) for c in ("country", "group") if c in frame}
    st.dataframe(frame.assign(**names), hide_index=True, width="stretch",
                 column_config={**ui.COLUMNS, **(column_config or {})}, **kwargs)


def page_now() -> None:
    live(st.session_state.countries, st.session_state.parameter)


@st.fragment(run_every="60s")  # the open page follows the stream; the batch views stay in the 1 h cache
def live(countries: list[str], parameter: str) -> None:
    label = ui.POLLUTANTS[parameter]
    speed, reason = D.try_speed(parameter)
    if speed is None:
        st.warning(f"Degraded mode: speed view unavailable ({reason}); showing the newest batch hour per station.",
                   icon=":material/warning:")
    elif not len(speed):
        st.info("Speed view is empty (no stream data yet); batch values shown.", icon=":material/hourglass_empty:")
    else:
        st.badge(f"Live: refreshed {pd.Timestamp.now('UTC'):%H:%M} UTC, every minute", icon=":material/sensors:",
                 color="green")

    table = D.merge(stations(), speed, batch_last(parameter))
    if parameter != "pm25":
        hidden = [c for c in countries if c in ui.PM25_ONLY]
        countries = [c for c in countries if c not in hidden]
        if hidden:
            st.caption(f"{names_of(hidden)}: PM2.5 only. The archive's other pollutants there still have impossible "
                       "values and wrong units.")
    table = table[table.country.isin(countries)]
    k = st.columns(4)
    k[0].metric("Stations shown", len(table), border=True)
    k[1].metric("From speed view", int((table.source == "speed").sum()), border=True,
                help="The newest value of the station comes from the live stream.")
    k[2].metric("From batch view", int((table.source == "batch").sum()), border=True,
                help="No newer value in the stream: the newest hour of the batch views.")
    k[3].metric("Newest hour (UTC)", f"{table.hour.max():%d %b %H:%M}" if len(table) else "none", border=True)

    map_tab, list_tab, history_tab, monthly_tab, alert_tab = st.tabs(
        [":material/map: Map", ":material/table_rows: Stations", ":material/show_chart: History",
         ":material/calendar_month: Monthly", ":material/notifications: Hanoi alerts"])

    with map_tab:
        points = table.dropna(subset=["lat", "lon"])
        if len(points):
            if parameter == "pm25":
                ui.legend()
            ui.station_map(points, parameter)
            st.caption(f"One dot per station: its newest hourly {label}. Hover a dot to see how old that value is.")
        else:
            st.info("No station to show.")

    with list_tab:
        number = "%.1f" if parameter == "pm25" or "ppm" not in set(table.units) else "%.3f"
        table_of(table[["country", "station_id", "name", "hour", "value_1h", "mean_24h", "units", "source",
                        "age_h"]],
                 height=560, column_config={
                     "hour": st.column_config.DatetimeColumn("Last hour (UTC)", format="YYYY-MM-DD HH:mm",
                                                             timezone="UTC"),
                     "value_1h": st.column_config.NumberColumn(f"{label} 1 h", format=number),
                     "mean_24h": st.column_config.NumberColumn("24 h mean", format=number),
                     "units": "Unit", "source": "Source",
                     "age_h": st.column_config.NumberColumn("Age (h)", format="%.1f")})

    with history_tab:
        by_name = table.sort_values("name", key=lambda s: s.str.replace(r"^\W+", "", regex=True).str.casefold())
        names = {r.station_id: " · ".join((r.name.strip(' "'), ui.COUNTRIES[r.country])) for r in by_name.itertuples()}
        if names:
            left, right = st.columns([3, 2])
            pick = left.selectbox("Station", list(names), format_func=names.get)
            period = right.segmented_control("Period", list(PERIODS), default="1 year", required=True)
            d = daily(int(pick), parameter)
            if PERIODS[period]:
                when = pd.to_datetime(d.date)
                d = d[when > when.max() - pd.Timedelta(days=PERIODS[period])]
            country = table.loc[table.station_id == pick, "country"].iloc[0]
            for units, one in d.groupby("units", observed=True):  # a station may have changed its unit: one chart each
                st.line_chart(one.set_index("date")["value"], y_label=f"daily mean {label}, {units}",
                              color=ui.colours([country])[0])
            st.caption("Batch daily view: the mean of the station's hours, empty when the day has fewer than 18.")
        else:
            st.info("No station to show.")

    with monthly_tab:
        m = monthly(parameter)
        m = m[m.country.isin(countries)].dropna(subset=["value"])
        if len(m):
            for units, one in m.groupby("units", observed=True):  # never two units on one axis
                wide = by_country(one, "month_start", "value")
                if len(wide) < 2:  # one month makes no line
                    continue
                st.line_chart(wide, color=ui.colours(wide.columns), y_label=f"monthly mean {label}, {units}")
            st.caption("Mean over whichever stations reported that month: the station set changes, so do not read "
                       "a trend from this line (see the Trends page).")
        else:
            st.info("No monthly values for the selected places.")

    with alert_tab:
        st.caption("Hanoi PM2.5 only, whatever the filters say: rolling 24 h mean above the QCVN limit for 3 hours "
                   "in a row (speed layer).")
        alerts, why = D.try_alerts()
        if alerts is None:
            st.caption(f"Alerts unavailable while the speed view is down ({why}).")
        elif alerts.empty:
            st.success("No episode raised yet.", icon=":material/check_circle:")
        else:
            when = {c: st.column_config.DatetimeColumn(t, format="YYYY-MM-DD HH:mm", timezone="UTC")
                    for c, t in (("episode_start_utc", "Episode start (UTC)"), ("raised_at_hour_utc", "Raised (UTC)"))}
            table_of(alerts, column_config={
                **when, "mean_24h": st.column_config.NumberColumn("24 h mean", format="%.1f"),
                "threshold": st.column_config.NumberColumn("Limit", format="%g")})


def page_overview() -> None:
    countries = st.session_state.countries
    days = pm25_days()
    days = days[days.country.isin(countries)]
    if days.empty:
        st.info("No PM2.5 data for the selected places.")
        return
    st.caption("PM2.5, daily means from the batch layer (days with at least 18 hours).")
    k = st.columns(4)
    k[0].metric("Stations with PM2.5", days.station_id.nunique(), border=True)
    k[1].metric("Valid station-days", f"{len(days):,}", border=True)
    k[2].metric("First day", f"{days.date.min():%Y-%m-%d}", border=True)
    k[3].metric("Last day", f"{days.date.max():%Y-%m-%d}", border=True)

    season, limit, highest, fires = st.tabs(
        [":material/calendar_month: Coverage and season", ":material/bar_chart: Distribution and limit",
         ":material/leaderboard: Highest stations", ":material/local_fire_department: Fires"])
    months = pm25_station_months()
    months = months[months.country.isin(countries)]

    with season:
        st.markdown("**Stations reporting per month**")
        per_month = by_country(A.stations_per_month(days), "month_start", "stations")
        st.line_chart(per_month, color=ui.colours(per_month.columns))
        st.markdown("**Season: typical station by calendar month**")
        profile = by_country(A.season_profile(months), "month", "value")
        st.line_chart(profile, color=ui.colours(profile.columns), x_label="calendar month", y_label="µg/m³")
        st.caption("Median over stations of each station's mean for that month (months with at least 15 valid days).")

    with limit:
        st.markdown("**Distribution of daily means** (share of station-days, µg/m³)")
        shares = A.distribution(days)
        ui.bars(shares[[c for c in ui.COUNTRIES if c in shares]].rename(columns=ui.COUNTRIES),
                "PM2.5, µg/m³", "Share of station-days", ".0%")
        st.markdown(f"**Days above {A.LIMIT:g} µg/m³ (%)**")
        years = A.country_years(days)
        table_of((by_country(years, "year", "share_above_limit") * 100).round(1).reset_index())
        st.caption("WHO 2021 interim target 3 for the 24-hour mean, the same for every place and year. All "
                   "reporting stations, so years are not like for like.")

    with highest:
        st.markdown("**Highest stations over the last 12 months**")
        table_of(A.top_stations(days, stations()), column_config={
            "mean_pm25": st.column_config.NumberColumn("Mean PM2.5", format="%.1f"),
            "valid_days": st.column_config.NumberColumn("Valid days", format="%d")})
        st.caption("At least 180 valid days in the window.")

    with fires:
        st.caption(f"The fire data covers {names_of(A.COUNTRIES)} only.")
        options = [c for c in A.COUNTRIES if c in set(days.country)]
        if options:
            country = st.segmented_control("Place", options, format_func=ui.COUNTRIES.get,
                                           default="TH" if "TH" in options else options[0], required=True)
            f = fire_months()
            f = f[f.country == country].set_index("month_start")
            colour = ui.colours([country])[0]
            left, right = st.columns(2)
            left.markdown("**Mean PM2.5** (µg/m³)")
            left.line_chart(f["pm25"], color=colour)
            right.markdown("**Fire detections within 100 km**, previous 48 h")
            right.line_chart(f["fires_r100"], color=colour)
            st.caption("Same station-days in both charts. An association, not proof of cause.")
        else:
            st.info("Select one of these places to see its fires.")


def page_trends() -> None:
    countries = st.session_state.countries
    st.caption("The station set changes a lot, so each station is only compared with itself: the same calendar "
               "month, different years.")
    months = pm25_station_months()
    months = months[months.country.isin(countries)]
    yearly, tested, plain = st.tabs([":material/compare_arrows: Year on year",
                                     ":material/query_stats: Station test", ":material/functions: Plain mean"])

    with yearly:
        st.markdown("**Change against the same station-months a year earlier** (median, µg/m³)")
        y = A.year_on_year(months)
        enough = y[y.enough_stations]
        if len(enough):
            change = by_country(enough, "year", "median_change")
            ui.bars(change, "Year", "Median change, µg/m³", "+.1f")
        st.caption(f"Bars only where at least {A.MIN_STATIONS} stations exist in both years. Each year uses its own "
                   "set of stations and months, so the bars do not add up to a long-term change.")
        table_of(y.round(2))

    with tested:
        st.markdown("**Station-by-station test** (seasonal Mann-Kendall, p < 0.05)")
        tests = station_tests()
        table_of(A.trend_summary(tests[tests.country.isin(countries)]).round(2))
        st.caption(f"Stations with at least {A.MIN_YEARS} years. Expected by chance = how many would pass the "
                   "test with no trend at all; neighbouring stations share the same weather, so they are not "
                   "independent.")

    with plain:
        st.markdown("**Plain mean over all reporting stations**, for comparison")
        days = pm25_days()
        years = A.country_years(days[days.country.isin(countries)])
        table_of(years[["country", "year", "mean_all_stations", "stations"]].round(1))


def page_forecast() -> None:
    p = predictions()
    p = p[p.country.isin(st.session_state.countries)]
    if p.empty:
        st.info(f"The forecast model covers {names_of(A.COUNTRIES)} only. Select one of these places.")
        return
    st.caption(f"Question: will tomorrow's daily PM2.5 at this station exceed {p.limit.iloc[0]:g} µg/m³ "
               f"(WHO 2021 interim target 3, one limit everywhere)? Places: {names_of(A.COUNTRIES)}. Model: "
               f"{p.model.iloc[0]} (Spark MLlib). Persistence = tomorrow is like today. Test period "
               f"{p.date.min()} to {p.date.max()}, not used for training.")
    s = A.scores(p)
    f1 = s[s.group == "all"].set_index("predictor").f1
    k = st.columns(4)
    k[0].metric("Model F1", f"{f1['model']:.3f}", delta=f"{f1['model'] - f1['persistence']:+.3f}",
                delta_description="vs persistence", border=True, height="stretch")
    k[1].metric("Persistence F1", f"{f1['persistence']:.3f}", border=True, height="stretch")
    k[2].metric("Station-days tested", f"{len(p):,}", border=True, height="stretch")
    k[3].metric("Days above the limit", f"{p.label.mean():.1%}", border=True, height="stretch")

    scores_tab, last_tab = st.tabs([":material/scoreboard: Scores", ":material/priority_high: Highest probabilities"])
    with scores_tab:
        table_of(s.round(3))
    with last_tab:
        last = p[p.date == p.date.max()].merge(stations()[["station_id", "name"]], on="station_id", how="left")
        top = last.nlargest(15, "probability")
        st.caption(f"Target day {p.date.max()} (historical: the newest day of the batch views, not a live forecast).")
        table_of(top.assign(pred=top.pred == 1)[["country", "station_id", "name", "probability", "pred", "pm25",
                                                 "limit"]], column_config={
            "probability": st.column_config.ProgressColumn("Probability", min_value=0, max_value=1, format="%.2f"),
            "pred": st.column_config.CheckboxColumn("Predicted above"),
            "pm25": st.column_config.NumberColumn("Measured PM2.5", format="%.1f"),
            "limit": st.column_config.NumberColumn("Limit", format="%g")})


page = st.navigation([
    st.Page(page_now, title="Now", icon=":material/sensors:", default=True),
    st.Page(page_overview, title="Overview", icon=":material/insights:", url_path="overview"),
    st.Page(page_trends, title="Trends", icon=":material/trending_up:", url_path="trends"),
    st.Page(page_forecast, title="Forecast", icon=":material/online_prediction:", url_path="forecast"),
], position="top")
st.html(ui.CSS)

# filters: one row above everything they scope, the same on every page
st.session_state.setdefault("parameter", "pm25")
st.session_state.parameter = st.session_state.parameter  # keeps the choice while another page is open
with st.container(border=True, horizontal=True, gap="large"):
    st.pills("Places", ALL_COUNTRIES, selection_mode="multi", default=ALL_COUNTRIES,
             format_func=ui.COUNTRIES.get, key="countries")
    if page.title == "Now":
        st.segmented_control("Pollutant", PARAMS, format_func=ui.POLLUTANTS.get, key="parameter", required=True)
if st.session_state.countries:
    page.run()
else:
    st.info("Select at least one place.")
