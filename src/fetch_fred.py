"""FRED에서 P0 지표를 수집해 Supabase indicator_values에 upsert한다.

실행: python src/fetch_fred.py
"""

import os

import pandas as pd
import requests
from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

FRED_API_KEY = os.environ["FRED_API_KEY"]
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_SERVICE_KEY = os.environ["SUPABASE_SERVICE_KEY"]

FRED_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

# indicator_code -> fred_series_id (SOFR_IORB_SPREAD는 직접 계산하므로 제외)
DIRECT_SERIES = {
    "SOFR": "SOFR",
    "IORB": "IORB",
    "HY_SPREAD": "BAMLH0A0HYM2",
    "NFCI": "NFCI",
    "VIX": "VIXCLS",
}


def fetch_series(series_id: str) -> pd.DataFrame:
    resp = requests.get(
        FRED_BASE_URL,
        params={
            "series_id": series_id,
            "api_key": FRED_API_KEY,
            "file_type": "json",
        },
        timeout=30,
    )
    resp.raise_for_status()
    observations = resp.json()["observations"]
    df = pd.DataFrame(observations)[["date", "value"]]
    df = df[df["value"] != "."]  # FRED는 결측치를 "."으로 표기
    df["value"] = df["value"].astype(float)
    return df


def upsert_indicator_values(client: Client, indicator_code: str, df: pd.DataFrame) -> None:
    rows = [
        {"indicator_code": indicator_code, "date": row.date, "value": row.value}
        for row in df.itertuples(index=False)
    ]
    if not rows:
        return
    client.table("indicator_values").upsert(rows, on_conflict="indicator_code,date").execute()


def main() -> None:
    client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

    series_data: dict[str, pd.DataFrame] = {}
    for indicator_code, fred_series_id in DIRECT_SERIES.items():
        print(f"fetching {indicator_code} ({fred_series_id})...")
        df = fetch_series(fred_series_id)
        series_data[indicator_code] = df
        upsert_indicator_values(client, indicator_code, df)
        print(f"  upserted {len(df)} rows")

    # SOFR - IORB 스프레드 계산 (겹치는 날짜만)
    print("computing SOFR_IORB_SPREAD...")
    sofr = series_data["SOFR"].rename(columns={"value": "sofr"})
    iorb = series_data["IORB"].rename(columns={"value": "iorb"})
    merged = sofr.merge(iorb, on="date", how="inner")
    merged["value"] = merged["sofr"] - merged["iorb"]
    spread_df = merged[["date", "value"]]
    upsert_indicator_values(client, "SOFR_IORB_SPREAD", spread_df)
    print(f"  upserted {len(spread_df)} rows")


if __name__ == "__main__":
    main()
