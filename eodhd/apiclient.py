#apiclient.py

import sys
import warnings
from json.decoder import JSONDecodeError
from enum import Enum
from datetime import datetime
from datetime import timedelta
from re import compile as re_compile
from typing import Any
import pandas as pd
import numpy as np
import requests
from requests import ConnectionError as requests_ConnectionError
from requests import Timeout as requests_Timeout
from rich.console import Console
from rich.progress import track

from eodhd.errors import EODHDHTTPError, EODHDConnectionError, EODHDTimeoutError

from eodhd.APIs import HistoricalDividendsAPI, UpcomingDividendsAPI
from eodhd.APIs import HistoricalSplitsAPI
from eodhd.APIs import TechnicalIndicatorAPI
from eodhd.APIs import LiveStockPricesAPI
from eodhd.APIs import LiveExtendedQuotesAPI
from eodhd.APIs import EconomicEventsDataAPI
from eodhd.APIs import InsiderTransactionsAPI
from eodhd.APIs import InsiderTransactionsV2API
from eodhd.APIs import FundamentalDataAPI
from eodhd.APIs import BulkEodSplitsDividendsDataAPI
from eodhd.APIs import UpcomgingEarningsAPI
from eodhd.APIs import EarningTrendsAPI
from eodhd.APIs import UpcomingIPOsAPI
from eodhd.APIs import UpcomingSplitsAPI
from eodhd.APIs import UpcomingDividendsAPI
from eodhd.APIs import MacroIndicatorsAPI
from eodhd.APIs import ListOfExchangesAPI
from eodhd.APIs import TradingHours_StockMarketHolidays_SymbolsChangeHistoryAPI
from eodhd.APIs import StockMarketScreenerAPI
from eodhd.APIs import FinancialNewsAPI
from eodhd.APIs import IntradayDataAPI
from eodhd.APIs import EodHistoricalStockMarketDataAPI
from eodhd.APIs import StockMarketTickDataAPI
from eodhd.APIs import HistoricalMarketCapitalizationAPI
from eodhd.APIs import CBOEIndexFeedAPI
from eodhd.APIs import IDMappingAPI
from eodhd.APIs import CommoditiesAPI

# New core endpoints
from eodhd.APIs import SearchAPI
from eodhd.APIs import LogoAPI
from eodhd.APIs import UserAPI
from eodhd.APIs import BulkFundamentalsAPI
from eodhd.APIs import TreasuryAPI
from eodhd.APIs import ExchangeDetailsV2API
from eodhd.APIs import CongressionalTradesAPI
from eodhd.APIs import CreditSovereignRiskAPI
from eodhd.APIs import SanctionsAPI
from eodhd.APIs import InterestRatesAPI
from eodhd.APIs import RealEstateAPI
from eodhd.APIs import EtfHoldingsAPI

#Marketplace endpoints
from eodhd.APIs import MPIndexComponentsAPI
from eodhd.APIs import MPIndicesListAPI
from eodhd.APIs import MPUSOptionsContractsAPI
from eodhd.APIs import MPUSOptionsEODAPI
from eodhd.APIs import MPUSOptionsUnderlyingSymbolsAPI
from eodhd.APIs import MPInvestVerteAPI
from eodhd.APIs import MPUnicornbayExtrasAPI

# minimal traceback
sys.tracebacklimit = 1


class Interval(Enum):
    """Enum: infraday"""

    MINUTE = "1m"
    FIVEMINUTES = "5m"
    HOUR = "1h"
    ONEDAY = "d"
    WEEK = "w"
    MONTH = "m"


class DateUtils:
    """Utility class"""

    @staticmethod
    def str2datetime(_datetime: str):
        """Convert yyyy-mm-dd hh:mm:ss to datetime"""

        # Validate string datetime
        prog = re_compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        if not prog.match(_datetime):
            raise ValueError("Incorrect datetime format: yyyy-mm-dd hh:mm:ss")

        return datetime.strptime(_datetime, "%Y-%m-%d %H:%M:%S")

    @staticmethod
    def str2epoch(_datetime: str):
        """Convert yyyy-mm-dd hh:mm:ss to datetime"""

        # Validate string datetime
        prog = re_compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        if not prog.match(_datetime):
            raise ValueError("Incorrect datetime format: yyyy-mm-dd hh:mm:ss")

        return int(datetime.strptime(_datetime, "%Y-%m-%d %H:%M:%S").timestamp())

    @staticmethod
    def previous_day_last_second():
        """Returns the last second of the previous day"""

        yesterday = datetime.today() - timedelta(days=1)
        return str(yesterday.date()) + " 23:59:59"

    @staticmethod
    def previous_day_last_minute():
        """Returns the last minute of the previous day"""

        yesterday = datetime.today() - timedelta(days=1)
        return str(yesterday.date()) + " 23:59:00"


class APIClient:
    """API class"""

    def __init__(self, api_key: str, timeout: tuple = (5.0, 30.0)) -> None:
        # Validate API key
        prog = re_compile(r"^[A-z0-9.]{16,32}$")
        if api_key != "demo" and not prog.match(api_key):
            raise ValueError("API key is invalid")

        self._api_key = api_key
        self._api_url = "https://eodhd.com/api"
        self._timeout = timeout
        self._session = requests.Session()

        self.console = Console()

    def close(self):
        """Close the underlying HTTP session."""
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _rest_get(self, endpoint: str = "", uri: str = "", querystring: str = "") -> pd.DataFrame():
        """Generic REST GET — raises EODHDHTTPError/EODHDConnectionError/EODHDTimeoutError on failure."""

        if endpoint.strip() == "":
            raise ValueError("endpoint is empty!")

        url = f"{self._api_url}/{endpoint}/{uri}?api_token={self._api_key}&fmt=json{querystring}"

        try:
            resp = self._session.get(url, timeout=self._timeout)
        except requests_ConnectionError as err:
            raise EODHDConnectionError(str(err)) from err
        except requests_Timeout as err:
            raise EODHDTimeoutError(str(err)) from err

        if resp.status_code != 200:
            try:
                body = resp.text
            except Exception:
                body = ""
            try:
                data = resp.json()
                message = data.get("message", "") or str(data.get("errors", ""))
            except (JSONDecodeError, ValueError):
                message = ""
            raise EODHDHTTPError(
                status_code=resp.status_code,
                response_body=body,
                message=f"({resp.status_code}) {self._api_url} - {message}" if message else f"HTTP {resp.status_code}",
            )

        try:
            json_data = resp.json()
        except (JSONDecodeError, ValueError) as err:
            raise EODHDHTTPError(
                status_code=resp.status_code,
                response_body=resp.text,
                message=f"Invalid JSON response: {err}",
            ) from err

        if isinstance(json_data, list):
            return pd.DataFrame.from_dict(json_data)
        else:
            return pd.DataFrame(json_data, index=[0])

    def _strip_free_tier_warning(self, df_data: pd.DataFrame) -> pd.DataFrame:
        """Free API keys append a 'warning' column (e.g. data limited to one year)
        to historical responses. Surface the message and drop the column so the
        downstream fixed-width column relabelling does not raise a confusing
        "Length mismatch" pandas error (see issue #66)."""
        if "warning" in df_data.columns:
            messages = df_data["warning"].dropna()
            if not messages.empty:
                self.console.log("EODHD API warning:", messages.iloc[-1])
            df_data = df_data.drop(columns=["warning"])
            # Degenerate case: the response carried only the 'warning' column and
            # no market data. Dropping it leaves a column-less frame; return it
            # empty (0 rows) so the caller's `len(df_data) == 0` guard handles it
            # instead of crashing later on a missing date/OHLCV column (#66).
            if df_data.shape[1] == 0:
                return df_data.iloc[0:0]
        return df_data

    def get_exchanges(self) -> pd.DataFrame:
        """Get supported exchanges"""

        return self._rest_get("exchanges-list")

    def get_exchange_symbols(
            self,
            uri: str = "",
            delisted: bool = False,
            include_delisted: bool = False,
    ) -> pd.DataFrame:
        """Get supported exchange symbols.

        Parameters
        ----------
        uri : str
            Exchange code, e.g. "US".
        delisted : bool, optional
            If True, return delisted symbols only. Ignored if include_delisted=True.
        include_delisted : bool, optional
            If True, return both listed and delisted symbols in one DataFrame.

        Returns
        -------
        pd.DataFrame
        """
        try:
            if uri is None or str(uri).strip() == "":
                raise ValueError("endpoint uri is empty!")

            # allow 0/1 and True/False
            delisted = bool(delisted)
            include_delisted = bool(include_delisted)

            if not include_delisted:
                if delisted:
                    return self._rest_get("exchange-symbol-list", uri, "&delisted=1")
                return self._rest_get("exchange-symbol-list", uri)

            # include_delisted=True -> merge both
            listed_df = self._rest_get("exchange-symbol-list", uri)
            delisted_df = self._rest_get("exchange-symbol-list", uri, "&delisted=1")

            # If either is empty, return the other
            if listed_df is None or len(listed_df) == 0:
                return delisted_df if delisted_df is not None else pd.DataFrame()
            if delisted_df is None or len(delisted_df) == 0:
                return listed_df

            # Concatenate safely
            return pd.concat([listed_df, delisted_df], ignore_index=True)

        except ValueError as err:
            self.console.log(err)
            return pd.DataFrame()

    def get_historical_data(
        self,
        symbol: str,
        interval: str = Interval,
        iso8601_start: str = "",
        iso8601_end: str = "",
        results: int = 300,
    ) -> pd.DataFrame:
        """Initiates a REST API call"""

        # validate symbol
        prog = re_compile(r"^[A-z0-9-$\.+]{1,48}$")
        if not prog.match(symbol):
            raise ValueError(f"Symbol is invalid: {symbol}")

        # replace "." with "-" in markets
        if symbol.count(".") == 2:
            symbol = symbol.replace(".", "-", 1)

        # validate interval
        try:
            Interval(interval)
        except ValueError as err:
            self.console.log(err)
            return pd.DataFrame()

        # init dataframe
        df_data = pd.DataFrame()

        if interval == "d" or interval == "w" or interval == "m":
            # api expects epoch time

            re_date_only = re_compile(r"^\d{4}\-\d{2}-\d{2}$")
            re_iso8601 = re_compile(r"^\d{4}\-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")

            if iso8601_end == "" or ((iso8601_end != "" and not re_iso8601.match(iso8601_end)) and (iso8601_end != "" and not re_date_only.match(iso8601_end))):
                date_to = datetime.today().date()
            else:
                try:
                    if re_date_only.match(iso8601_end):
                        date_to = datetime.strptime(iso8601_end, "%Y-%m-%d").date()
                    elif re_iso8601.match(iso8601_end):
                        date_to = datetime.strptime(iso8601_end, "%Y-%m-%dT%H:%M:%S").date()
                    else:
                        date_to = datetime.today().date()
                except ValueError:
                    self.console.log("invalid end date (yyyy-mm-ddThh-mm-ss OR yyyy-mm-dd):", iso8601_end)
                    sys.exit()

            if iso8601_start == "" or ((iso8601_start != "" and not re_iso8601.match(iso8601_start)) and (iso8601_start != "" and not re_date_only.match(iso8601_start))):
                if interval == "1m":
                    date_from = date_to - timedelta(minutes=(results - 1))
                elif interval == "5m":
                    date_from = date_to - timedelta(minutes=((results * 5) - 1))
                elif interval == "1h":
                    date_from = date_to - timedelta(hours=(results - 1))
                else:
                    date_from = date_to - timedelta(days=(results - 1))
            else:
                try:
                    if re_date_only.match(iso8601_start):
                        date_from = datetime.strptime(iso8601_start, "%Y-%m-%d").date()
                    elif re_iso8601.match(iso8601_start):
                        date_from = datetime.strptime(iso8601_start, "%Y-%m-%dT%H:%M:%S").date()
                    else:
                        date_from = datetime.today().date()
                except ValueError:
                    self.console.log("invalid start date (yyyy-mm-ddThh-mm-ss OR yyyy-mm-dd):", iso8601_start)
                    sys.exit()

            df_data = self._rest_get("eod", symbol, f"&period={interval}&from={str(date_from)}&to={str(date_to)}")
            df_data = self._strip_free_tier_warning(df_data)

            if len(df_data) == 0:
                columns_eod = [
                    "symbol",
                    "interval",
                    "open",
                    "high",
                    "low",
                    "close",
                    "adjusted_close",
                    "volume",
                ]
                return pd.DataFrame(columns=columns_eod)

            if iso8601_start == "" and iso8601_end == "":
                df_data = df_data.tail(results)
            elif iso8601_start != "" and iso8601_end == "":
                df_data = df_data.head(results)

            df_data["symbol"] = symbol
            df_data["interval"] = interval

            # convert dataframe to a time series
            if interval == "d" or interval == "w" or interval == "m":
                tsidx = pd.DatetimeIndex(pd.to_datetime(df_data["date"]).dt.strftime("%Y-%m-%d"))
                df_data.set_index(tsidx, inplace=True)
                df_data = df_data.drop(columns=["date"])
            else:
                tsidx = pd.DatetimeIndex(pd.to_datetime(df_data["datetime"]).dt.strftime("%Y-%m-%d %H:%M:%S"))
                df_data.set_index(tsidx, inplace=True)
                df_data = df_data.drop(columns=["datetime"])

            df_data.columns = [
                "open",
                "high",
                "low",
                "close",
                "adjusted_close",
                "volume",
                "symbol",
                "interval",
            ]

            # set object type to display large floats
            df_data.fillna(0, inplace=True)
            df_data["open"] = df_data["open"].astype(object)
            df_data["high"] = df_data["high"].astype(object)
            df_data["low"] = df_data["low"].astype(object)
            df_data["close"] = df_data["close"].astype(object)
            df_data["adjusted_close"] = df_data["adjusted_close"].astype(object)
            df_data["volume"] = df_data["volume"].astype(object)

            return df_data[
                [
                    "symbol",
                    "interval",
                    "open",
                    "high",
                    "low",
                    "close",
                    "adjusted_close",
                    "volume",
                ]
            ]

        elif interval == "1m" or interval == "5m" or interval == "1h":
            # api expects date in yyyy-mm-dd format

            re_date_only = re_compile(r"^\d{4}\-\d{2}-\d{2}$")
            re_iso8601 = re_compile(r"^\d{4}\-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
            re_epoch = re_compile(r"^\d{10}$")

            if iso8601_end == "" or ((iso8601_end != "" and not re_iso8601.match(iso8601_end)) and (iso8601_end != "" and not re_date_only.match(iso8601_end))):
                date_to = str(int(datetime.today().timestamp()))
            else:
                try:
                    if re_date_only.match(iso8601_end):
                        date_to = str(int(datetime.strptime(iso8601_end, "%Y-%m-%d").timestamp()))
                    elif re_iso8601.match(iso8601_end):
                        date_to = str(int(datetime.strptime(iso8601_end, "%Y-%m-%dT%H:%M:%S").timestamp()))
                    elif re_epoch.match(iso8601_end):
                        date_to = str(iso8601_end)
                    else:
                        date_to = str(int(datetime.today().timestamp()))
                except ValueError:
                    self.console.log("invalid end date (yyyy-mm-ddThh-mm-ss OR yyyy-mm-dd OR nnnnnnnnnn):", iso8601_end)
                    sys.exit()

            LIMIT_FOR_1M = 120 # Limit for 1m interval
            if iso8601_start == "" or ((iso8601_start != "" and not re_iso8601.match(iso8601_start)) and (iso8601_start != "" and not re_date_only.match(iso8601_start))):
                if interval == "d":
                    date_from = str(int((datetime.fromtimestamp(int(date_to)) - timedelta(days=(results - 1))).timestamp()))
                elif interval == "w":
                    date_from = str(int((datetime.fromtimestamp(int(date_to)) - timedelta(weeks=((results - 1) - 1))).timestamp()))
                elif interval == "m":
                    date_from = str(int((datetime.fromtimestamp(int(date_to)) - timedelta(months=(results - 1))).timestamp()))
                else:
                    date_from = str(int((datetime.fromtimestamp(int(date_to)) - timedelta(days=(LIMIT_FOR_1M))).timestamp()))
            else:
                try:
                    if re_date_only.match(iso8601_start):
                        date_from = str(int(datetime.strptime(iso8601_start, "%Y-%m-%d").timestamp()))
                    elif re_iso8601.match(iso8601_start):
                        date_from = str(int(datetime.strptime(iso8601_start, "%Y-%m-%dT%H:%M:%S").timestamp()))
                    else:
                        date_from = str(int(datetime.today().timestamp()))
                except ValueError:
                    self.console.log("invalid start date (yyyy-mm-ddThh-mm-ss OR yyyy-mm-dd OR nnnnnnnnnn):", iso8601_start)
                    sys.exit()

            df_data = self._rest_get("intraday", symbol, f"&interval={interval}&from={str(date_from)}&to={str(date_to)}")
            df_data = self._strip_free_tier_warning(df_data)

            if len(df_data) == 0:
                columns_eod = [
                    "symbol",
                    "interval",
                    "open",
                    "high",
                    "low",
                    "close",
                    "adjusted_close",
                    "volume",
                ]
                return pd.DataFrame(columns=columns_eod)

            if iso8601_start == "" and iso8601_end == "":
                df_data = df_data.tail(results)
            elif iso8601_start != "" and iso8601_end == "":
                df_data = df_data.head(results)

            df_data["symbol"] = symbol
            df_data["interval"] = interval

            # convert dataframe to a time series
            if interval == "d" or interval == "w" or interval == "m":
                tsidx = pd.DatetimeIndex(pd.to_datetime(df_data["date"]).dt.strftime("%Y-%m-%d"))
                df_data.set_index(tsidx, inplace=True)
                df_data = df_data.drop(columns=["date"])
            else:
                tsidx = pd.DatetimeIndex(pd.to_datetime(df_data["datetime"]).dt.strftime("%Y-%m-%d %H:%M:%S"))
                df_data.set_index(tsidx, inplace=True)
                df_data = df_data.drop(columns=["datetime"])

            df_data.columns = [
                "epoch",
                "gmtoffset",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "symbol",
                "interval",
            ]

            # set object type to display large floats
            df_data.fillna(0, inplace=True)
            df_data["gmtoffset"] = df_data["gmtoffset"].astype(object)
            df_data["epoch"] = df_data["epoch"].astype(object)
            df_data["open"] = df_data["open"].astype(object)
            df_data["high"] = df_data["high"].astype(object)
            df_data["low"] = df_data["low"].astype(object)
            df_data["close"] = df_data["close"].astype(object)
            df_data["volume"] = df_data["volume"].astype(object)

            return df_data[
                [
                    "epoch",
                    "gmtoffset",
                    "symbol",
                    "interval",
                    "open",
                    "high",
                    "low",
                    "close",
                    "volume",
                ]
            ]

        else:
            self.console.log("invalid interval (1m, 5m, 1h, 1d, w, m):", iso8601_start)
            sys.exit()

    def get_historical_dividends_data(self, ticker, date_to=None, date_from=None) -> list:
        """Available args:
        ticker (required) - consists of two parts: [SYMBOL_NAME].[EXCHANGE_ID]. Example: AAPL.US
        date_from (not required) - date from with format Y-m-d. Example: 2000-01-01
        date_to (not required) - date from with format Y-m-d. Example: 2000-01-01
        If you skip date_from or date_to then you’ll get the maximum available data for the symbol.
        For more information visit: https://eodhistoricaldata.com/financial-apis/api-splits-dividends/
        """

        api_call = HistoricalDividendsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_historical_dividends_data(api_token=self._api_key, ticker=ticker, date_from=date_from, date_to=date_to)

    def get_historical_splits_data(self, ticker, date_to=None, date_from=None) -> list:
        """Available args:
        ticker (required) - consists of two parts: [SYMBOL_NAME].[EXCHANGE_ID]. Example: AAPL.US
        date_from (not required) - date from with format Y-m-d. Example: 2000-01-01
        date_to (not required) - date from with format Y-m-d. Example: 2000-01-01
        If you skip date_from or date_to then you’ll get the maximum available data for the symbol.
        For more information visit: https://eodhistoricaldata.com/financial-apis/api-splits-dividends/
        """

        api_call = HistoricalSplitsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_historical_splits_data(api_token=self._api_key, ticker=ticker, date_from=date_from, date_to=date_to)

    def get_technical_indicator_data(
        self,
        ticker: str,
        function: str,
        period: int = 50,
        date_from: str = None,
        date_to: str = None,
        order: str = "a",
        splitadjusted_only: str = "0",
        agg_period: str = None,
        fast_kperiod: int = None,
        slow_kperiod: int = None,
        slow_dperiod: int = None,
        fast_dperiod: int = None,
        fast_period: int = None,
        slow_period: int = None,
        signal_period: int = None,
        acceleration: float = None,
        maximum: float = None
    ) -> list:
        """Available args:
        ticker (required) - consists of two parts: [SYMBOL_NAME].[EXCHANGE_ID]. Example: AAPL.US
        function (required) – the function that will be applied to data series to get technical indicator data.
            All possible values for function parameter:
                                    ['avgvol', 'avgvolccy', 'sma', 'ema', 'wma', 'volatility', 'stochastic',
                                    'rsi', 'stddev', 'stochrsi', 'slope', 'dmi', 'adx', 'macd', 'atr',
                                    'cci', 'sar', 'bbands', 'format_amibroker', 'splitadjusted']
            Description for possible functions you get here:
            https://eodhistoricaldata.com/financial-apis/technical-indicators-api/
        period - the number of data points used to calculate each moving average value.
            Valid range from 2 to 100000 with the default value - 50.
        date_from (not required) - date from with format Y-m-d. Example: 2000-01-01
        date_to (not required) - date from with format Y-m-d. Example: 2000-01-01
        order - use 'a' for ascending dates (from old to new) and 'd' for descending dates (from new to old).
            By default, dates are shown in ascending order.
        splitadjusted_only - default value is '0'.
            By default, we calculate data for some functions by closes adjusted with splits and dividends.
            If you need to calculate the data by closes adjusted only with splits, set this parameter to '1'.
            Works with the following functions: sma, ema, wma, volatility, rsi, slope, and macd.

        For some functions can be used additional parameters:
        1. For splitadjusted:
            agg_period [optional] – aggregation period. Default value – 'd'. Possible values: d – daily, w – weekly, m – monthly.
        2. For stochastic:
            fast_kperiod [optional] – Fast K-period, the default value is 14. Valid range from 2 to 100000.
            slow_kperiod [optional] – Slow K-period, the default value is 3. Valid range from 2 to 100000.
            slow_dperiod [optional] – Slow D-period, the default value is 3. Valid range from 2 to 100000.
        3. For stochrsi:
            fast_kperiod [optional] – Fast K-period, the default value is 14. Valid range from 2 to 100000.
            fast_dperiod [optional] – Fast D-period, the default value is 14. Valid range from 2 to 100000.
        4. For macd:
            fast_period [optional] – the default value is 12. Valid range from 2 to 100000.
            slow_period [optional] – the default value is 26. Valid range from 2 to 100000.
            signal_period [optional] – the default value is 9. Valid range from 2 to 100000.
        5. For sar:
            acceleration [optional] – Acceleration Factor used up to the Maximum value. Default value – 0.02.
            maximum [optional] – Acceleration Factor Maximum value. Default value – 0.20.
        For those functions use this parameters to set periods.
        """

        api_call = TechnicalIndicatorAPI(session=self._session, timeout=self._timeout)
        return api_call.get_technical_indicator_data(
            api_token=self._api_key,
            ticker=ticker,
            function=function,
            period=period,
            date_from=date_from,
            date_to=date_to,
            order=order,
            splitadjusted_only=splitadjusted_only,
            agg_period=agg_period,
            fast_kperiod=fast_kperiod,
            slow_kperiod=slow_kperiod,
            slow_dperiod=slow_dperiod,
            fast_dperiod=fast_dperiod,
            fast_period=fast_period,
            slow_period=slow_period,
            signal_period=signal_period,
            acceleration=acceleration,
            maximum=maximum
        )

    def get_live_stock_prices(self, ticker, s=None) -> list:
        """Available args:
        ticker (required) - consists of two parts: [SYMBOL_NAME].[EXCHANGE_ID]. Example: AAPL.US
        s (not required) - add “s=” parameter to your function and you will be able to get data for multiple
            tickers at one request, all tickers should be separated with a comma. For example:
            api.get_live_stock_prices(ticker = "AAPL.US", s="VTI,EUR.FOREX")
        For more information visit: https://eodhistoricaldata.com/financial-apis/live-realtime-stocks-api/
        """

        api_call = LiveStockPricesAPI(session=self._session, timeout=self._timeout)
        return api_call.get_live_stock_prices(api_token=self._api_key, ticker=ticker, s=s)

    def get_us_extended_quotes(self, s, page_limit=None, page_offset=None, fmt=None) -> list:
        if fmt is not None and str(fmt).lower() != "json":
            raise ValueError("This library currently supports only fmt='json' for us-quote-delayed.")

        """Available args (Live v2 US Stocks — Extended/Delayed Quotes):

          api_token (required) - your API access token (if not already configured in the client)

          s (required) - one or more symbols in the format [SYMBOL].[EXCHANGE_ID], separated by commas.
              Example symbols: AAPL.US, TSLA.US
              Example request:
                https://eodhd.com/api/us-quote-delayed?s=AAPL.US,TSLA.US&api_token=YOUR_API_TOKEN&fmt=json

          page[limit] (optional) - number of symbols per page (max 100; defaults apply if omitted)

          page[offset] (optional) - pagination offset

        Returns:
          - meta.count: number of returned symbols
          - data: an object keyed by symbol (e.g., data["AAPL.US"]) containing the extended quote snapshot
            (bid/ask with sizes + event times, last trade price/time, OHLC, volume, change, averages,
             52-week high/low, market cap, P/E, dividends, issuer fields, etc.)
          - links.next: URL for the next page of results (or null)

        For more information visit:
          https://eodhd.com/financial-apis/live-v2-for-us-stocks-extended-quotes-2025
        """
        api_call = LiveExtendedQuotesAPI(session=self._session, timeout=self._timeout)
        return api_call.get_us_extended_quotes(
            api_token=self._api_key,
            symbols=s,
            page_limit=page_limit,
            page_offset=page_offset,
        )

    def get_economic_events_data(
        self,
        date_from: str = None,
        date_to: str = None,
        country: str = None,
        comparison: str = None,
        offset: int = None,
        limit: int = None,
    ) -> list:
        """Available args:
        date_from (not required) - date from with format Y-m-d. Example: 2000-01-01
        date_to (not required) - date from with format Y-m-d. Example: 2000-01-01
        country (not required) - The country code is in ISO 3166 format, has 2 symbols
        comparison (not required) - Possible values: mom, qoq, yoy
        offset (not required) - Possible values from 0 to 1000. Default value: 0
        limit (not required) - Possible values from 0 to 1000. Default value: 50.
        For more information visit: https://eodhistoricaldata.com/financial-apis/economic-events-data-api/
        """

        api_call = EconomicEventsDataAPI(session=self._session, timeout=self._timeout)
        return api_call.get_economic_events_data(
            api_token=self._api_key,
            date_from=date_from,
            date_to=date_to,
            country=country,
            comparison=comparison,
            offset=offset,
            limit=limit,
        )

    def get_insider_transactions_data(
        self,
        date_from: str = None,
        date_to: str = None,
        code: str = None,
        limit: int = None,
    ) -> list:
        """Obsolete legacy endpoint. Use get_insider_transactions_v2() for SEC Form 4 data.

        Available args:
        date_from (not required) - date from with format Y-m-d. Example: 2000-01-01
        date_to (not required) - date from with format Y-m-d. Example: 2000-01-01
        code (not required) - to get the data only for Apple Inc (AAPL), use AAPL.US or AAPL ticker code.
            By default, all possible symbols will be displayed.
        limit (not required) - the limit for entries per result, from 1 to 1000. Default value: 100.
        For more information visit: https://eodhistoricaldata.com/financial-apis/insider-transactions-api/
        """
        warnings.warn(
            "get_insider_transactions_data() is obsolete. "
            "Use get_insider_transactions_v2(symbol=...) for SEC Form 4 data.",
            DeprecationWarning,
            stacklevel=2,
        )

        api_call = InsiderTransactionsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_insider_transactions_data(
            api_token=self._api_key,
            date_from=date_from,
            date_to=date_to,
            code=code,
            limit=limit,
        )

    def get_insider_transactions_v2(
        self,
        symbol: str,
        page_offset: int = None,
        page_limit: int = None,
    ) -> dict:
        """Insider Transactions v2 (SEC Form 4): GET /sec-filings/{symbol}/form4

        Returns paginated SEC Form 4 filings parsed directly from EDGAR. Each filing
        contains non-derivative (direct stock) and derivative (options, RSUs, warrants)
        transactions plus referenced footnotes.

        Args:
            symbol: US ticker symbol (e.g. 'AAPL' or 'AAPL.US')
            page_offset: pagination offset (zero-based, default 0)
            page_limit: page size (1-100, default 20)

        Cost: 10 API calls per request. Plans: Fundamentals and All-In-One.

        For more information visit: https://eodhd.com/financial-apis/insider-transactions-api/
        """
        api_call = InsiderTransactionsV2API(session=self._session, timeout=self._timeout)
        return api_call.get_sec_filings_form4(
            api_token=self._api_key,
            symbol=symbol,
            page_offset=page_offset,
            page_limit=page_limit,
        )

    def get_fundamentals_data(self, ticker: str, filter: str = None, historical: int = None,
                              from_date: str = None, to_date: str = None, version: int = None,
                              no_cache: int = None) -> Any:
        """GET /api/fundamentals/{ticker}

        Returns the parsed JSON. A ``filter`` that narrows below the top level
        reshapes the response (e.g. ``General::Code`` returns a scalar string),
        so the return type is ``Any``: an unfiltered or top-level call yields a
        dict, a scalar filter yields a str (see issue #71)."""
        api_call = FundamentalDataAPI(session=self._session, timeout=self._timeout)
        return api_call.get_fundamentals_data(
            api_token=self._api_key, ticker=ticker, filter=filter, historical=historical,
            from_date=from_date, to_date=to_date, version=version, no_cache=no_cache,
        )

    def get_fundamentals_data_v1_1(self, ticker: str, filter: str = None, historical: int = None,
                                    from_date: str = None, to_date: str = None, version: int = None,
                                    no_cache: int = None) -> Any:
        """GET /api/v1.1/fundamentals/{ticker} — uses improved Earnings::Trend data

        Returns the parsed JSON. A ``filter`` that narrows below the top level
        reshapes the response (e.g. ``General::Code`` returns a scalar string),
        so the return type is ``Any``: an unfiltered or top-level call yields a
        dict, a scalar filter yields a str (see issue #71)."""
        api_call = FundamentalDataAPI(session=self._session, timeout=self._timeout)
        return api_call.get_fundamentals_data_v1_1(
            api_token=self._api_key, ticker=ticker, filter=filter, historical=historical,
            from_date=from_date, to_date=to_date, version=version, no_cache=no_cache,
        )

    def get_eod_splits_dividends_data(self, country="US", type=None, date=None, symbols=None, filter=None) -> list:
        """Available args:
        type (not required) - can get splits, empty or dividends.
            for splits function returns all splits for US stocks in bulk for a particular day
            for dividends function returns all dividends for US stocks in bulk for a particular day
            if type will remain empty then returns end-of-day data for US stocks in bulk for a particular day
        date (not required) - By default, the data for last trading day will be downloaded, but if you need any specific date
            you can add parameter
        symbols (not required) - To download last day data for several symbols, for example,
            for MSFT and AAPL, you can add the ‘symbols’ parameter. For non-US tickers,
            you should use the exchange code, for example, BMW.XETRA or SAP.F
            If you want get data for several codes you need to input in the next type of format: AAPL,BMW.XETRA,SAP.F
        For more information visit: https://eodhistoricaldata.com/financial-apis/bulk-api-eod-splits-dividends/
        """

        api_call = BulkEodSplitsDividendsDataAPI(session=self._session, timeout=self._timeout)
        return api_call.get_eod_splits_dividends_data(
            api_token=self._api_key,
            country=country,
            type=type,
            date=date,
            symbols=symbols,
            filter=filter,
        )

    def get_upcoming_earnings_data(self, from_date=None, to_date=None, symbols=None) -> list:
        """Available args:
        from_date (not required) - Format: YYYY-MM-DD. The start date for earnings data, if not provided, today will be used.
        to_date (not required) - Format: YYYY-MM-DD. The end date for earnings data, if not provided, today + 7 days will be used.
        symbols (not required) - OPTIONAL. You can request specific symbols to get historical and upcoming data.
            If ‘symbols’ used, then ‘from’ and ‘to’ parameters will be ignored.
            You can use one symbol: ‘AAPL.US’ or several symbols separated by a comma: ‘AAPL.US, MS’
        For more information visit: https://eodhistoricaldata.com/financial-apis/calendar-upcoming-earnings-ipos-and-splits/#Upcoming_Earnings_API
        """

        api_call = UpcomgingEarningsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_upcoming_earnings_data(
            api_token=self._api_key,
            from_date=from_date,
            to_date=to_date,
            symbols=symbols,
        )

    def get_earning_trends_data(self, symbols) -> list:
        """Available args:
        symbols (required) - You can request specific symbols to get historical and upcoming data.
            f ‘symbols’ used, then ‘from’ and ‘to’ parameters will be ignored.
            ou can use one symbol: ‘AAPL.US’ or several symbols separated by a comma: ‘AAPL.US, MS’
        For more information visit: https://eodhistoricaldata.com/financial-apis/calendar-upcoming-earnings-ipos-and-splits/#Earnings_Trends_API
        """
        api_call = EarningTrendsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_earning_trends_data(api_token=self._api_key, symbols=symbols)

    def get_upcoming_IPOs_data(self, from_date=None, to_date=None) -> list:
        """Available args:
        from_date (not required) - Format: YYYY-MM-DD. The start date for ipos data, if not provided, today will be used.
        to_date (not required) - Format: YYYY-MM-DD. The end date for ipos data, if not provided, today + 7 days will be used.
        For more information visit: https://eodhistoricaldata.com/financial-apis/calendar-upcoming-earnings-ipos-and-splits/#Upcoming_Earnings_API
        """

        api_call = UpcomingIPOsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_upcoming_IPOs_data(api_token=self._api_key, from_date=from_date, to_date=to_date)

    def get_upcoming_splits_data(self, from_date=None, to_date=None) -> list:
        """Available args:
        from_date (not required) - Format: YYYY-MM-DD. The start date for splits data, if not provided, today will be used.
        to_date (not required) - Format: YYYY-MM-DD. The end date for splits data, if not provided, today + 7 days will be used.
        For more information visit: https://eodhistoricaldata.com/financial-apis/calendar-upcoming-earnings-ipos-and-splits/#Upcoming_Earnings_API
        """

        api_call = UpcomingSplitsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_upcoming_splits_data(api_token=self._api_key, from_date=from_date, to_date=to_date)

    def get_upcoming_dividends_data(
            self,
            symbol=None,
            date_eq=None,
            date_from=None,
            date_to=None,
            page_limit=None,
            page_offset=None,
    ) -> list:
        """
        Upcoming Dividends Calendar (/calendar/dividends)

        Available args:
            symbol (optional) - Ticker, e.g. AAPL.US (required if date_eq is not provided)
            date_eq (optional) - Exact dividend date (YYYY-MM-DD) (required if symbol is not provided)
            date_from (optional) - Start date (YYYY-MM-DD)
            date_to (optional) - End date (YYYY-MM-DD)
            page_limit (optional) - page size (1–1000)
            page_offset (optional) - offset for pagination

        Note:
            API requires at least one of `symbol` or `date_eq`.
        """
        api_call = UpcomingDividendsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_upcoming_dividends_data(
            api_token=self._api_key,
            symbol=symbol,
            date_eq=date_eq,
            date_from=date_from,
            date_to=date_to,
            page_limit=page_limit,
            page_offset=page_offset,
        )

    def get_macro_indicators_data(self, country, indicator=None) -> list:
        """Available args:
        country (required) - Defines the country for which the indicator will be shown.
            The country should be defined in the Alpha-3 ISO format. Possible values: USA, FRA, DEU…
        indicator (not required) - Defines which macroeconomics data indicator will be shown.
            See the list of possible indicators below. The default value is ‘gdp_current_usd‘.
        All possible indicators will be avaliable on: https://eodhistoricaldata.com/financial-apis/macroeconomics-data-and-macro-indicators-api/
        """

        api_call = MacroIndicatorsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_macro_indicators_data(api_token=self._api_key, country=country, indicator=indicator)


    def get_list_of_exchanges(self):
        """Available args:
        Function returns list of avaliable exchanges
        """

        api_call = ListOfExchangesAPI(session=self._session, timeout=self._timeout)
        return api_call.get_list_of_exchanges(api_token=self._api_key)

    def get_list_of_tickers(self, code: str, delisted: int = 0, include_delisted: bool = False):
        """Get list of tickers for an exchange.

        Parameters
        ----------
        code : str
            Exchange code (e.g., "US", "NYSE", "NASDAQ", etc.).
        delisted : int, optional
            0 = listed only, 1 = delisted only. Ignored if include_delisted=True.
        include_delisted : bool, optional
            If True, returns both listed and delisted tickers.

        Notes
        -----
        - By default, the API returns only tickers that were active at least a month ago.
        - delisted=1 returns delisted tickers only.
        - include_delisted=True returns both listed and delisted tickers.
        """
        if code is None or str(code).strip() == "":
            raise ValueError("Parameter 'code' is required (exchange code).")

        # Allow 0/1 as well as True/False
        include_delisted = bool(include_delisted)

        if delisted not in (0, 1):
            raise ValueError("Parameter 'delisted' must be 0 or 1.")

        api_call = ListOfExchangesAPI(session=self._session, timeout=self._timeout)

        if not include_delisted:
            return api_call.get_list_of_tickers(api_token=self._api_key, delisted=delisted, code=code)

        # include_delisted=True: fetch both
        listed = api_call.get_list_of_tickers(api_token=self._api_key, delisted=0, code=code)
        delisted_list = api_call.get_list_of_tickers(api_token=self._api_key, delisted=1, code=code)

        if isinstance(listed, list) and isinstance(delisted_list, list):
            return listed + delisted_list

        if isinstance(listed, dict) and isinstance(delisted_list, dict):
            if "data" in listed and "data" in delisted_list and isinstance(listed["data"], list) and isinstance(
                    delisted_list["data"], list):
                merged = dict(listed)
                merged["data"] = listed["data"] + delisted_list["data"]
                # optional: recompute meta.total if present
                if "meta" in merged and isinstance(merged["meta"], dict):
                    total = None
                    try:
                        total = len(merged["data"])
                    except Exception:
                        total = None
                    if total is not None:
                        merged["meta"]["total"] = total
                return merged

            return {"listed": listed, "delisted": delisted_list}

        return {"listed": listed, "delisted": delisted_list}

    def get_details_trading_hours_stock_market_holidays(self, code, from_date=None, to_date=None):
        """Available args:
            Use the exchange code from the API endpoint.
        For more information visit: https://eodhistoricaldata.com/financial-apis/exchanges-api-trading-hours-and-stock-market-holidays/
        """

        api_call = TradingHours_StockMarketHolidays_SymbolsChangeHistoryAPI(session=self._session, timeout=self._timeout)
        return api_call.get_details_trading_hours_stock_market_holidays(api_token=self._api_key, code=code, from_date=from_date, to_date=to_date)

    def symbol_change_history(self, from_date=None, to_date=None):
        """Available args:
        from and to (not required) - the format is ‘YYYY-MM-DD’.
            If you need data from Jul 22, 2022, to Aug 10, 2022, you should use from=2022-07-22 and to=2022-08-10.
        For more information visit: https://eodhistoricaldata.com/financial-apis/exchanges-api-trading-hours-and-stock-market-holidays/
        """
        api_call = TradingHours_StockMarketHolidays_SymbolsChangeHistoryAPI(session=self._session, timeout=self._timeout)
        return api_call.symbol_change_history(api_token=self._api_key, from_date=from_date, to_date=to_date)

    def get_exchange_details_v2_list(self):
        """Get list of all supported exchanges with basic details (v2).

        Returns parsed JSON (list of dicts).
        Endpoint: GET /api/v2/exchange-details
        For more information visit: https://eodhd.com/financial-apis/exchanges-api-trading-hours-and-stock-market-holidays/
        """
        api_call = ExchangeDetailsV2API(session=self._session, timeout=self._timeout)
        return api_call.get_exchange_details_v2_list(api_token=self._api_key)

    def get_exchange_details_v2(self, code: str):
        """Get detailed exchange information including trading hours, holidays, and early close (v2).

        Parameters:
            code: Exchange code (e.g. 'US', 'LSE', 'TO')

        Returns parsed JSON (dict).
        Endpoint: GET /api/v2/exchange-details/{code}
        For more information visit: https://eodhd.com/financial-apis/exchanges-api-trading-hours-and-stock-market-holidays/
        """
        api_call = ExchangeDetailsV2API(session=self._session, timeout=self._timeout)
        return api_call.get_exchange_details_v2(api_token=self._api_key, code=code)

    def stock_market_screener(self, sort=None, filters=None, limit=None, signals=None, offset=None):
        """Available args:
        filters (not required) - Usage: filters=[[“field1”, “operation1”, value1],[“field2”, “operation2”, value2] , … ].
            Filters out tickers by different fields.
        signals (not required) - Usage: signals=signal1,signal2,…,signalN. Filter out tickers by signals, the calculated fields.
        sort (not required) - Usage: sort=field_name.(asc|desc). Sorts all fields with type ‘Number’ in ascending/descending order.
        limit (not required) - The number of results should be returned with the query.
            Default value: 50, minimum value: 1, maximum value: 100.
        offset (not required) - The offset of the data. Default value: 0, minimum value: 0, maximum value: 1000.
            For example, to get 100 symbols starting from 200 you should use limit=100 and offset=200.
        """

        api_call = StockMarketScreenerAPI(session=self._session, timeout=self._timeout)
        return api_call.stock_market_screener(
            api_token=self._api_key,
            filters=filters,
            limit=limit,
            signals=signals,
            offset=offset,
            sort=sort,
        )




    def get_intraday_historical_data(
        self,
        symbol,
        interval='5m',
        from_unix_time=None,
        to_unix_time=None
    ):
        """
        IMPORTANT: data for all exchanges is provided in the UTC timezone, with Unix timestamps.

        Available args:
            symbol(string): Required - consists of two parts: {SYMBOL_NAME}.{EXCHANGE_ID},
                then you can use, for example, AAPL.MX for Mexican Stock Exchange. or AAPL.US for NASDAQ
            interval(string) Optional - the possible intervals: ‘5m’ for 5-minutes, ‘1h’ for 1 hour, and ‘1m’ for 1-minute intervals.
            from_unix_time(string) and to_unix_time(string): Optional - Parameters should be passed in UNIX time with UTC timezone, for example,
                these values are correct: “from=1627896900&to=1630575300” and correspond to
                ‘ 2021-08-02 09:35:00 ‘ and ‘ 2021-09-02 09:35:00 ‘.
                The maximum periods between ‘from’ and ‘to’ are 120 days for 1-minute intervals,
                600 days for 5-minute intervals and
                7200 days for 1-hour intervals
                (please note, especially with the 1-hour interval, this is the maximum theoretically possible length).
                Without ‘from’ and ‘to’ specified, the length of the data obtained is the last 120 days.

        List of supported exchanges: https://eodhd.com/financial-apis/exchanges-api-list-of-tickers-and-trading-hours/
        For more information visit: https://eodhd.com/financial-apis/intraday-historical-data-api/
        """
        api_call = IntradayDataAPI(session=self._session, timeout=self._timeout)
        return api_call.get_intraday_historical_data(
            api_token=self._api_key,
            symbol=symbol,
            interval=interval,
            to_unix_time=to_unix_time,
            from_unix_time=from_unix_time
        )

    def get_eod_historical_stock_market_data(
        self,
        symbol,
        period='d',
        from_date=None,
        to_date=None,
        order=None
    ):
        """
        Available args:
            symbol(string): Required - consists of two parts: {SYMBOL_NAME}.{EXCHANGE_ID},
                then you can use, for example, AAPL.MX for Mexican Stock Exchange. or AAPL.US for NASDAQ
            period(string) Optional - use 'd' for daily, 'w' for weekly, 'm' for monthly prices. By default, daily prices will be shown.
            from_date and to_date - the format is 'YYYY-MM-DD'.
                If you need data from Jan 5, 2017, to Feb 10, 2017, you should use from=2017-01-05 and to=2017-02-10.
            order(string) Optional - use ‘a’ for ascending dates (from old to new), ‘d’ for descending dates (from new to old).
                By default, dates are shown in ascending order.

        List of supported exchanges: https://eodhd.com/financial-apis/exchanges-api-list-of-tickers-and-trading-hours/
        For more information visit: https://eodhd.com/financial-apis/api-for-historical-data-and-volumes/
        """
        api_call = EodHistoricalStockMarketDataAPI(session=self._session, timeout=self._timeout)
        return api_call.get_eod_historical_stock_market_data(
            api_token=self._api_key,
            symbol=symbol,
            period=period,
            to_date=to_date,
            from_date=from_date,
            order=order
        )


    def get_stock_market_tick_data(
        self,
        symbol,
        from_timestamp,
        to_timestamp,
        limit=None
    ):
        """
        Available args:
            symbol - for example, AAPL.US, consists of two parts: {SYMBOL_NAME}.{EXCHANGE_ID}.
                This API works only for US exchanges for the moment,
                then you can use 'AAPL' or 'AAPL.US' to get the data as well for other US tickers.
            from_timestamp and to_timestamp - use these parameters to filter data by datetime.
                Parameters should be passed in UNIX time with UTC timezone,
                for example, these values are correct: “from=1627896900&to=1630575300” and
                correspond to ' 2021-08-02 09:35:00 ' and ' 2021-09-02 09:35:00 '.
            limit - the maximum number of ticks will be provided.
        """
        api_call = StockMarketTickDataAPI(session=self._session, timeout=self._timeout)
        return api_call.get_stock_market_tick_data(
            api_token=self._api_key,
            symbol=symbol,
            to_timestamp=to_timestamp,
            from_timestamp=from_timestamp,
            limit=limit
        )

    def financial_news(self, s=None, t=None, from_date=None, to_date=None, limit=None, offset=None):
        """
        Available args:
            s (required if t empty) - The ticker code to get news for, e.g. AAPL.US
            t (required if s empty) - Topic tag to get news for (tags are dynamic / AI-detected)
            from_date (not required) - Start date (YYYY-MM-DD)
            to_date (not required) - End date (YYYY-MM-DD)
            limit (not required) - Number of results (default: 50, min: 1, max: 1000)
            offset (not required) - Offset for pagination (default: 0)
        """
        api_call = FinancialNewsAPI(session=self._session, timeout=self._timeout)
        return api_call.financial_news(
            api_token=self._api_key,
            s=s,
            t=t,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
            offset=offset,
        )

    def get_sentiment(self, s, from_date=None, to_date=None):
        """
        Available args:
            s [REQUIRED] - One or more comma-separated tickers (e.g. "BTC-USD.CC,AAPL.US")
            from_date, to_date [NOT REQUIRED] - YYYY-MM-DD
        """
        api_call = FinancialNewsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sentiment(
            api_token=self._api_key,
            s=s,
            from_date=from_date,
            to_date=to_date,
        )

    def news_word_weights(self, s, date_from=None, date_to=None, limit=None):
        """
        News Word Weights API (/api/news-word-weights)

        Available args:
            s [REQUIRED] - Ticker symbol to analyze (e.g. AAPL.US)
            date_from [NOT REQUIRED] - YYYY-MM-DD (maps to filter[date_from])
            date_to   [NOT REQUIRED] - YYYY-MM-DD (maps to filter[date_to])
            limit     [NOT REQUIRED] - Number of top words to return (maps to page[limit])
        """
        api_call = FinancialNewsAPI(session=self._session, timeout=self._timeout)
        return api_call.news_word_weights(
            api_token=self._api_key,
            s=s,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
        )

    def get_historical_market_capitalization_data(
        self,
        ticker,
        from_date=None,
        to_date=None
    ):
        """
        Available args:
            ticker [REQUIRED] -  is the ticker code and it consists of two parts: {SYMBOL_NAME}.{EXCHANGE_ID},
                        you can use a US ticker code with or without the exchange part (AAPL or AAPL.US)
            from_date and to_date [NOT REQUIRED] - the format is ‘YYYY-MM-DD’.
                            If you need data from Jan 5, 2022 to Feb 10, 2022, you should use from=2022-01-05 and to=2022-02-10.
            For more information visit: https://eodhd.com/financial-apis/historical-market-capitalization-api/
        """

        api_call = HistoricalMarketCapitalizationAPI(session=self._session, timeout=self._timeout)
        return api_call.get_historical_market_capitalization_data(
            api_token=self._api_key,
            ticker=ticker,
            from_date=from_date,
            to_date=to_date
        )


    def get_cboe_index_data(self, index_code, feed_type, date, fmt=None):
        """
        CBOE Index Feed API
        Endpoint:
            GET /api/cboe/index

        Required args (passed as filter[...] params):
            index_code - e.g. "BDE30P"
            feed_type  - e.g. "snapshot_official_closing"
            date       - YYYY-MM-DD, e.g. "2017-02-01"

        Optional:
            fmt - "json" or "xml"

        Example:
            client.get_cboe_index_data(
                index_code="BDE30P",
                feed_type="snapshot_official_closing",
                date="2017-02-01"
            )
        """
        api_call = CBOEIndexFeedAPI(session=self._session, timeout=self._timeout)
        return api_call.get_cboe_index_data(
            api_token=self._api_key,
            index_code=index_code,
            feed_type=feed_type,
            date=date,
            fmt=fmt,
        )

    def get_cboe_indices_list(self, fmt=None):
        """
        CBOE Indices List API
        Endpoint:
            GET /api/cboe/indices

        Args:
            fmt (optional) - "json" or "xml"

        Returns:
            dict with keys: meta, data, links (links.next for pagination)
        """
        api_call = CBOEIndexFeedAPI(session=self._session, timeout=self._timeout)
        return api_call.get_cboe_indices_list(
            api_token=self._api_key,
            fmt=fmt,
        )

    def get_id_mapping(
            self,
            symbol=None,
            ex=None,
            isin=None,
            figi=None,
            lei=None,
            cusip=None,
            cik=None,
            page_limit=None,
            page_offset=None,
            fmt=None,
    ):
        """
        ID Mapping API (CUSIP / ISIN / FIGI / LEI / CIK ↔ Symbol)
        Endpoint:
            GET /api/id-mapping

        Provide at least one of:
            symbol, ex, isin, figi, lei, cusip, cik

        Pagination:
            page_limit (1..1000), page_offset (>=0)

        Returns:
            dict with meta/data/links (links.next for pagination)
        """
        api_call = IDMappingAPI(session=self._session, timeout=self._timeout)
        return api_call.get_id_mapping(
            api_token=self._api_key,
            symbol=symbol,
            ex=ex,
            isin=isin,
            figi=figi,
            lei=lei,
            cusip=cusip,
            cik=cik,
            page_limit=page_limit,
            page_offset=page_offset,
            fmt=fmt,
        )

    def get_commodity_history(self, code, interval=None):
        """
        Commodities Historical Data API
        Endpoint:
            GET /api/commodities/historical/{code}

        Args:
            code [REQUIRED] - Commodity code, e.g. "WTI", "NATURAL_GAS", "ALL_COMMODITIES"
            interval [OPTIONAL] - "daily", "weekly", "monthly", "quarterly", or "annual"

        Example:
            client.get_commodity_history(code="WTI", interval="monthly")
        """
        api_call = CommoditiesAPI()
        return api_call.get_commodity_history(
            api_token=self._api_key,
            code=code,
            interval=interval,
        )

    # marketplace endpoints, provided by EODHD
    def mp_indices_list(self):
        """
        Marketplace: S&P Global / UnicornBay indices list

        Endpoint:
            GET /api/mp/unicornbay/spglobal/list

        Returns:
            list[dict] - list of indices with fields like Code, Name, Constituents, etc.
        """
        api_call = MPIndicesListAPI(session=self._session, timeout=self._timeout)
        return api_call.get_indices_list(api_token=self._api_key)

    def mp_index_components(self, symbol, historical=None, from_date=None, to_date=None):
        """
        Marketplace: S&P Global / UnicornBay index components

        Endpoint:
            GET /api/mp/unicornbay/spglobal/comp/{symbol}

        Args:
            symbol [REQUIRED] - Index symbol, e.g. "GSPC.INDX"
            historical [OPTIONAL] - True/False or 1/0 to include historical changes
            from_date [OPTIONAL] - YYYY-MM-DD (maps to &from=)
            to_date   [OPTIONAL] - YYYY-MM-DD (maps to &to=)

        Returns:
            dict - JSON with keys like "General", "Components",
                   and optionally historical keys.
        """
        api_call = MPIndexComponentsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_index_components(
            api_token=self._api_key,
            symbol=symbol,
            historical=historical,
            from_date=from_date,
            to_date=to_date,
        )

    def get_us_options_contracts(
            self,
            underlying_symbol=None,
            contract=None,
            exp_date_eq=None,
            exp_date_from=None,
            exp_date_to=None,
            tradetime_eq=None,
            tradetime_from=None,
            tradetime_to=None,
            type=None,
            strike_eq=None,
            strike_from=None,
            strike_to=None,
            sort=None,
            page_offset=0,
            page_limit=1000,
            fields=None,
            fmt="json",
    ):
        """
        US Stock Options Data API - Get options contracts
        Endpoint:
            GET /api/mp/unicornbay/options/contracts

        Filters:
            underlying_symbol, contract
            exp_date_eq/from/to
            tradetime_eq/from/to
            type ('put'|'call')
            strike_eq/from/to

        Sorting:
            sort in {'exp_date','strike','-exp_date','-strike'}

        Pagination:
            page_offset: 0..10000
            page_limit:  1..1000

        Fields:
            fields[options-contracts] as "a,b,c" or ["a","b","c"]

        Returns:
            dict with meta, data[], links.next (pagination)
        """
        api_call = MPUSOptionsContractsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_us_options_contracts(
            api_token=self._api_key,
            underlying_symbol=underlying_symbol,
            contract=contract,
            exp_date_eq=exp_date_eq,
            exp_date_from=exp_date_from,
            exp_date_to=exp_date_to,
            tradetime_eq=tradetime_eq,
            tradetime_from=tradetime_from,
            tradetime_to=tradetime_to,
            type=type,
            strike_eq=strike_eq,
            strike_from=strike_from,
            strike_to=strike_to,
            sort=sort,
            page_offset=page_offset,
            page_limit=page_limit,
            fields=fields,
            fmt=fmt,
        )

    def get_us_options_eod(
            self,
            underlying_symbol=None,
            contract=None,
            exp_date_eq=None,
            exp_date_from=None,
            exp_date_to=None,
            tradetime_eq=None,
            tradetime_from=None,
            tradetime_to=None,
            type=None,
            strike_eq=None,
            strike_from=None,
            strike_to=None,
            sort=None,
            page_offset=0,
            page_limit=1000,
            fields=None,
            compact=None,
            fmt="json",
    ):
        """
        US Stock Options Data API - End-of-day options data
        Endpoint:
            GET /api/mp/unicornbay/options/eod

        Filters:
            underlying_symbol, contract
            exp_date_eq/from/to
            tradetime_eq/from/to
            type ('put'|'call')
            strike_eq/from/to

        Sorting:
            sort in {'exp_date','strike','-exp_date','-strike'}

        Pagination:
            page_offset: 0..10000
            page_limit:  1..1000

        Fields:
            fields[options-eod] as "a,b,c" or ["a","b","c"]

        Compact:
            compact=1 to minimize payload (array-style response)

        Returns:
            dict with meta, data[], links.next (pagination)
        """
        api_call = MPUSOptionsEODAPI(session=self._session, timeout=self._timeout)
        return api_call.get_us_options_eod(
            api_token=self._api_key,
            underlying_symbol=underlying_symbol,
            contract=contract,
            exp_date_eq=exp_date_eq,
            exp_date_from=exp_date_from,
            exp_date_to=exp_date_to,
            tradetime_eq=tradetime_eq,
            tradetime_from=tradetime_from,
            tradetime_to=tradetime_to,
            type=type,
            strike_eq=strike_eq,
            strike_from=strike_from,
            strike_to=strike_to,
            sort=sort,
            page_offset=page_offset,
            page_limit=page_limit,
            fields=fields,
            compact=compact,
            fmt=fmt,
        )

    def get_us_options_underlyings(self, page_offset=None, page_limit=None, fmt="json"):
        """
        US Stock Options Data API - Underlying symbols list
        Endpoint:
            GET /api/mp/unicornbay/options/underlying-symbols

        Args:
            page_offset (optional) - pagination offset (if supported)
            page_limit  (optional) - pagination limit  (if supported)
            fmt         (optional) - "json" (default) or "xml"

        Returns:
            dict with meta, data (list of symbols), links.next
        """
        api_call = MPUSOptionsUnderlyingSymbolsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_us_options_underlyings(
            api_token=self._api_key,
            page_offset=page_offset,
            page_limit=page_limit,
            fmt=fmt,
        )

    # ── Phase 1: Core Parity ──────────────────────────────────────

    def search(self, query, limit=None, type=None, exchange=None, bonds_only=None):
        """GET /api/search/{query}"""
        api_call = SearchAPI(session=self._session, timeout=self._timeout)
        return api_call.search(
            api_token=self._api_key, query=query, limit=limit,
            type=type, exchange=exchange, bonds_only=bonds_only,
        )

    def get_logo(self, symbol):
        """
        Logo API - PNG
        Endpoint: GET /api/logo/{symbol}

        Returns: bytes (PNG image data)
        """
        api_call = LogoAPI(session=self._session, timeout=self._timeout)
        return api_call.get_logo(api_token=self._api_key, symbol=symbol)

    def get_logo_svg(self, symbol):
        """
        Logo API - SVG
        Endpoint: GET /api/logo-svg/{symbol}

        Returns: bytes (SVG image data)
        """
        api_call = LogoAPI(session=self._session, timeout=self._timeout)
        return api_call.get_logo_svg(api_token=self._api_key, symbol=symbol)

    def get_user_info(self):
        """
        User API
        Endpoint: GET /api/user

        Returns: dict with subscription details and API usage
        """
        api_call = UserAPI(session=self._session, timeout=self._timeout)
        return api_call.get_user_info(api_token=self._api_key)

    def get_bulk_fundamentals(self, exchange, symbols=None, offset=None, limit=None):
        """
        Bulk Fundamentals API
        Endpoint: GET /api/bulk-fundamentals/{exchange}

        Args:
            exchange [REQUIRED] - Exchange code (e.g. "US")
            symbols  [OPTIONAL] - Comma-separated tickers (e.g. "AAPL,MSFT")
            offset   [OPTIONAL] - Pagination offset
            limit    [OPTIONAL] - Maximum number of results
        """
        api_call = BulkFundamentalsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_bulk_fundamentals(
            api_token=self._api_key, exchange=exchange, symbols=symbols, offset=offset, limit=limit,
        )

    def get_bulk_fundamentals_v1_1(self, exchange, symbols=None, offset=None, limit=None):
        """GET /api/v1.1/bulk-fundamentals/{exchange}"""
        api_call = BulkFundamentalsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_bulk_fundamentals_v1_1(
            api_token=self._api_key, exchange=exchange, symbols=symbols, offset=offset, limit=limit,
        )

    def get_treasury_bill_rates(self, from_date=None, to_date=None):
        """
        US Treasury Bill Rates
        Endpoint: GET /api/ust/bill-rates
        """
        api_call = TreasuryAPI(session=self._session, timeout=self._timeout)
        return api_call.get_treasury_bill_rates(api_token=self._api_key, from_date=from_date, to_date=to_date)

    def get_treasury_yield_rates(self, from_date=None, to_date=None):
        """
        US Treasury Yield Curve Rates
        Endpoint: GET /api/ust/yield-rates
        """
        api_call = TreasuryAPI(session=self._session, timeout=self._timeout)
        return api_call.get_treasury_yield_rates(api_token=self._api_key, from_date=from_date, to_date=to_date)

    def get_treasury_long_term_rates(self, from_date=None, to_date=None):
        """
        US Treasury Long-Term Rates
        Endpoint: GET /api/ust/long-term-rates
        """
        api_call = TreasuryAPI(session=self._session, timeout=self._timeout)
        return api_call.get_treasury_long_term_rates(api_token=self._api_key, from_date=from_date, to_date=to_date)

    def get_treasury_real_yield_rates(self, from_date=None, to_date=None):
        """
        US Treasury Real Yield Curve Rates
        Endpoint: GET /api/ust/real-yield-rates
        """
        api_call = TreasuryAPI(session=self._session, timeout=self._timeout)
        return api_call.get_treasury_real_yield_rates(api_token=self._api_key, from_date=from_date, to_date=to_date)

    # ── Congressional Trades ──────────────────────────────────────

    def get_congressional_trades(
        self,
        symbol=None,
        chamber=None,
        bioguide_id=None,
        transaction_type=None,
        transaction_date_from=None,
        transaction_date_to=None,
        disclosure_date_from=None,
        disclosure_date_to=None,
        page_offset=None,
        page_limit=None,
    ):
        """
        Congressional Trades API
        Endpoint: GET /api/congressional-trades

        US Senate and House stock-trade disclosures filed under the STOCK Act.
        Requires the All-in-One plan; each request costs 10 API calls.

        Optional filters: symbol, chamber ("senate"/"house"), bioguide_id,
        transaction_type ("purchase"/"sale"/"exchange", comma-separated for
        multiple), transaction_date_from/to, disclosure_date_from/to.
        Pagination: page_offset (default 0), page_limit (default 20, max 100).

        Returns:
            dict with keys: data, meta (total, page), links (next).
        """
        api_call = CongressionalTradesAPI(session=self._session, timeout=self._timeout)
        return api_call.get_congressional_trades(
            api_token=self._api_key,
            symbol=symbol,
            chamber=chamber,
            bioguide_id=bioguide_id,
            transaction_type=transaction_type,
            transaction_date_from=transaction_date_from,
            transaction_date_to=transaction_date_to,
            disclosure_date_from=disclosure_date_from,
            disclosure_date_to=disclosure_date_to,
            page_offset=page_offset,
            page_limit=page_limit,
        )

    # ── Phase 2: Marketplace ──────────────────────────────────────

    # --- InvestVerte ESG (6 methods) ---

    def mp_esg_companies(self):
        """Marketplace: InvestVerte - Companies list."""
        api_call = MPInvestVerteAPI(session=self._session, timeout=self._timeout)
        return api_call.get_companies(api_token=self._api_key)

    def mp_esg_countries(self):
        """Marketplace: InvestVerte - Countries list."""
        api_call = MPInvestVerteAPI(session=self._session, timeout=self._timeout)
        return api_call.get_countries(api_token=self._api_key)

    def mp_esg_sectors(self):
        """Marketplace: InvestVerte - Sectors list."""
        api_call = MPInvestVerteAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sectors(api_token=self._api_key)

    def mp_esg(self, symbol):
        """Marketplace: InvestVerte - ESG data for a company."""
        api_call = MPInvestVerteAPI(session=self._session, timeout=self._timeout)
        return api_call.get_esg(api_token=self._api_key, symbol=symbol)

    def mp_esg_country(self, symbol):
        """Marketplace: InvestVerte - Country-level ESG data."""
        api_call = MPInvestVerteAPI(session=self._session, timeout=self._timeout)
        return api_call.get_country(api_token=self._api_key, symbol=symbol)

    def mp_esg_sector(self, symbol):
        """Marketplace: InvestVerte - Sector-level ESG data."""
        api_call = MPInvestVerteAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sector(api_token=self._api_key, symbol=symbol)

    # --- Unicornbay Extras (2 methods) ---

    def mp_tickdata(self, symbol, from_timestamp=None, to_timestamp=None, page_offset=None, page_limit=None):
        """
        Marketplace: Unicornbay - Tick data
        Endpoint: GET /api/mp/unicornbay/tickdata/ticks
        """
        api_call = MPUnicornbayExtrasAPI(session=self._session, timeout=self._timeout)
        return api_call.get_tickdata(
            api_token=self._api_key, symbol=symbol,
            from_timestamp=from_timestamp, to_timestamp=to_timestamp,
            page_offset=page_offset, page_limit=page_limit,
        )

    def mp_unicornbay_logo(self, symbol):
        """
        Marketplace: Unicornbay - Company logo
        Endpoint: GET /api/mp/unicornbay/logo/{symbol}

        Returns: bytes (image data)
        """
        api_call = MPUnicornbayExtrasAPI(session=self._session, timeout=self._timeout)
        return api_call.get_logo(api_token=self._api_key, symbol=symbol)

    # ------------------------------------------------------------------
    # Credit & Sovereign Risk API (/api/credit-risk)
    # ------------------------------------------------------------------
    def get_sovereign_risk_premium(self, country=None, region=None, as_of=None,
                                   page_offset=None, page_limit=None):
        """
        Credit & Sovereign Risk: sovereign risk premium
        Endpoint: GET /api/credit-risk/sovereign/risk-premium

        Args:
            country [OPTIONAL] - filter[country], e.g. "USA" or "US"
            region  [OPTIONAL] - filter[region]
            as_of   [OPTIONAL] - filter[as_of], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = CreditSovereignRiskAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sovereign_risk_premium(
            api_token=self._api_key, country=country, region=region, as_of=as_of,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_sovereign_credit_ratings(self, country=None, as_of=None,
                                     page_offset=None, page_limit=None):
        """
        Credit & Sovereign Risk: sovereign credit ratings
        Endpoint: GET /api/credit-risk/sovereign/credit-ratings

        Args:
            country [OPTIONAL] - filter[country]
            as_of   [OPTIONAL] - filter[as_of], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = CreditSovereignRiskAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sovereign_credit_ratings(
            api_token=self._api_key, country=country, as_of=as_of,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_sovereign_cds_spreads(self, country=None, as_of=None,
                                  page_offset=None, page_limit=None):
        """
        Credit & Sovereign Risk: sovereign CDS spreads
        Endpoint: GET /api/credit-risk/sovereign/cds-spreads

        Args:
            country [OPTIONAL] - filter[country]
            as_of   [OPTIONAL] - filter[as_of], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = CreditSovereignRiskAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sovereign_cds_spreads(
            api_token=self._api_key, country=country, as_of=as_of,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_sovereign_default_spreads(self, rating=None, as_of=None,
                                      page_offset=None, page_limit=None):
        """
        Credit & Sovereign Risk: sovereign default spreads
        Endpoint: GET /api/credit-risk/sovereign/default-spreads

        Args:
            rating [OPTIONAL] - filter[rating]
            as_of  [OPTIONAL] - filter[as_of], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = CreditSovereignRiskAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sovereign_default_spreads(
            api_token=self._api_key, rating=rating, as_of=as_of,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_corporate_cmdi(self, from_date=None, to_date=None,
                           page_offset=None, page_limit=None):
        """
        Credit & Sovereign Risk: corporate CMDI (credit market distress index)
        Endpoint: GET /api/credit-risk/corporate/cmdi

        Args:
            from_date [OPTIONAL] - filter[from], YYYY-MM-DD
            to_date   [OPTIONAL] - filter[to], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = CreditSovereignRiskAPI(session=self._session, timeout=self._timeout)
        return api_call.get_corporate_cmdi(
            api_token=self._api_key, from_date=from_date, to_date=to_date,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_corporate_hqm_yields(self, tenor=None, yield_type=None, from_date=None,
                                 to_date=None, page_offset=None, page_limit=None):
        """
        Credit & Sovereign Risk: corporate HQM yields
        Endpoint: GET /api/credit-risk/corporate/hqm-yields

        Args:
            tenor      [OPTIONAL] - filter[tenor] (single value or CSV)
            yield_type [OPTIONAL] - filter[type], "par", "spot" or CSV "spot,par"
            from_date  [OPTIONAL] - filter[from], YYYY-MM-DD
            to_date    [OPTIONAL] - filter[to], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = CreditSovereignRiskAPI(session=self._session, timeout=self._timeout)
        return api_call.get_corporate_hqm_yields(
            api_token=self._api_key, tenor=tenor, yield_type=yield_type, from_date=from_date,
            to_date=to_date, page_offset=page_offset, page_limit=page_limit,
        )

    def get_cds_market_aggregates(self, metric=None, dimension=None, value=None,
                                  region=None, from_date=None, to_date=None,
                                  page_offset=None, page_limit=None):
        """
        Credit & Sovereign Risk: CDS market aggregates
        Endpoint: GET /api/credit-risk/cds-market/aggregates

        Args:
            metric    [OPTIONAL] - filter[metric], e.g. "gross_notional"
            dimension [OPTIONAL] - filter[dimension], "grade" or "cleared_status"
            value     [OPTIONAL] - filter[value], a specific breakdown value
            region    [OPTIONAL] - filter[region]
            from_date [OPTIONAL] - filter[from], YYYY-MM-DD
            to_date   [OPTIONAL] - filter[to], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = CreditSovereignRiskAPI(session=self._session, timeout=self._timeout)
        return api_call.get_cds_market_aggregates(
            api_token=self._api_key, metric=metric, dimension=dimension,
            value=value, region=region, from_date=from_date, to_date=to_date,
            page_offset=page_offset, page_limit=page_limit,
        )

    # ------------------------------------------------------------------
    # Sanctions API (/api/sanctions)
    # ------------------------------------------------------------------
    def get_sanctions_entities(self, q=None, program=None, country=None, source=None,
                               entity_type=None, active=None,
                               page_offset=None, page_limit=None):
        """
        Sanctions: sanctioned entities
        Endpoint: GET /api/sanctions/entities

        Note: sanctions endpoints use bare query params, NOT filter[...].

        Args:
            q           [OPTIONAL] - free-text search (min 2 chars)
            program     [OPTIONAL] - program
            country     [OPTIONAL] - country
            source      [OPTIONAL] - source (currently only "ofac")
            entity_type [OPTIONAL] - type: "individual"|"entity"|"vessel"|"aircraft"
            active      [OPTIONAL] - "true"/"false" (bool accepted)
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = SanctionsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_entities(
            api_token=self._api_key, q=q, program=program, country=country,
            source=source, entity_type=entity_type, active=active,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_sanctions_vessels(self, q=None, imo=None, flag=None, vessel_type=None,
                              program=None, source=None,
                              page_offset=None, page_limit=None):
        """
        Sanctions: sanctioned vessels
        Endpoint: GET /api/sanctions/vessels

        Note: sanctions endpoints use bare query params, NOT filter[...].

        Args:
            q           [OPTIONAL] - free-text search (min 2 chars)
            imo         [OPTIONAL] - IMO number
            flag        [OPTIONAL] - flag
            vessel_type [OPTIONAL] - vessel type
            program     [OPTIONAL] - program
            source      [OPTIONAL] - source (currently only "ofac")
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = SanctionsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_vessels(
            api_token=self._api_key, q=q, imo=imo, flag=flag, vessel_type=vessel_type,
            program=program, source=source,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_sanctions_programs(self):
        """
        Sanctions: list of sanctions programs
        Endpoint: GET /api/sanctions/programs

        Takes no params and is not paginated.
        Returns: dict envelope { data, meta, links }; data items have program, count.
        """
        api_call = SanctionsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_programs(api_token=self._api_key)

    def get_sanctions_sources(self):
        """
        Sanctions: list of sanctions sources
        Endpoint: GET /api/sanctions/sources

        Takes no params and is not paginated.
        Returns: dict envelope { data, meta, links }; data items have name.
        """
        api_call = SanctionsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_sources(api_token=self._api_key)

    # ------------------------------------------------------------------
    # Interest Rates & Spreads API (/api/rates, /api/spreads)
    # ------------------------------------------------------------------
    def get_reference_rates(self, code=None, currency=None, from_date=None, to_date=None,
                            page_offset=None, page_limit=None):
        """
        Interest Rates: reference rates
        Endpoint: GET /api/rates/reference-rates

        Args:
            code      [OPTIONAL] - filter[code]
            currency  [OPTIONAL] - filter[currency]; currently populated: USD (SOFR),
                        GBP (SONIA), EUR (ESTR). Uppercased but not restricted client-side.
            from_date [OPTIONAL] - filter[from], YYYY-MM-DD
            to_date   [OPTIONAL] - filter[to], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = InterestRatesAPI(session=self._session, timeout=self._timeout)
        return api_call.get_reference_rates(
            api_token=self._api_key, code=code, currency=currency,
            from_date=from_date, to_date=to_date,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_policy_rates(self, code=None, country=None, central_bank=None,
                         from_date=None, to_date=None,
                         page_offset=None, page_limit=None):
        """
        Interest Rates: central bank policy rates
        Endpoint: GET /api/rates/policy-rates

        Args:
            code         [OPTIONAL] - filter[code]
            country      [OPTIONAL] - filter[country]
            central_bank [OPTIONAL] - filter[central_bank]
            from_date    [OPTIONAL] - filter[from], YYYY-MM-DD
            to_date      [OPTIONAL] - filter[to], YYYY-MM-DD
            page_offset / page_limit [OPTIONAL] - pagination
        Returns: dict envelope { data, meta, links }
        """
        api_call = InterestRatesAPI(session=self._session, timeout=self._timeout)
        return api_call.get_policy_rates(
            api_token=self._api_key, code=code, country=country,
            central_bank=central_bank, from_date=from_date, to_date=to_date,
            page_offset=page_offset, page_limit=page_limit,
        )

    def get_funding_stress(self, code=None, from_date=None, to_date=None):
        """
        Spreads: funding stress spreads
        Endpoint: GET /api/spreads/funding-stress

        Note: this endpoint does NOT support pagination.

        Args:
            code      [OPTIONAL] - filter[code]
            from_date [OPTIONAL] - filter[from], YYYY-MM-DD
            to_date   [OPTIONAL] - filter[to], YYYY-MM-DD
        Returns: dict envelope { data, meta, links }
        """
        api_call = InterestRatesAPI(session=self._session, timeout=self._timeout)
        return api_call.get_funding_stress(
            api_token=self._api_key, code=code, from_date=from_date, to_date=to_date,
        )

    def get_real_estate_countries(self, sort=None, page_limit=None, page_offset=None):
        """
        Real Estate Data API: covered countries and their datasets.
        Endpoint: GET /api/real-estate/countries

        Args:
            sort        [OPTIONAL] - one of code, -code, name, -name
            page_limit  [OPTIONAL] - 1..500 (default 50)
            page_offset [OPTIONAL] - >= 0 (default 0)
        Returns: dict envelope { data, meta, links }
        For more information visit: https://eodhd.com/financial-apis/real-estate-data-api
        """
        api_call = RealEstateAPI(session=self._session, timeout=self._timeout)
        return api_call.get_real_estate_countries(
            api_token=self._api_key, sort=sort,
            page_limit=page_limit, page_offset=page_offset,
        )

    def get_real_estate_selected_prices(self, code, type=None, metric=None, from_date=None,
                                        to_date=None, sort=None,
                                        page_limit=None, page_offset=None):
        """
        Real Estate Data API: Selected Property Prices (SPP), headline harmonised series.
        Endpoint: GET /api/real-estate/{code}

        Args:
            code        [REQUIRED] - ISO alpha-2 country code (case-insensitive), e.g. "US"
            type        [OPTIONAL] - filter[type], nominal or real
            metric      [OPTIONAL] - filter[metric], index or yoy
            from_date   [OPTIONAL] - filter[from], period YYYY-Qn (e.g. 2020-Q1)
            to_date     [OPTIONAL] - filter[to], period YYYY-Qn
            sort        [OPTIONAL] - one of period, -period, value, -value
            page_limit  [OPTIONAL] - 1..500 (default 50)
            page_offset [OPTIONAL] - >= 0 (default 0)
        Returns: dict envelope { data, meta, links }
        For more information visit: https://eodhd.com/financial-apis/real-estate-data-api
        """
        api_call = RealEstateAPI(session=self._session, timeout=self._timeout)
        return api_call.get_real_estate_selected_prices(
            api_token=self._api_key, code=code, type=type, metric=metric,
            from_date=from_date, to_date=to_date, sort=sort,
            page_limit=page_limit, page_offset=page_offset,
        )

    def get_real_estate_detailed_prices(self, code, area=None, property_type=None, vintage=None,
                                        freq=None, from_date=None, to_date=None, sort=None,
                                        page_limit=None, page_offset=None):
        """
        Real Estate Data API: Detailed Property Prices (DPP), granular national series.
        Endpoint: GET /api/real-estate/{code}/detailed

        Args:
            code          [REQUIRED] - ISO alpha-2 country code (case-insensitive), e.g. "AE"
            area          [OPTIONAL] - filter[area], BIS covered-area dimension code
            property_type [OPTIONAL] - filter[property_type]
            vintage       [OPTIONAL] - filter[vintage]
            freq          [OPTIONAL] - filter[freq], one of Q, A, M, H
            from_date     [OPTIONAL] - filter[from], period (e.g. 2020-01 or 2020-Q1)
            to_date       [OPTIONAL] - filter[to]
            sort          [OPTIONAL] - one of period, -period, value, -value
            page_limit    [OPTIONAL] - 1..500 (default 50)
            page_offset   [OPTIONAL] - >= 0 (default 0)
        Returns: dict envelope { data, meta, links }
        For more information visit: https://eodhd.com/financial-apis/real-estate-data-api
        """
        api_call = RealEstateAPI(session=self._session, timeout=self._timeout)
        return api_call.get_real_estate_detailed_prices(
            api_token=self._api_key, code=code, area=area, property_type=property_type,
            vintage=vintage, freq=freq, from_date=from_date, to_date=to_date,
            sort=sort, page_limit=page_limit, page_offset=page_offset,
        )

    def get_real_estate_detailed_series(self, code):
        """
        Real Estate Data API: catalogue of available DPP series for a country.
        Endpoint: GET /api/real-estate/{code}/detailed/series

        Args:
            code [REQUIRED] - ISO alpha-2 country code (case-insensitive), e.g. "US"

        Note: parameterless catalogue; fmt=csv is not honoured (always JSON).
        Returns: dict envelope { data, meta }
        For more information visit: https://eodhd.com/financial-apis/real-estate-data-api
        """
        api_call = RealEstateAPI(session=self._session, timeout=self._timeout)
        return api_call.get_real_estate_detailed_series(
            api_token=self._api_key, code=code,
        )

    # ------------------------------------------------------------------
    # ETF Holdings API (/api/etf) - beta
    # ------------------------------------------------------------------
    def get_etf_holdings(self, ticker: str) -> dict:
        """
        ETF Holdings (beta): holdings of one US-listed ETF, from SEC N-PORT filings.
        Endpoint: GET /api/etf/holdings/{ticker}

        Beta API, US-listed ETFs only (other exchanges return 422).
        Cost: 10 API calls per request. Plans: Fundamentals Data Feed and All-In-One.
        The demo token works for VTI.

        Args:
            ticker [REQUIRED] - US ETF ticker, with or without .US (e.g. "VTI", "XLE.US")
        Returns: dict envelope { data, meta, links }. All positions come in one
        response (large funds are several MB). data.Holdings and data.Top_10_Holdings
        are lists of positions, largest weight first.
        For more information visit: https://eodhd.com/financial-apis/etf-holdings-api
        """
        api_call = EtfHoldingsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_holdings(api_token=self._api_key, ticker=ticker)

    def get_etf_held_by(self, ticker: str, page_offset: int = None, page_limit: int = None) -> dict:
        """
        ETF Holdings (beta): funds that hold a given security (reverse lookup).
        Endpoint: GET /api/etf/security/{ticker}/held-by

        Beta API, US-listed ETFs only.
        Cost: 10 API calls per request. Plans: Fundamentals Data Feed and All-In-One.
        The demo token works for VTI only (403 for other tickers).

        Args:
            ticker      [REQUIRED] - the security to look up, not a fund (e.g. "NVDA", "ASML.AS")
            page_offset [OPTIONAL] - zero-based, default 0
            page_limit  [OPTIONAL] - 1..5000, default 100
        Returns: dict envelope { data, meta, links }; data.funds is sorted by weight
        descending, links.next is a relative URL or None on the last page.
        For more information visit: https://eodhd.com/financial-apis/etf-holdings-api
        """
        api_call = EtfHoldingsAPI(session=self._session, timeout=self._timeout)
        return api_call.get_held_by(
            api_token=self._api_key, ticker=ticker,
            page_offset=page_offset, page_limit=page_limit,
        )


class ScannerClient:
    """Scanner class"""

    def __init__(self, api_key: str, timeout: tuple = (5.0, 30.0)) -> None:
        # Validate API key
        prog = re_compile(r"^[A-z0-9.]{16,32}$")
        if api_key != "demo" and not prog.match(api_key):
            raise ValueError("API key is invalid")

        self.api = APIClient(api_key, timeout=timeout)

    def scan_markets(
        self,
        market_type: str = "CC",
        interval: str = Interval,
        quote_currency: str = "USD",
        request_limit: int = 5000,
    ):
        """Scan markets"""

        if request_limit < 0 or request_limit > 100000:
            raise ValueError("request limit is out of bounds!")

        df_dataset = pd.DataFrame()

        resp = self.api.get_exchange_symbols(market_type)
        symbol_list = resp[resp.Code.str.endswith(f"-{quote_currency}", na=False)].Code.to_numpy()

        if request_limit > 0:
            # truncate symbol list to request limit minus symbol list request
            symbol_list = symbol_list[0 : request_limit - 1]

        for symbol in track(symbol_list, description="Processing..."):
            df_data = self.api.get_historical_data(f"{symbol}.{market_type}", interval)
            if len(df_data) >= 200:
                df_data["sma50"] = df_data.adjusted_close.rolling(50, min_periods=1).mean()
                df_data["sma200"] = df_data.adjusted_close.rolling(200, min_periods=1).mean()
                df_data["bull_market"] = df_data.sma50 >= df_data.sma200

                df_data["ema12"] = df_data.adjusted_close.ewm(span=12, adjust=False).mean()
                df_data["ema26"] = df_data.adjusted_close.ewm(span=26, adjust=False).mean()
                df_data.loc[df_data["ema12"] > df_data["ema26"], "next_action"] = "sell"
                df_data["next_action"].fillna("buy", inplace=True)

                high_low = df_data["high"] - df_data["low"]
                high_close = abs(df_data["high"] - df_data["adjusted_close"].shift())
                low_close = abs(df_data["low"] - df_data["adjusted_close"].shift())
                ranges = pd.concat([high_low, high_close, low_close], axis=1)
                true_range = np.max(ranges, axis=1)
                df_data["atr14"] = true_range.rolling(14).sum() / 14
                df_data["atr14_pcnt"] = (df_data["atr14"] / df_data["adjusted_close"] * 100).round(2)

                df_dataset = df_dataset.append(df_data.tail(1))

        # drop infinite values
        df_dataset.replace([np.inf, -np.inf], np.nan, inplace=True)
        df_dataset.dropna(subset=["atr14_pcnt"], inplace=True)

        df_dataset.sort_values(
            by=["bull_market", "next_action", "volume", "atr14_pcnt"],
            ascending=[False, True, False, False],
            inplace=True,
        )
        df_dataset.to_csv("dataset.csv")

        return df_dataset