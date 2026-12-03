"""Streamlit dashboard for APL Logistics delivery-performance analysis."""

from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st

from src.country_names import english_country_name
from src.filtering import apply_selection, option_values, valid_selection
from src.metrics import calculate_kpis, performance_by
from src.prediction import CATEGORICAL_COLUMNS, NUMERIC_COLUMNS, prediction_input_defaults, predict_delay_probability, train_delay_model
from src.routing import simulated_route_plan


st.set_page_config(
    page_title="APL Logistics | Delivery Performance",
    page_icon="🚚",
    layout="wide",
)


APPEARANCE_KEY = "dashboard_appearance"


def render_appearance_control() -> str:
    """Render a persistent, accessible appearance selector in the sidebar."""
    st.sidebar.caption("Appearance")
    return st.sidebar.segmented_control(
        "Dashboard appearance",
        options=["Dark", "Light"],
        default="Dark",
        required=True,
        key=APPEARANCE_KEY,
        width="stretch",
        help="Choose the color appearance that is most comfortable for your environment.",
    )


def appearance_tokens(appearance: str) -> dict[str, str]:
    """Return one consistent palette for the page, widgets, and charts."""
    if appearance == "Light":
        return {
            "background": "#F6F8FC",
            "sidebar": "#EEF2F8",
            "surface": "#FFFFFF",
            "surface_alt": "#F8FAFD",
            "text": "#172033",
            "muted": "#52617A",
            "border": "#D7DFEC",
            "accent": "#315FD4",
            "accent_soft": "#DDE7FF",
            "header_start": "#EAF0FF",
            "header_end": "#F9FBFF",
            "shadow": "rgba(32, 55, 104, 0.12)",
            "map_style": "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
            "tooltip_bg": "#172033",
            "tooltip_text": "#FFFFFF",
        }
    return {
        "background": "#0B1020",
        "sidebar": "#0D1426",
        "surface": "#121A2D",
        "surface_alt": "#1B2846",
        "text": "#F4F7FF",
        "muted": "#B8C4E0",
        "border": "#26324C",
        "accent": "#4F7CFF",
        "accent_soft": "#1F3158",
        "header_start": "#1F3158",
        "header_end": "#121A2D",
        "shadow": "rgba(0, 0, 0, 0.22)",
        "map_style": "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
        "tooltip_bg": "#111827",
        "tooltip_text": "#FFFFFF",
    }


def apply_signal_flow_style(appearance: str) -> None:
    """Apply the selected Signal & Flow appearance without changing data logic."""
    palette = appearance_tokens(appearance)
    css_variables = "\n".join(
        f"--signal-{name.replace('_', '-')}: {value};"
        for name, value in palette.items()
        if name not in {"map_style", "tooltip_bg", "tooltip_text"}
    )
    st.markdown("<style>:root {" + css_variables + "}</style>", unsafe_allow_html=True)
    st.markdown(
        """
        <style>
        @keyframes signal-rise {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        @keyframes signal-pulse {
            0%, 100% { box-shadow: 0 0 0 0 rgba(79, 124, 255, 0); }
            50% { box-shadow: 0 0 0 7px rgba(79, 124, 255, 0.10); }
        }
        [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(circle at 72% -8%, var(--signal-accent-soft), transparent 28rem),
                radial-gradient(circle at 100% 24%, rgba(139, 92, 246, 0.08), transparent 24rem),
                var(--signal-background);
            color: var(--signal-text);
        }
        [data-testid="stSidebar"] { background: var(--signal-sidebar); }
        [data-testid="stSidebar"] *, [data-testid="stAppViewContainer"] * { border-color: var(--signal-border); }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"] { color: var(--signal-muted); }
        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] > div { animation: signal-rise 360ms ease both; }
        [data-baseweb="select"] > div,
        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input,
        [data-testid="stMultiSelect"] [data-baseweb="select"] > div {
            background-color: var(--signal-surface) !important;
            color: var(--signal-text) !important;
        }
        [data-baseweb="select"] * { color: var(--signal-text); }
        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > div {
            animation: signal-rise 420ms ease both;
        }
        [data-testid="stMetric"] {
            background: linear-gradient(145deg, var(--signal-surface-alt), var(--signal-surface));
            border: 1px solid var(--signal-border);
            border-top: 2px solid var(--signal-accent);
            border-radius: 14px;
            padding: 1rem;
            min-height: 128px;
            transition: transform 160ms ease, border-color 160ms ease, box-shadow 160ms ease;
        }
        [data-testid="stMetric"]:hover {
            transform: translateY(-3px);
            border-color: var(--signal-accent);
            box-shadow: 0 14px 30px var(--signal-shadow);
        }
        [data-testid="stMetricValue"] { letter-spacing: -0.035em; }
        [data-testid="stMetricLabel"] { color: var(--signal-muted); font-weight: 600; }
        [data-testid="stButton"] > button,
        [data-testid="stDownloadButton"] > button {
            transition: transform 140ms ease, box-shadow 140ms ease, background 140ms ease;
        }
        [data-testid="stButton"] > button:hover,
        [data-testid="stDownloadButton"] > button:hover {
            transform: translateY(-1px);
            box-shadow: 0 8px 20px var(--signal-shadow);
        }
        [data-testid="stButton"] > button[kind="primary"] { animation: signal-pulse 2.8s ease-in-out infinite; }
        [data-testid="stAlert"] { border-radius: 12px; }
        [data-testid="stStatusWidget"], [data-testid="stSpinner"] { color: var(--signal-accent); }
        [data-testid="stDataFrame"], [data-testid="stPydeckChart"] {
            border: 1px solid var(--signal-border);
            border-radius: 14px;
            overflow: hidden;
            background: var(--signal-surface);
        }
        [data-testid="stVegaLiteChart"] {
            border: 1px solid var(--signal-border);
            border-radius: 14px;
            overflow: visible;
            background: var(--signal-surface);
            padding: 0.7rem 0.85rem 0.45rem;
            box-sizing: border-box;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { min-width: 0; }
        [data-testid="stMarkdownContainer"] h1 {
            letter-spacing: -0.045em;
            margin-bottom: 0.1rem;
        }
        .signal-kicker {
            color: var(--signal-accent);
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.13em;
            text-transform: uppercase;
            margin-bottom: 0.35rem;
        }
        .signal-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            margin: 0.35rem 0 1.5rem;
            padding: 1.15rem 1.25rem;
            border: 1px solid var(--signal-border);
            border-radius: 16px;
            background: linear-gradient(105deg, var(--signal-header-start), var(--signal-header-end));
        }
        .signal-header p { margin: 0.25rem 0 0; color: var(--signal-muted); }
        @media (max-width: 900px) {
            .signal-header { align-items: flex-start; flex-direction: column; }
            [data-testid="stMetric"] { min-height: 104px; }
            [data-testid="stMainBlockContainer"] { padding-left: 1rem; padding-right: 1rem; }
        }
        @media (max-width: 640px) {
            .signal-header { padding: 1rem; }
            [data-testid="stSidebar"] { min-width: min(84vw, 21rem); }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def apply_chart_appearance(chart: alt.Chart) -> alt.Chart:
    """Keep Altair text, axes, and legends readable in both appearances."""
    palette = appearance_tokens(st.session_state.get(APPEARANCE_KEY, "Dark"))
    return (
        chart.configure(background="transparent")
        .configure_view(stroke=None, fill="transparent")
        .configure_axis(
            labelColor=palette["text"],
            titleColor=palette["text"],
            domainColor=palette["border"],
            tickColor=palette["border"],
            gridColor=palette["border"],
        )
        .configure_legend(labelColor=palette["text"], titleColor=palette["text"])
        .configure_title(color=palette["text"], fontSize=16, fontWeight=600)
    )

DATA_PATH = Path("data/processed/cleaned_logistics.csv")
DATABASE_PATH = Path("data/live/apl_logistics.db")
CATEGORY_COLORS = {"Early": "#10B981", "On Time": "#2563EB", "Delayed": "#DC2626"}
FILTER_KEYS = ["shipping_mode_filter", "market_filter", "region_filter", "country_filter", "segment_filter"]
EXPORT_KEY = "prepare_export"
DASHBOARD_COLUMNS = [
    "Days for shipping (real)", "Days for shipment (scheduled)", "Late_delivery_risk", "Delivery Status",
    "Shipping Mode", "Market", "Order Region", "Order Country", "Order City", "Customer Segment", "Category Name",
    "Order Item Discount Rate", "Order Item Product Price", "Order Item Quantity", "Latitude", "Longitude",
    "delivery_delay_gap", "delivery_category", "is_delayed", "is_on_time_or_early",
]


@st.cache_data(show_spinner="Loading validated logistics dataset...", max_entries=2)
def load_data(path: str) -> pd.DataFrame:
    data = pd.read_csv(path, usecols=DASHBOARD_COLUMNS)
    # Recalculate these flags from the core business rule rather than trusting
    # serialized boolean values. This keeps every displayed percentage aligned
    # with actual shipping days minus scheduled shipping days.
    delay_gap = pd.to_numeric(data["Days for shipping (real)"], errors="coerce") - pd.to_numeric(data["Days for shipment (scheduled)"], errors="coerce")
    data["delivery_delay_gap"] = delay_gap
    data["is_delayed"] = delay_gap.gt(0)
    data["is_on_time_or_early"] = delay_gap.le(0)
    data["Late_delivery_risk"] = pd.to_numeric(data["Late_delivery_risk"], errors="coerce")
    data["Order Country English"] = data["Order Country"].map(english_country_name)
    return data


@st.cache_resource(show_spinner="Training historical delay-risk model...")
def load_delay_model(data_path: str):
    return train_delay_model(load_data(data_path))


def clear_filters() -> None:
    """Clear every dashboard filter in one action."""
    for key in FILTER_KEYS:
        st.session_state[key] = []
    # The export toggle is a checkbox, not a list widget. Assigning a list to a
    # checkbox's session state raises a TypeError inside Streamlit, so reset it
    # to its boolean value instead.
    st.session_state[EXPORT_KEY] = False


def apply_filters(data: pd.DataFrame) -> tuple[pd.DataFrame, bool]:
    st.sidebar.header("Filter scope")
    st.sidebar.caption("All charts and KPIs update from these selections. Each lower filter shows only values available from the filters above it.")
    st.sidebar.button("Clear all filters", on_click=clear_filters, width="stretch", icon=":material/filter_alt_off:")

    filter_flow = [
        ("Shipping mode", "Shipping Mode", "shipping_mode_filter"),
        ("Market", "Market", "market_filter"),
        ("Order region", "Order Region", "region_filter"),
        ("Order country", "Order Country English", "country_filter"),
        ("Customer segment", "Customer Segment", "segment_filter"),
    ]
    filtered = data
    has_active_filter = False
    for label, column, key in filter_flow:
        options = option_values(filtered, column)
        current = st.session_state.get(key, [])
        cleaned = valid_selection(current, options)
        if cleaned != current:
            st.session_state[key] = cleaned
        selected = st.sidebar.multiselect(label, options, key=key)
        has_active_filter = has_active_filter or bool(selected)
        filtered = apply_selection(filtered, column, selected)
    st.sidebar.caption(f"Showing {len(filtered):,} of {len(data):,} shipments")
    prepare_export = st.sidebar.checkbox("Prepare filtered CSV download", key=EXPORT_KEY)
    if prepare_export:
        # Generate export data only on explicit request; generating a large
        # CSV on every widget rerun was a major source of UI lag.
        export_data = filtered.drop(columns=["Order Country English"], errors="ignore")
        st.sidebar.download_button(
            "Download filtered data (CSV)",
            data=export_data.to_csv(index=False).encode("utf-8"),
            file_name="apl_logistics_filtered.csv",
            mime="text/csv",
            width="stretch",
            icon=":material/download:",
        )
    else:
        st.sidebar.caption("Select the checkbox to prepare a CSV download.")
    return filtered, has_active_filter


def percent_format(value: float) -> str:
    return f"{value:.2f}%"


def render_overview(data: pd.DataFrame) -> None:
    st.subheader("Delivery performance overview")
    kpis = calculate_kpis(data)
    metric_columns = st.columns(5)
    metric_columns[0].metric(
        "Shipments", f"{kpis['total_shipments']:,}",
        help="The number of valid shipment records in the current filtered selection.",
        icon=":material/local_shipping:", border=True, height="stretch",
    )
    metric_columns[1].metric(
        "On-time or early", percent_format(kpis["on_time_delivery_rate"]),
        help="Percentage where actual shipping days were equal to or lower than scheduled shipping days.",
        icon=":material/task_alt:", border=True, height="stretch",
    )
    metric_columns[2].metric(
        "Calculated delayed rate", percent_format(kpis["late_delivery_rate"]),
        help="Percentage where actual shipping days exceeded scheduled shipping days: actual days minus scheduled days > 0.",
        icon=":material/warning:", border=True, height="stretch",
    )
    metric_columns[3].metric(
        "Average delay gap", f"{kpis['average_delivery_delay_days']:.2f} days",
        help="Mean of actual shipping days minus scheduled shipping days. Positive means later; negative means earlier.",
        icon=":material/schedule:", border=True, height="stretch",
    )
    metric_columns[4].metric(
        "Source late-risk ratio", percent_format(kpis["late_delivery_risk_ratio"]),
        help="Percentage with Late_delivery_risk = 1 in the supplied CSV. This source flag differs from the calculated delayed rate.",
        icon=":material/flag:", border=True, height="stretch",
    )

    st.caption(
        "Calculated delay uses actual minus scheduled shipping days. The source late-risk flag is shown separately because it uses a different definition."
    )

    left, right = st.columns(2)
    with left:
        category_counts = (
            data["delivery_category"].value_counts().rename_axis("delivery_category").reset_index(name="shipments")
        )
        category_chart = (
            alt.Chart(category_counts)
            .mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5)
            .encode(
                y=alt.Y("delivery_category:N", sort=["Delayed", "On Time", "Early"], title=None),
                x=alt.X("shipments:Q", title="Shipments"),
                color=alt.Color("delivery_category:N", scale=alt.Scale(domain=list(CATEGORY_COLORS), range=list(CATEGORY_COLORS.values())), legend=None),
                tooltip=["delivery_category:N", alt.Tooltip("shipments:Q", format=",")],
            )
            .properties(
                title=alt.TitleParams(text="Delivery classification", anchor="start", offset=12),
                padding={"left": 8, "right": 26, "top": 16, "bottom": 8},
            )
        )
        st.altair_chart(apply_chart_appearance(category_chart), width="stretch")
    with right:
        status_counts = data["Delivery Status"].value_counts().rename_axis("Delivery Status").reset_index(name="shipments")
        status_chart = (
            alt.Chart(status_counts)
            .mark_arc(innerRadius=55)
            .encode(
                theta=alt.Theta("shipments:Q"),
                color=alt.Color("Delivery Status:N", legend=alt.Legend(title="Delivery status")),
                tooltip=["Delivery Status:N", alt.Tooltip("shipments:Q", format=",")],
            )
            .properties(
                title=alt.TitleParams(text="Source delivery status", anchor="start", offset=12),
                padding={"left": 8, "right": 20, "top": 16, "bottom": 8},
            )
        )
        st.altair_chart(apply_chart_appearance(status_chart), width="stretch")


def render_delay_risk(data: pd.DataFrame) -> None:
    st.subheader("Delay risk analysis")
    left, right = st.columns(2)
    with left:
        # Send 14 aggregated rows to the browser instead of all shipments.
        binned = pd.cut(data["delivery_delay_gap"], bins=14, include_lowest=True)
        delay_histogram_data = (
            data.assign(delay_bin=binned)
            .groupby("delay_bin", observed=True)
            .size()
            .reset_index(name="shipments")
        )
        delay_histogram_data["bin_start"] = delay_histogram_data["delay_bin"].map(lambda interval: float(interval.left))
        delay_histogram_data["bin_end"] = delay_histogram_data["delay_bin"].map(lambda interval: float(interval.right))
        delay_histogram = (
            alt.Chart(delay_histogram_data)
            .mark_bar(color="#2563EB")
            .encode(
                x=alt.X("bin_start:Q", title="Actual minus scheduled shipping days"),
                x2="bin_end:Q",
                y=alt.Y("shipments:Q", title="Shipments"),
                tooltip=[alt.Tooltip("bin_start:Q", title="From"), alt.Tooltip("bin_end:Q", title="To"), alt.Tooltip("shipments:Q", title="Shipments", format=",")],
            )
            .properties(title="Distribution of delivery delay gaps")
        )
        st.altair_chart(apply_chart_appearance(delay_histogram), width="stretch")
    with right:
        risk_counts = data["Late_delivery_risk"].map({0: "No source risk", 1: "Source risk"}).value_counts().rename_axis("risk_status").reset_index(name="shipments")
        risk_chart = (
            alt.Chart(risk_counts)
            .mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5)
            .encode(
                y=alt.Y("risk_status:N", title=None),
                x=alt.X("shipments:Q", title="Shipments"),
                color=alt.Color("risk_status:N", scale=alt.Scale(range=["#16A34A", "#F59E0B"]), legend=None),
                tooltip=["risk_status:N", alt.Tooltip("shipments:Q", format=",")],
            )
            .properties(title="Source late-delivery-risk flag")
        )
        st.altair_chart(apply_chart_appearance(risk_chart), width="stretch")


def render_shipping_mode(data: pd.DataFrame) -> None:
    st.subheader("Shipping mode comparison")
    summary = performance_by(data, "Shipping Mode")
    summary["risk_band"] = pd.cut(
        summary["delayed_delivery_rate"],
        bins=[-0.01, 40, 60, 100],
        labels=["Lower risk", "Moderate risk", "High risk"],
    ).astype(str)
    chart = (
        alt.Chart(summary)
        .mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5)
        .encode(
            x=alt.X("Shipping Mode:N", sort="-y", title=None),
            y=alt.Y("delayed_delivery_rate:Q", title="Calculated delayed-delivery rate (%)"),
            color=alt.Color(
                "risk_band:N",
                scale=alt.Scale(
                    domain=["Lower risk", "Moderate risk", "High risk"],
                    range=["#22C55E", "#F59E0B", "#EF4444"],
                ),
                title="Delay-risk band",
            ),
            tooltip=[
                "Shipping Mode:N",
                "risk_band:N",
                alt.Tooltip("shipments:Q", format=","),
                alt.Tooltip("delayed_delivery_rate:Q", format=".2f"),
                alt.Tooltip("on_time_delivery_rate:Q", format=".2f"),
                alt.Tooltip("average_delay_days:Q", format=".2f"),
            ],
        )
        .properties(title="Delay rate by shipping mode")
    )
    st.altair_chart(apply_chart_appearance(chart), width="stretch")
    st.dataframe(summary, width="stretch", hide_index=True)


def render_regional_analysis(data: pd.DataFrame) -> None:
    st.subheader("Regional and market diagnostics")
    grouping = st.radio("Analyze by", ["Order Region", "Market", "Order Country English"], horizontal=True)
    summary = performance_by(data, grouping).sort_values("delayed_delivery_rate", ascending=False)
    display_summary = summary.head(20)
    chart = (
        alt.Chart(display_summary)
        .mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5)
        .encode(
            y=alt.Y(f"{grouping}:N", sort="-x", title=None),
            x=alt.X("delayed_delivery_rate:Q", title="Calculated delayed-delivery rate (%)"),
            color=alt.Color("shipments:Q", scale=alt.Scale(scheme="blues"), title="Shipments"),
            tooltip=[
                f"{grouping}:N",
                alt.Tooltip("shipments:Q", format=","),
                alt.Tooltip("delayed_delivery_rate:Q", format=".2f"),
                alt.Tooltip("average_delay_days:Q", format=".2f"),
            ],
        )
        .properties(title=f"Top 20 delay-risk locations: {grouping}")
    )
    st.altair_chart(apply_chart_appearance(chart), width="stretch")
    st.dataframe(display_summary, width="stretch", hide_index=True)


def render_priority_matrix(data: pd.DataFrame) -> None:
    st.subheader("Regional priority matrix")
    st.caption("Prioritize regions that combine high shipment volume with a high calculated delayed-delivery rate.")
    summary = performance_by(data, "Order Region")
    chart = (
        alt.Chart(summary)
        .mark_circle(opacity=0.78)
        .encode(
            x=alt.X("shipments:Q", title="Shipment volume"),
            y=alt.Y("delayed_delivery_rate:Q", title="Calculated delayed-delivery rate (%)"),
            size=alt.Size("average_delay_days:Q", title="Average delay days", scale=alt.Scale(range=[80, 1500])),
            color=alt.Color("average_delay_days:Q", title="Average delay days", scale=alt.Scale(scheme="redyellowgreen", reverse=True)),
            tooltip=[
                "Order Region:N",
                alt.Tooltip("shipments:Q", format=","),
                alt.Tooltip("delayed_delivery_rate:Q", format=".2f"),
                alt.Tooltip("average_delay_days:Q", format=".2f"),
            ],
        )
        .properties(title="Volume versus delay-risk prioritization")
    )
    st.altair_chart(apply_chart_appearance(chart), width="stretch")


def render_geographic_risk_map(data: pd.DataFrame) -> None:
    st.subheader("Geographic delay-risk map")
    st.caption("Map of the current filtered selection. Each circle represents a customer-location cluster; larger and redder circles indicate more shipments and a higher calculated delayed-delivery rate.")
    map_data = data.copy()
    map_data["Latitude"] = pd.to_numeric(map_data["Latitude"], errors="coerce")
    map_data["Longitude"] = pd.to_numeric(map_data["Longitude"], errors="coerce")
    map_data = map_data.dropna(subset=["Latitude", "Longitude"])
    map_summary = (
        map_data.groupby(["Order Country English", "Latitude", "Longitude"], as_index=False)
        .agg(
            shipments=("delivery_delay_gap", "size"),
            delayed_rate=("is_delayed", "mean"),
            average_delay_days=("delivery_delay_gap", "mean"),
        )
    )
    # Limit rendering to the largest 250 locations to prevent browser lag while
    # retaining the most operationally material clusters.
    map_summary = map_summary.sort_values("shipments", ascending=False).head(250).copy()
    map_summary["delayed_rate_pct"] = (map_summary["delayed_rate"] * 100).round(2)
    map_summary["average_delay_days"] = map_summary["average_delay_days"].round(2)
    map_summary["radius"] = map_summary["shipments"].clip(lower=1).pow(0.5) * 17000
    map_summary["color"] = map_summary["delayed_rate"].apply(
        lambda rate: [int(70 + 180 * rate), int(180 - 110 * rate), 90, 185]
    )

    if map_summary.empty:
        st.info("No valid coordinates are available for the selected filters.")
        return

    view_state = pdk.ViewState(
        latitude=float(map_summary["Latitude"].mean()),
        longitude=float(map_summary["Longitude"].mean()),
        zoom=1,
        pitch=0,
    )
    layer = pdk.Layer(
        "ScatterplotLayer",
        data=map_summary,
        get_position="[Longitude, Latitude]",
        get_radius="radius",
        get_fill_color="color",
        pickable=True,
        opacity=0.75,
    )
    palette = appearance_tokens(st.session_state.get(APPEARANCE_KEY, "Dark"))
    tooltip = {
        "html": "<b>{Order Country English}</b><br/>Shipments: {shipments}<br/>Delayed rate: {delayed_rate_pct}%<br/>Average delay: {average_delay_days} days",
        "style": {"backgroundColor": palette["tooltip_bg"], "color": palette["tooltip_text"]},
    }
    st.pydeck_chart(
        pdk.Deck(
            layers=[layer],
            initial_view_state=view_state,
            tooltip=tooltip,
            map_style=palette["map_style"],
        ),
        width="stretch",
    )


def render_key_insights(data: pd.DataFrame) -> None:
    st.subheader("Decision-ready insights")
    mode_summary = performance_by(data, "Shipping Mode")
    region_summary = performance_by(data, "Order Region")
    highest_risk_mode = mode_summary.sort_values(["delayed_delivery_rate", "shipments"], ascending=[False, False]).iloc[0]
    material_regions = region_summary[region_summary["shipments"] >= 1000]
    if material_regions.empty:
        material_regions = region_summary
    highest_risk_region = material_regions.sort_values(["delayed_delivery_rate", "shipments"], ascending=[False, False]).iloc[0]

    first, second = st.columns(2)
    first.info(
        f"**Shipping-mode priority — {highest_risk_mode['Shipping Mode']}**  \n"
        f"{highest_risk_mode['delayed_delivery_rate']:.2f}% delayed across {int(highest_risk_mode['shipments']):,} shipments, "
        f"with an average delay gap of {highest_risk_mode['average_delay_days']:.2f} days."
    )
    second.warning(
        f"**Regional priority — {highest_risk_region['Order Region']}**  \n"
        f"{highest_risk_region['delayed_delivery_rate']:.2f}% delayed across {int(highest_risk_region['shipments']):,} shipments."
    )
    st.caption("Insights recalculate after filters are applied. They describe association in this historical dataset; they do not prove a single root cause.")


def render_recommendations(data: pd.DataFrame) -> None:
    st.subheader("Recommended operational actions")
    mode_summary = performance_by(data, "Shipping Mode")
    region_summary = performance_by(data, "Order Region")
    weakest_mode = mode_summary.sort_values(["delayed_delivery_rate", "shipments"], ascending=[False, False]).iloc[0]
    high_volume_region = region_summary.sort_values("shipments", ascending=False).iloc[0]

    st.markdown(
        f"1. **Review the {weakest_mode['Shipping Mode']} service promise.** It has a {weakest_mode['delayed_delivery_rate']:.2f}% calculated delayed-delivery rate across {int(weakest_mode['shipments']):,} shipments. Compare scheduled lead time with actual carrier performance before changing SLAs.\n"
        f"2. **Prioritize {high_volume_region['Order Region']} for operational monitoring.** It has the largest shipment volume in the current view ({int(high_volume_region['shipments']):,} shipments), so even modest delay reduction can affect many orders.\n"
        "3. **Use the regional priority matrix before allocating improvement effort.** High-volume, high-delay regions should be investigated before low-volume outliers.\n"
        "4. **Keep calculated delivery delay separate from the source risk flag.** The source field and actual-versus-scheduled calculation are not identical in this dataset."
    )
    with st.expander("Metric definitions and scope"):
        st.markdown(
            "- **Delivery delay gap:** actual shipping days minus scheduled shipping days.\n"
            "- **Delayed delivery:** a positive delivery delay gap.\n"
            "- **On-time or early:** a zero or negative delivery delay gap.\n"
            "- **Scope:** this dashboard diagnoses historical patterns; it does not predict future delays or prove root causes."
        )


def render_delay_prediction(data: pd.DataFrame) -> None:
    st.subheader("Machine-learning delay prediction")
    st.caption("Historical risk estimate using only fields available before delivery. It supports prioritization; it is not a guarantee of a future outcome.")
    if not st.checkbox("Load delay prediction model", value=False, help="The model is loaded only when needed so filtering stays fast."):
        st.info("Select 'Load delay prediction model' when you want to estimate delay risk.")
        return
    model = load_delay_model(str(DATA_PATH))
    first, second, third = st.columns(3)
    first.metric(
        "Validation accuracy", f"{model.accuracy * 100:.1f}%",
        help="Share of held-out historical records classified correctly at the 0.50 threshold. It is not a future-delivery guarantee.",
        border=True, height="stretch",
    )
    second.metric(
        "Validation ROC-AUC", f"{model.roc_auc:.3f}",
        help="How well the model ranks historically delayed shipments above non-delayed shipments. 0.50 is random ranking; 1.00 is perfect ranking.",
        border=True, height="stretch",
    )
    third.metric(
        "Model target", "Delayed delivery",
        help="The historical outcome where actual shipping days exceeded scheduled shipping days.",
        border=True, height="stretch",
    )

    defaults = prediction_input_defaults(data)
    with st.form("delay_prediction_form"):
        input_values: dict[str, object] = {}
        for index, column in enumerate(CATEGORICAL_COLUMNS):
            choices = option_values(data, column)
            default_index = choices.index(str(defaults[column])) if str(defaults[column]) in choices else 0
            input_values[column] = st.selectbox(column, choices, index=default_index, key=f"prediction_{index}")
        numeric_columns = st.columns(3)
        for index, column in enumerate(NUMERIC_COLUMNS):
            with numeric_columns[index % 3]:
                input_values[column] = st.number_input(column, value=float(defaults[column]), key=f"prediction_number_{index}")
        submitted = st.form_submit_button("Estimate delay risk", width="stretch", icon=":material/analytics:")
    if submitted:
        probability = predict_delay_probability(model, input_values)
        severity = "High" if probability >= 0.70 else "Moderate" if probability >= 0.45 else "Lower"
        st.info(f"**{severity} predicted delay risk: {probability * 100:.1f}%**. Use this result to prioritize review, not to make an automated customer-impacting decision.")


def render_route_simulator(data: pd.DataFrame) -> None:
    st.subheader("Route optimization planning simulator")
    st.warning("Simulation only: the supplied dataset has customer coordinates, but no warehouse origin, road network, traffic, carrier cost, or service-time data. This creates a nearest-neighbour visit sequence, not a real navigation route.")
    first, second, third = st.columns(3)
    with first:
        origin_lat = st.number_input("Planning origin latitude", value=0.0, min_value=-90.0, max_value=90.0)
    with second:
        origin_lon = st.number_input("Planning origin longitude", value=0.0, min_value=-180.0, max_value=180.0)
    with third:
        stop_count = st.slider("High-volume stops", min_value=3, max_value=15, value=8)
    if st.button("Generate simulated visit plan", width="stretch", icon=":material/route:"):
        plan = simulated_route_plan(data, origin_lat, origin_lon, stop_count)
        st.metric("Simulated route distance", f"{plan['cumulative_distance_km'].iloc[-1]:,.1f} km")
        st.dataframe(plan, width="stretch", hide_index=True)


def main() -> None:
    appearance = render_appearance_control()
    apply_signal_flow_style(appearance)
    st.markdown('<div class="signal-kicker">Signal &amp; Flow · operational analytics</div>', unsafe_allow_html=True)
    st.title("APL Logistics: Delivery Performance")
    st.markdown(
        """
        <div class="signal-header">
          <div>
            <strong>Delivery signals for informed operations</strong>
            <p>Use the filters to explore delivery performance, delay risk, shipping modes, and regional bottlenecks.</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not DATA_PATH.exists():
        st.error("Prepared data is missing. Run the Day 1 pipeline before starting the dashboard.")
        st.code("python run_day1.py --source 'C:\\path\\to\\APL_Logistics.csv'")
        st.stop()

    with st.spinner("Preparing your selected logistics view...", show_time=False):
        raw_data = load_data(str(DATA_PATH))
    data, has_active_filter = apply_filters(raw_data)
    if not has_active_filter:
        st.info("Select at least one filter from the sidebar to load delivery statistics, charts, and recommendations.")
        st.stop()
    if data.empty:
        st.warning("No shipments match the selected filters. Clear one or more filters and try again.")
        st.stop()

    render_overview(data)
    st.divider()
    render_delay_risk(data)
    st.divider()
    render_shipping_mode(data)
    st.divider()
    render_regional_analysis(data)
    st.divider()
    render_geographic_risk_map(data)
    st.divider()
    render_priority_matrix(data)
    st.divider()
    render_key_insights(data)
    st.divider()
    render_recommendations(data)
    st.divider()
    render_delay_prediction(data)
    st.divider()
    render_route_simulator(data)


if __name__ == "__main__":
    main()
