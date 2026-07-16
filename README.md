# Generic OHLC/OHLCV Volatility Calculator

This calculator accepts a valid CSV, TXT, XLS, XLSX, or XLSM OHLC/OHLCV dataset and generates Daily, Weekly, and Monthly volatility metrics without changing the code for a particular index.


## Dashboard preview

![OHLC Volatility Dashboard](screenshots/dashboard.png)

```powershell
streamlit run dashboard.py
```

In the browser, enter the stock symbol, select the ATR period if needed, upload a CSV or Excel file, then choose **Download results (.zip)**. The ZIP filename includes the stock symbol and contains the summary plus Daily, Weekly, and Monthly calculation files.

## Command-line run

```powershell
python volatility_calculator.py "path\to\your\prices.csv" --output output
```

For Excel, the first worksheet is used by default. Select another worksheet with `--sheet SheetName`. The default ATR lookback is 14 bars; change it with `--atr-period 14` if required.

## Accepted columns

The input must contain Date/Datetime/Timestamp and Open, High, Low, Close. Column names are case-insensitive and may contain spaces or underscores. Volume and open interest are accepted but not required. Rows with missing required values are excluded; timestamps are sorted and duplicate timestamps retain the final record.

## Methodology

The source bars are grouped into trading-observed calendar periods: Daily (`1D`), Weekly ending Friday (`W-FRI`), and Monthly. For every resulting period, Open is the first open, High is the maximum high, Low is the minimum low, and Close is the last close. Empty weekends/holidays are omitted.

| Metric | Formula / interpretation |
|---|---|
| Average Range | Mean of `High - Low` for all bars in the timeframe. |
| Average Path Traced | Mean of the smallest feasible OHLC price route: `min(|O-H| + |H-L| + |L-C|, |O-L| + |L-H| + |H-C|)`. OHLC data does not reveal whether the high or low occurred first, so the shorter of the two possible routes is a consistent conservative estimate of total price movement. |
| True Range | `max(High-Low, |High-previous Close|, |Low-previous Close|)`. |
| ATR | Wilder-smoothed True Range with a 14-bar lookback. The summary reports the most recent available ATR(14) for each timeframe. |

## Output files

- `volatility_summary.csv` - required summary table: average range, average path traced, latest ATR, and bar count for each timeframe.
- `daily_metrics.csv`, `weekly_metrics.csv`, `monthly_metrics.csv` - individual period calculations, including range, path traced, true range, and ATR.
- `run_metadata.json` - source, valid input-row count, and ATR lookback used.

## Output preview

![Volatility calculation output](screenshots/Output.png)

## Assumptions

1. Prices are already adjusted consistently; no corporate-action adjustment is performed.
2. `High >= Low`, and Open/Close must be within that range. The calculator stops with a clear error if the data violates these OHLC rules.
3. Fourteen bars is the standard ATR convention and is applied independently to daily, weekly, and monthly data. If there are fewer than 14 bars in a timeframe, its latest ATR is blank rather than estimated from insufficient history.
4. The path-traced metric is an OHLC-only estimate, not tick-by-tick realized path; intrabar ordering is unknowable from OHLC data alone.
