"""Look of the dashboard: names, fixed colours, the PM2.5 legend and the station map. No data access (data.py).
The theme is in .streamlit/config.toml.

U1 a country keeps its colour: a filtered chart does not repaint the countries that are left
U2 a PM2.5 band is not told by colour alone: the legend names it and a higher band is a larger dot
U3 station names come from a public archive: shown as plain text in the map tooltip, never as HTML
U4 a value older than STALE_HOURS is faded: an old reading must not look like the air now
"""
import pandas as pd
import pydeck as pdk
import streamlit as st

COUNTRIES = {"VN": "Vietnam", "LA": "Laos", "KH": "Cambodia", "TH": "Thailand"}  # order = colour slot
POLLUTANTS = {"pm25": "PM2.5", "pm10": "PM10", "no2": "NO₂", "o3": "O₃", "co": "CO", "so2": "SO₂"}
# four categorical colours validated for colour-blind separation, stepped for each background
SERIES = {"light": ["#257de0", "#f47230", "#00b894", "#f2a600"], "dark": ["#338ced", "#e76624", "#00a888", "#d28e05"]}
# newest hourly PM2.5: upper bound, legend text, RGB, dot radius in pixels
BANDS = [(25, "up to 25", (10, 172, 35), 4), (50, "25 to 50", (251, 179, 21), 5.5),
         (float("inf"), "above 50", (220, 60, 61), 7)]
# table headers; a table takes the ones it has
COLUMNS = {
    "country": "Country", "station_id": st.column_config.NumberColumn("Station id", format="%d"),
    "name": st.column_config.TextColumn("Station", width="large"), "year": st.column_config.NumberColumn("Year", format="%d"),
    "stations": "Stations", "median_change": "Median change", "mean_previous": "Mean, year before",
    "mean_current": "Mean, this year", "pairs": "Station-months compared", "months": "Calendar months",
    "enough_stations": "Enough stations", "median_slope": "Median slope per year", "down": "Going down",
    "up": "Going up", "no_clear_trend": "No clear trend", "significant_by_chance": "Expected by chance",
    "mean_all_stations": "Mean, all stations", "group": "Group", "predictor": "Predictor", "rows": "Station-days",
    "positives": "Days above", "precision": "Precision", "recall": "Recall", "f1": "F1",
}
STALE_HOURS = 24
CSS = """<style>
.stMainBlockContainer {max-width: 1320px; padding-top: 4.5rem;}
.aq-legend {display: flex; flex-wrap: wrap; align-items: center; gap: .4rem 1.2rem; font-size: .9rem;}
.aq-dot {display: inline-block; border-radius: 50%; margin-right: .4rem; vertical-align: middle;}
</style>"""


def mode() -> str:
    return "dark" if st.context.theme.type == "dark" else "light"


def colours(countries) -> list[str]:
    """U1: one colour per country (code or name), in the order given."""
    slots = list(COUNTRIES) + list(COUNTRIES.values())
    return [SERIES[mode()][slots.index(c) % len(COUNTRIES)] for c in countries]


def legend() -> None:
    dots = "".join(f'<span><span class="aq-dot" style="width:{2 * r}px;height:{2 * r}px;'
                   f'background:rgb{rgb}"></span>{text}</span>' for _, text, rgb, r in BANDS)
    dots += (f'<span><span class="aq-dot" style="width:11px;height:11px;background:rgba(128,128,128,.4)"></span>'
             f'faded: older than {STALE_HOURS} h</span>')
    st.html(f'<div class="aq-legend"><span>Newest hourly PM2.5, µg/m³:</span>{dots}</div>')


def station_map(points: pd.DataFrame, parameter: str) -> None:
    """points: lat, lon, name, value_1h, hour (UTC), source, age_h; one row per station."""
    d = pd.DataFrame({
        "lat": points["lat"].astype(float), "lon": points["lon"].astype(float),
        "name": points["name"].astype(str),
        "value": [f"{POLLUTANTS[parameter]} {v:.1f}" for v in points["value_1h"]],
        "hour": points["hour"].dt.strftime("%d %b %H:%M UTC"),
        "source": points["source"].map({"speed": "live stream", "batch": "batch view"}),
        "age": points["age_h"].map("{:.0f}".format),
    })
    if parameter == "pm25":
        band = pd.cut(points["value_1h"], [float("-inf")] + [b[0] for b in BANDS], labels=False)
        d["colour"] = [list(BANDS[int(i)][2]) if pd.notna(i) else [128, 128, 128] for i in band]
        d["radius"] = [BANDS[int(i)][3] if pd.notna(i) else 4 for i in band]
    else:
        d["colour"] = [[37, 125, 224]] * len(d)
        d["radius"] = 5.0
    d["fresh"] = (points["age_h"] <= STALE_HOURS).to_numpy()  # U4
    d["colour"] = [[*c, 255 if fresh else 60] for c, fresh in zip(d["colour"], d["fresh"])]
    view = pdk.data_utils.compute_view(d[["lon", "lat"]])
    view.zoom, view.pitch, view.bearing = min(max(view.zoom, 3), 9), 0, 0
    layer = pdk.Layer("ScatterplotLayer", d.sort_values(["fresh", "radius"]),  # fresh, then higher band, on top
                      get_position="[lon, lat]", get_fill_color="colour", get_radius="radius",
                      radius_units=pdk.types.String("pixels"), pickable=True, auto_highlight=True, stroked=True,
                      get_line_color=[255, 255, 255] if mode() == "light" else [25, 25, 25],
                      line_width_units=pdk.types.String("pixels"), get_line_width=1)
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, map_style=None,
                             tooltip={"text": "{name}\n{value} · {hour}\n{source}, {age} h old"}),  # U3
                    height=560)
