"""Streamlit upload dashboard for the generic OHLC volatility calculator."""

from __future__ import annotations

import io
import re
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from volatility_calculator import calculate, read_ohlc


def safe_symbol(symbol: str) -> str:
    """Return a filename-safe version of a user-entered stock symbol."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", symbol.strip().upper()).strip("._-") or "STOCK"


def make_download(summary: pd.DataFrame, series: dict[str, pd.DataFrame], symbol: str, atr_period: int) -> bytes:
    """Bundle summary and all per-timeframe calculations into one ZIP download."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{symbol}_volatility_summary.csv", summary.to_csv(index=False, float_format="%.6f"))
        for timeframe, frame in series.items():
            archive.writestr(
                f"{symbol}_{timeframe.lower()}_metrics.csv",
                frame.to_csv(index_label="period", float_format="%.6f"),
            )
        archive.writestr(
            "README.txt",
            "Volatility calculator results\n"
            f"Symbol: {symbol}\nATR lookback: {atr_period} bars\n\n"
            "Average Path Traced uses the shortest feasible OHLC path: "
            "min(|O-H| + |H-L| + |L-C|, |O-L| + |L-H| + |H-C|).\n"
            "ATR is Wilder-smoothed True Range.\n",
        )
    return buffer.getvalue()


st.set_page_config(page_title="OHLC Volatility Dashboard", page_icon="📈", layout="wide")
st.title("OHLC Volatility Dashboard")
st.caption("Upload an OHLC/OHLCV CSV or Excel file, specify the stock symbol, and download the calculations.")

with st.sidebar:
    st.header("Input")
    symbol_input = st.text_input("Stock symbol", placeholder="e.g. NIFTY50", help="Used in the downloaded file names.")
    atr_period = st.number_input("ATR period (bars)", min_value=1, value=14, step=1)
    uploaded_file = st.file_uploader("OHLC/OHLCV file", type=["csv", "txt", "xls", "xlsx", "xlsm"])

st.info("Required columns: Date/Datetime/Timestamp, Open, High, Low, and Close. Volume and Open Interest are optional.")

if uploaded_file is None:
    st.stop()
if not symbol_input.strip():
    st.warning("Enter a stock symbol to label the download.")
    st.stop()

symbol = safe_symbol(symbol_input)
suffix = Path(uploaded_file.name).suffix.lower()
try:
    with tempfile.TemporaryDirectory() as temp_dir:
        input_path = Path(temp_dir) / f"upload{suffix}"
        input_path.write_bytes(uploaded_file.getvalue())
        data = read_ohlc(input_path)
        summary, series = calculate(data, int(atr_period))
except Exception as error:
    st.error(f"Could not process this file: {error}")
    st.stop()

st.success(f"Processed {len(data):,} valid OHLC rows for {symbol}.")
metrics = st.columns(3)
for column, row in zip(metrics, summary.itertuples(index=False)):
    column.metric(f"{row.timeframe} average range", f"{row.average_range:,.2f}")
    column.caption(f"Path traced: {row.average_path_traced:,.2f} | ATR({row.atr_period}): "
                   f"{'Not available' if pd.isna(row.latest_atr) else f'{row.latest_atr:,.2f}'}")

st.subheader("Summary")
display_summary = summary.rename(columns={
    "timeframe": "Timeframe", "bars": "Bars", "average_range": "Average Range",
    "average_path_traced": "Average Path Traced", "latest_atr": f"Latest ATR({int(atr_period)})",
    "atr_period": "ATR Period",
})
st.dataframe(display_summary, use_container_width=True, hide_index=True)

st.subheader("Average range comparison")
st.bar_chart(summary.set_index("timeframe")["average_range"])

download = make_download(summary, series, symbol, int(atr_period))
st.download_button(
    "Download results (.zip)",
    data=download,
    file_name=f"{symbol}_volatility_results.zip",
    mime="application/zip",
    type="primary",
)

with st.expander("Calculation methodology"):
    st.markdown(
        "- **Average Range:** mean of `High - Low` for each timeframe.\n"
        "- **Average Path Traced:** the shortest feasible OHLC route, because the order of the high and low is unknown from OHLC data.\n"
        "- **ATR:** Wilder-smoothed True Range, calculated separately for Daily, Weekly, and Monthly bars."
    )
