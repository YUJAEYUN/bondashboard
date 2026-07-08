"""Credit Risk Dashboard — Streamlit 앱.

실행: streamlit run app.py
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    RISK_THRESHOLD_PERCENTILE,
    compute_all_snapshots,
    compute_diffusion_index,
    fetch_indicator_history,
    get_client,
)

st.set_page_config(page_title="Credit Risk Dashboard", layout="wide")

CATEGORY_LABELS = {
    "us_credit": "미국 신용",
    "us_vol": "미국 변동성",
    "us_stress": "미국 금융스트레스",
    "us_funding_component": "미국 자금조달 (원시 컴포넌트)",
}


@st.cache_data(ttl=600)
def load_data():
    client = get_client()
    snapshots = compute_all_snapshots(client)
    histories = {s.code: fetch_indicator_history(client, s.code) for s in snapshots}
    return snapshots, histories


def sparkline(df: pd.DataFrame, threshold_value: float | None) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["date"], y=df["value"], mode="lines", line=dict(color="#4C78A8")))
    fig.update_layout(
        height=160,
        margin=dict(l=10, r=10, t=10, b=10),
        showlegend=False,
        xaxis=dict(showgrid=False),
        yaxis=dict(showgrid=False),
    )
    return fig


st.title("📊 Credit Risk Dashboard")
st.caption("개인용 크레디트 리스크 조기경보 대시보드 — FRED 기반 P0 지표")

snapshots, histories = load_data()

diffusion = compute_diffusion_index(snapshots)
flagged = [s for s in snapshots if s.is_risk_signal]

col1, col2 = st.columns([1, 3])
with col1:
    st.metric(
        "Diffusion Index",
        f"{diffusion:.1f}%",
        help=f"전체 {len(snapshots)}개 지표 중 percentile {RISK_THRESHOLD_PERCENTILE} 이상(상위 20%) 지표 비율",
    )
with col2:
    if flagged:
        st.warning("⚠️ 위험 신호: " + ", ".join(f"{s.name_kr} ({s.percentile:.0f}%ile)" for s in flagged))
    else:
        st.success("현재 위험 임계값을 넘은 지표가 없습니다.")

st.divider()

by_category: dict[str, list] = {}
for s in snapshots:
    by_category.setdefault(s.category, []).append(s)

for category, items in by_category.items():
    st.subheader(CATEGORY_LABELS.get(category, category))
    cols = st.columns(len(items))
    for col, s in zip(cols, items):
        with col:
            delta_color = "inverse" if s.is_risk_signal else "normal"
            st.metric(
                s.name_kr,
                f"{s.latest_value:.2f}",
                f"{s.percentile:.0f}%ile",
                delta_color=delta_color,
                help=f"기준일: {s.latest_date}",
            )
            df = histories[s.code]
            st.plotly_chart(sparkline(df, None), width="stretch", config={"displayModeBar": False})
