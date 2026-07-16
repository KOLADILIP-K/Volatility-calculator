#!/usr/bin/env python3
"""Calculate OHLC volatility metrics for daily, weekly, and monthly periods.

Usage:
    python volatility_calculator.py path/to/ohlc.csv
    python volatility_calculator.py path/to/ohlc.xlsx --sheet Prices --output results
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd


REQUIRED = ("date", "open", "high", "low", "close")
ALIASES = {
    "date": {"date", "datetime", "timestamp", "time", "datetimeutc", "tradedate"},
    "open": {"open", "openingprice"},
    "high": {"high", "highprice"},
    "low": {"low", "lowprice"},
    "close": {"close", "closingprice", "last", "ltp", "adjclose", "adjustedclose"},
}


def _normalise(name: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _find_columns(columns: pd.Index) -> dict[str, str]:
    normalised = {_normalise(column): str(column) for column in columns}
    found: dict[str, str] = {}
    for field, aliases in ALIASES.items():
        match = next((normalised[a] for a in aliases if a in normalised), None)
        if match is None:
            raise ValueError(
                f"Missing required '{field}' column. Available columns: {', '.join(map(str, columns))}"
            )
        found[field] = match
    return found


def read_ohlc(path: Path, sheet: str | int | None = None) -> pd.DataFrame:
    """Read and validate a CSV or Excel OHLC/OHLCV file."""
    suffix = path.suffix.lower()
    if suffix in {".csv", ".txt"}:
        raw = pd.read_csv(path, sep=None, engine="python")
    elif suffix in {".xlsx", ".xls", ".xlsm"}:
        raw = pd.read_excel(path, sheet_name=sheet if sheet is not None else 0)
    else:
        raise ValueError("Input must be a CSV, TXT, XLS, XLSX, or XLSM file.")

    selected = _find_columns(raw.columns)
    data = raw[[selected[field] for field in REQUIRED]].rename(columns={v: k for k, v in selected.items()})
    data["date"] = pd.to_datetime(data["date"], errors="coerce", utc=True)
    for field in ("open", "high", "low", "close"):
        data[field] = pd.to_numeric(data[field], errors="coerce")
    data = data.dropna(subset=REQUIRED).sort_values("date").drop_duplicates("date", keep="last")
    if data.empty:
        raise ValueError("No valid OHLC records remain after parsing the input.")
    if (data["high"] < data["low"]).any():
        raise ValueError("Invalid OHLC data: at least one row has High lower than Low.")
    if ((data["open"] > data["high"]) | (data["open"] < data["low"]) |
            (data["close"] > data["high"]) | (data["close"] < data["low"])).any():
        raise ValueError("Invalid OHLC data: Open and Close must lie between Low and High.")
    return data.set_index("date")


def resample_ohlc(data: pd.DataFrame, frequency: str) -> pd.DataFrame:
    """Aggregate any bar interval into OHLC bars, omitting empty calendar periods."""
    bars = data.resample(frequency).agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    return bars.dropna(subset=["open", "high", "low", "close"])


def add_metrics(bars: pd.DataFrame, atr_period: int) -> pd.DataFrame:
    """Add range, OHLC path proxy, true range, and Wilder ATR."""
    result = bars.copy()
    result["range"] = result["high"] - result["low"]
    # Both intrabar extreme orders are possible. The smaller feasible O-H-L-C/O-L-H-C
    # route is an unbiased, repeatable OHLC-only estimate of price path length.
    route_high_first = (result["open"] - result["high"]).abs() + result["range"] + (result["low"] - result["close"]).abs()
    route_low_first = (result["open"] - result["low"]).abs() + result["range"] + (result["high"] - result["close"]).abs()
    result["path_traced"] = pd.concat([route_high_first, route_low_first], axis=1).min(axis=1)
    previous_close = result["close"].shift(1)
    result["true_range"] = pd.concat(
        [result["range"], (result["high"] - previous_close).abs(), (result["low"] - previous_close).abs()], axis=1
    ).max(axis=1)
    result["atr"] = result["true_range"].ewm(alpha=1 / atr_period, adjust=False, min_periods=atr_period).mean()
    return result


def calculate(data: pd.DataFrame, atr_period: int) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    frequencies = {"Daily": "1D", "Weekly": "W-FRI", "Monthly": "ME"}
    series = {name: add_metrics(resample_ohlc(data, frequency), atr_period) for name, frequency in frequencies.items()}
    summary_rows = []
    for name, frame in series.items():
        atr = frame["atr"].dropna()
        summary_rows.append({
            "timeframe": name,
            "bars": len(frame),
            "average_range": frame["range"].mean(),
            "average_path_traced": frame["path_traced"].mean(),
            "latest_atr": atr.iloc[-1] if not atr.empty else None,
            "atr_period": atr_period,
        })
    return pd.DataFrame(summary_rows), series


def main() -> None:
    parser = argparse.ArgumentParser(description="Reusable OHLC/OHLCV volatility calculator")
    parser.add_argument("input", type=Path, help="CSV or Excel file containing Date, Open, High, Low, and Close columns")
    parser.add_argument("--sheet", help="Excel worksheet name or zero-based number (default: first sheet)")
    parser.add_argument("--output", type=Path, default=Path("output"), help="Directory for CSV and JSON results")
    parser.add_argument("--atr-period", type=int, default=14, help="Wilder ATR lookback in bars (default: 14)")
    args = parser.parse_args()
    if args.atr_period < 1:
        parser.error("--atr-period must be positive")
    if not args.input.is_file():
        parser.error(f"Input file not found: {args.input}")
    sheet: str | int | None = int(args.sheet) if args.sheet and args.sheet.isdigit() else args.sheet
    data = read_ohlc(args.input, sheet)
    summary, series = calculate(data, args.atr_period)
    args.output.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.output / "volatility_summary.csv", index=False, float_format="%.6f")
    for name, frame in series.items():
        frame.to_csv(args.output / f"{name.lower()}_metrics.csv", index_label="period", float_format="%.6f")
    metadata = {"source": str(args.input), "valid_input_rows": len(data), "atr_period": args.atr_period}
    (args.output / "run_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Processed {len(data):,} valid OHLC rows.")
    print(summary.to_string(index=False, float_format=lambda value: f"{value:,.4f}"))
    print(f"Results saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
