"""Percentile 정규화 + Diffusion Index 계산.

설계 (사용자 확정):
- Percentile: 지표별 전체 보유 히스토리를 기준으로 최신값의 percentile rank 계산
  (지표마다 lookback 길이가 다름 — VIX는 1990~, HY_SPREAD는 2023~ 등)
- Diffusion Index: 각 지표의 percentile이 임계값(기본 80, 즉 상위 20%)을 넘으면
  "위험 신호"로 카운트, 전체 지표 중 신호가 켜진 비율(%)을 지수로 사용
- higher_is_riskier=false인 지표는 방향을 반대로 뒤집어서(1 - percentile) 계산
"""

import os
from dataclasses import dataclass

import pandas as pd
from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

RISK_THRESHOLD_PERCENTILE = 80  # 상위 20% = 위험 신호


def _config(key: str) -> str:
    """로컬(.env)에서는 os.environ, Streamlit Cloud에서는 st.secrets에서 값을 읽는다."""
    value = os.environ.get(key)
    if value:
        return value
    import streamlit as st

    return st.secrets[key]


def get_client() -> Client:
    return create_client(_config("SUPABASE_URL"), _config("SUPABASE_SERVICE_KEY"))


@dataclass
class IndicatorSnapshot:
    code: str
    name_kr: str
    category: str
    latest_date: str
    latest_value: float
    percentile: float  # 0~100, higher_is_riskier 방향으로 정규화됨
    is_risk_signal: bool


PAGE_SIZE = 1000  # PostgREST 기본 응답 제한


def fetch_indicator_history(client: Client, code: str) -> pd.DataFrame:
    rows = []
    start = 0
    while True:
        resp = (
            client.table("indicator_values")
            .select("date, value")
            .eq("indicator_code", code)
            .order("date")
            .range(start, start + PAGE_SIZE - 1)
            .execute()
        )
        rows.extend(resp.data)
        if len(resp.data) < PAGE_SIZE:
            break
        start += PAGE_SIZE
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    return df


def compute_percentile(df: pd.DataFrame, higher_is_riskier: bool) -> float:
    """전체 히스토리 대비 최신값의 percentile rank(0~100)를 계산한다."""
    ranks = df["value"].rank(pct=True)
    latest_percentile = float(ranks.iloc[-1]) * 100
    if not higher_is_riskier:
        latest_percentile = 100 - latest_percentile
    return latest_percentile


def compute_all_snapshots(client: Client) -> list[IndicatorSnapshot]:
    indicators_resp = client.table("indicators").select("*").execute()
    snapshots = []
    for indicator in indicators_resp.data:
        code = indicator["code"]
        df = fetch_indicator_history(client, code)
        if df.empty:
            continue
        percentile = compute_percentile(df, indicator["higher_is_riskier"])
        last_row = df.iloc[-1]
        snapshots.append(
            IndicatorSnapshot(
                code=code,
                name_kr=indicator["name_kr"],
                category=indicator["category"],
                latest_date=last_row["date"].date().isoformat(),
                latest_value=float(last_row["value"]),
                percentile=percentile,
                is_risk_signal=percentile >= RISK_THRESHOLD_PERCENTILE,
            )
        )
    return snapshots


def compute_diffusion_index(snapshots: list[IndicatorSnapshot]) -> float:
    """위험 신호가 켜진 지표 비율(%)."""
    if not snapshots:
        return 0.0
    flagged = sum(1 for s in snapshots if s.is_risk_signal)
    return flagged / len(snapshots) * 100


if __name__ == "__main__":
    client = get_client()
    snapshots = compute_all_snapshots(client)
    for s in snapshots:
        flag = "⚠️" if s.is_risk_signal else "  "
        print(f"{flag} {s.code:20s} {s.latest_date}  value={s.latest_value:>8.2f}  percentile={s.percentile:5.1f}")
    print(f"\nDiffusion Index: {compute_diffusion_index(snapshots):.1f}%")
