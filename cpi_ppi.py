import requests
import pandas as pd
from io import StringIO
from dash import Dash, dcc, html, Input, Output, State, dash_table
import plotly.express as px
import datetime

START_YEAR_DEFAULT = 2022
END_YEAR_DEFAULT = 2025
WB_CPI_IND = "FP.CPI.TOTL.ZG"
WB_WPI_IND = "FP.WPI.TOTL"
FRED_PPI_SERIES = "PPIACO"
WB_COUNTRY_CODES = {"US": "USA", "IN": "IND"}

def fetch_worldbank_indicator(indicator, iso3_countries, start, end):
    country_list = ";".join(iso3_countries)
    url = f"https://api.worldbank.org/v2/country/{country_list}/indicator/{indicator}?date={start}:{end}&format=json&per_page=2000"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()
    if len(data) < 2:
        return pd.DataFrame()
    df = pd.json_normalize(data[1])
    df = df[["country.value", "countryiso3code", "date", "value"]]
    df.columns = ["country", "countryiso3code", "year", "value"]
    df["year"] = df["year"].astype(int)
    return df

def fetch_fred_monthly_series_csv(series_id, start_date, end_date):
    csv_url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&start_date={start_date}&end_date={end_date}"
    r = requests.get(csv_url, timeout=30)
    r.raise_for_status()
    df = pd.read_csv(StringIO(r.text), parse_dates=["DATE"])
    df = df.rename(columns={"DATE": "date", series_id: series_id})
    df = df.set_index("date")
    return df

def prepare_inflation_dataset(start_year, end_year):
    years = list(range(start_year, end_year + 1))
    final = pd.DataFrame({"year": years}).set_index("year")

    # CPI % (World Bank)
    wb_countries = [WB_COUNTRY_CODES[c] for c in WB_COUNTRY_CODES]
    try:
        cpi_raw = fetch_worldbank_indicator(WB_CPI_IND, wb_countries, start_year, end_year)
        cpi_pivot = cpi_raw.pivot(index="year", columns="country", values="value")
    except Exception:
        cpi_pivot = pd.DataFrame(index=years)

    def find_col(df, keys):
        if df is None or df.empty:
            return None
        for col in df.columns:
            for k in keys:
                if k.lower() in str(col).lower():
                    return col
        return None

    col_india_cpi = find_col(cpi_pivot, ["India", "IND"])
    col_us_cpi = find_col(cpi_pivot, ["United", "USA", "US"])

    final["India_CPI_annual_pct"] = cpi_pivot[col_india_cpi] if col_india_cpi is not None else pd.NA
    final["US_CPI_annual_pct"] = cpi_pivot[col_us_cpi] if col_us_cpi is not None else pd.NA

    # WPI (World Bank index) -> YoY% for India
    try:
        wpi_raw = fetch_worldbank_indicator(WB_WPI_IND, ["IND", "USA"], start_year, end_year)
        wpi_pivot = wpi_raw.pivot(index="year", columns="country", values="value")
        wpi_pct = wpi_pivot.pct_change() * 100
    except Exception:
        wpi_pct = pd.DataFrame(index=years)

    col_india_wpi = find_col(wpi_pct, ["India", "IND"])
    final["India_WPI_YoY_pct"] = (wpi_pct[col_india_wpi] if (col_india_wpi in (wpi_pct.columns if not wpi_pct.empty else [])) else pd.NA)

    # US PPI from FRED: monthly -> calendar-year average -> YoY%
    try:
        start_date = f"{start_year}-01-01"
        end_date = f"{end_year}-12-31"
        fred_monthly = fetch_fred_monthly_series_csv(FRED_PPI_SERIES, start_date, end_date)
        fred_yearly_avg = fred_monthly.resample("Y").mean()
        fred_yearly_avg.index = fr
