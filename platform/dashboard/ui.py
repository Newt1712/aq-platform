"""Look of the dashboard: names, fixed colours, the PM2.5 legend, the station map and table. No data access (data.py).
The theme is in .streamlit/config.toml.

U1 a country keeps its colour: a filtered chart does not repaint the countries that are left
U2 a PM2.5 band is not told by colour alone: the legend names it and a higher band is a larger dot
U3 station names come from a public archive: shown as plain text in the map tooltip, never as HTML
U4 a value older than STALE_HOURS is faded (map) or grey (table): an old reading must not look like the air now
U5 neighbouring colours are the ones checked for colour-blind readers, so charts list places in slot order
"""
from base64 import b64encode

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st

# the places of the dashboard, order = colour slot; the fire and forecast views hold the first four (analytics.COUNTRIES)
COUNTRIES = {"VN": "Vietnam", "LA": "Laos", "KH": "Cambodia", "TH": "Thailand",
             "IN": "India", "KR": "South Korea", "TW": "Taiwan", "HK": "Hong Kong"}
# India's archive still has impossible values and wrong units for the other pollutants (NO2 up to 953 µg/m³, CO in
# "ppb"), and its live CO, NO2 and SO2 come in another unit than the archive
PM25_ONLY = ["IN"]
POLLUTANTS = {"pm25": "PM2.5", "pm10": "PM10", "no2": "NO₂", "o3": "O₃", "co": "CO", "so2": "SO₂"}
# eight categorical colours validated in this order for colour-blind separation, stepped for each background
SERIES = {"light": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
          "dark": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]}
# newest hourly PM2.5: upper bound, legend text, RGB, dot radius in pixels. The bounds are levels of the WHO 2021
# guidelines for the 24-hour mean (15 the guideline, 37.5 interim target 3 = analytics.LIMIT): colour steps for one
# hour's value, not a verdict that a standard is exceeded
BANDS = [(15, "up to 15", (10, 172, 35), 4), (37.5, "15 to 37.5", (251, 179, 21), 5.5),
         (float("inf"), "above 37.5", (220, 60, 61), 7)]
LEVEL_ICONS = ["🟢", "🟡", "🔴"]  # one per band
CHANGE = 0.15  # newest hour this far from the 24 h mean: marked higher or lower
CHANGE_HOURS = 6  # fewer hours in the window: no comparison
# table headers; a table takes the ones it has
COLUMNS = {
    "country": "Place", "station_id": st.column_config.NumberColumn("Station id", format="%d"),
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
.stMainBlockContainer {max-width: 1600px; padding-top: 4.5rem;}
.aq-legend {display: flex; flex-wrap: wrap; align-items: center; gap: .4rem 1.2rem; font-size: .9rem;}
.aq-dot {display: inline-block; border-radius: 50%; margin-right: .4rem; vertical-align: middle;}
</style>"""


def _flag(body: str) -> str:
    """A 30 x 20 flag as an image URL (Windows has no flag emoji)."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="20" viewBox="0 0 30 20">{body}</svg>'
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()


def _stripes(*parts: tuple[str, int]) -> str:
    out, y = "", 0
    for colour, height in parts:
        out, y = out + f'<rect y="{y}" width="30" height="{height}" fill="{colour}"/>', y + height
    return out


FLAGS = {
    "VN": _flag(_stripes(("#da251d", 20)) + '<path fill="#ff0" d="M15 4l1.35 4.15h4.36l-3.53 2.56 1.35 4.15L15 12.3'
                'l-3.53 2.56 1.35-4.15-3.53-2.56h4.36z"/>'),
    "LA": _flag(_stripes(("#ce1126", 5), ("#002868", 10), ("#ce1126", 5)) +
                '<circle cx="15" cy="10" r="4" fill="#fff"/>'),
    "KH": _flag(_stripes(("#032ea1", 5), ("#e00025", 10), ("#032ea1", 5)) +
                '<path fill="#fff" d="M8 14v-2h2V9l1.5-2L13 9v1h.5V8L15 5l1.5 3v2h.5V9l1.5-2L20 9v3h2v2z"/>'),
    "TH": _flag(_stripes(("#a51931", 3), ("#f4f5f8", 4), ("#2d2a4a", 6), ("#f4f5f8", 4), ("#a51931", 3))),
    "IN": _flag(_stripes(("#ff9933", 7), ("#fff", 6), ("#138808", 7)) +
                '<circle cx="15" cy="10" r="2.4" fill="none" stroke="#000080" stroke-width="1"/>'),
    "KR": _flag(_stripes(("#fff", 20)) + '<path fill="#cd2e3a" d="M10 10a5 5 0 0 1 10 0z"/>'
                '<path fill="#0047a0" d="M10 10a5 5 0 0 0 10 0z"/>'
                '<path stroke="#000" stroke-width="2.4" d="M4 6l4-3M22 3l4 3M4 14l4 3M22 17l4-3"/>'),
    "TW": _flag(_stripes(("#fe0000", 20)) + '<path fill="#000095" d="M0 0h15v10H0z"/>'
                '<path fill="#fff" d="M7.5 1l1 2.6 2.4-1.2-1.2 2.4 2.6 1-2.6 1 1.2 2.4-2.4-1.2-1 2.6-1-2.6-2.4 1.2 '
                '1.2-2.4-2.6-1 2.6-1-1.2-2.4 2.4 1.2z"/>'),
    "HK": _flag(_stripes(("#de2910", 20)) + '<g fill="#fff">' +
                "".join(f'<ellipse cx="15" cy="6.5" rx="2" ry="3.5" transform="rotate({a} 15 10)"/>'
                        for a in range(0, 360, 72)) + "</g>"),
}


def mode() -> str:
    return "dark" if st.context.theme.type == "dark" else "light"


def colours(countries) -> list[str]:
    """U1: one colour per country (code or name), in the order given."""
    slots = list(COUNTRIES) + list(COUNTRIES.values())
    return [SERIES[mode()][slots.index(c) % len(COUNTRIES)] for c in countries]


def bars(frame: pd.DataFrame, x_label: str, y_label: str, y_format: str) -> None:
    """Grouped bars: index = groups in the order given, one column per place in slot order (U5)."""
    names, groups = list(frame.columns), [str(i) for i in frame.index]
    d = frame.set_axis(groups).rename_axis("group").reset_index().melt("group", var_name="place", value_name="value")
    st.altair_chart(alt.Chart(d.dropna(subset=["value"])).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X("group:N", sort=groups, title=x_label, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("place:N", sort=names),
        y=alt.Y("value:Q", title=y_label, axis=alt.Axis(format=y_format)),
        color=alt.Color("place:N", scale=alt.Scale(domain=names, range=colours(names)),
                        legend=alt.Legend(title=None, orient="bottom")),
        tooltip=[alt.Tooltip("place:N", title="Place"), alt.Tooltip("group:N", title=x_label),
                 alt.Tooltip("value:Q", title=y_label, format=y_format)]), width="stretch")


def decimals(units: str) -> int:
    """0.012 ppm must not be shown as 0.0."""
    return 3 if units == "ppm" else 1


def legend() -> None:
    dots = "".join(f'<span><span class="aq-dot" style="width:{2 * r}px;height:{2 * r}px;'
                   f'background:rgb{rgb}"></span>{text}</span>' for _, text, rgb, r in BANDS)
    dots += (f'<span><span class="aq-dot" style="width:11px;height:11px;background:rgba(128,128,128,.4)"></span>'
             f'faded: older than {STALE_HOURS} h</span>')
    st.html(f'<div class="aq-legend"><span>Newest hourly PM2.5, µg/m³ (steps at the WHO 2021 24 h levels):</span>'
            f'{dots}</div>')


def station_map(points: pd.DataFrame, parameter: str) -> None:
    """points: lat, lon, name, value_1h, units, hour (UTC), source, age_h; one row per station."""
    d = pd.DataFrame({
        "lat": points["lat"].astype(float), "lon": points["lon"].astype(float),
        "name": points["name"].astype(str),
        "value": [f"{POLLUTANTS[parameter]} {v:.{decimals(u)}f} {u}" for v, u in zip(points["value_1h"], points["units"])],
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


def _level(value: float, age_h: float) -> str:
    """U2, U4: icon and words; grey when the value is old."""
    if pd.isna(value):
        return ""
    i = next(i for i, band in enumerate(BANDS) if value <= band[0])
    return f"⚪ {BANDS[i][1]}, old" if age_h > STALE_HOURS else f"{LEVEL_ICONS[i]} {BANDS[i][1]}"


def _change(value: float, mean: float, hours: float) -> str:
    if pd.isna(value) or pd.isna(mean) or not hours >= CHANGE_HOURS:
        return ""
    if value - mean > CHANGE * mean:
        return "⬆️ higher"
    if mean - value > CHANGE * mean:
        return "⬇️ lower"
    return "➡️ similar"


def station_table(table: pd.DataFrame, parameter: str) -> None:
    """table: data.add_24h() rows with the station columns of the stations view."""
    label, number = POLLUTANTS[parameter], st.column_config.NumberColumn
    exact = f"%.{max(map(decimals, table['units']), default=1)}f"  # one format per column: the finest unit shown
    view = table.assign(
        flag=table["country"].map(FLAGS), country=table["country"].map(COUNTRIES),
        level=[_level(v, a) for v, a in zip(table["value_1h"], table["age_h"])],
        change=[_change(v, m, n) for v, m, n in zip(table["value_1h"], table["mean_24h"], table["hours_24h"])],
        source=table["source"].map({"speed": "📡 live", "batch": "🗄️ batch"}),
        measures=[[POLLUTANTS[p] for p in POLLUTANTS if p in have] for have in table["parameters"]])
    columns = {
        "flag": st.column_config.ImageColumn("", width=50, pinned=True),
        "name": st.column_config.TextColumn("Station", width=280, pinned=True),
        "country": "Place",
        "level": st.column_config.TextColumn("Level (µg/m³)",
                                             help="Band of the newest hourly value; steps at the WHO 2021 24 h levels"),
        "value_1h": number(f"{label} 1 h", format=exact),
        "units": "Unit",
        "change": st.column_config.TextColumn("vs 24 h", help="Newest hour against the 24 h mean"),
        "last_24h": st.column_config.LineChartColumn("Last 24 h", width="medium", y_min=0,
                                                     help="Hours with a value, in order; each row has its own scale"),
        "mean_24h": number("24 h mean", format=exact),
        "min_24h": number("24 h min", format=exact),
        "max_24h": number("24 h max", format=exact),
        "hours_24h": number("Hours", format="%d", help="Hours with a value, out of 24"),
        "hour": st.column_config.DatetimeColumn("Last hour (UTC)", format="YYYY-MM-DD HH:mm", timezone="UTC"),
        "age_h": number("Age (h)", format="%.1f"),
        "source": "Source",
        "measures": st.column_config.ListColumn("Measures"),
        "first_utc": st.column_config.DateColumn("Records since", format="YYYY-MM"),
        "station_id": COLUMNS["station_id"],
    }
    if parameter != "pm25":  # the bands are PM2.5 bands
        del columns["level"]
    st.dataframe(view, column_order=list(columns), column_config=columns, hide_index=True, width="stretch",
                 height=720, placeholder="–")
    levels = "" if parameter != "pm25" else (
        " · ".join(f"{icon} {band[1]}" for icon, band in zip(LEVEL_ICONS, BANDS))
        + f" · ⚪ older than {STALE_HOURS} h  \n")
    st.caption(f"{levels}⬆️ ⬇️ newest hour more than {CHANGE:.0%} above or below the 24 h mean (at least "
               f"{CHANGE_HOURS} hours) · 📡 live stream · 🗄️ batch view. The 24 h columns end with the station's "
               "last hour; they are empty when the live stream no longer keeps those hours.")
