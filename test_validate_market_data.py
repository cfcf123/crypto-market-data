import unittest
from datetime import datetime, timezone, timedelta
import calendar
from validate_market_data import validate, assess_candle_continuity

def higher_bars(tf):
    rows = []
    offset = timedelta(hours=8)
    if tf == "1w":
        # 42 completed weeks ending before 2026-11-18; source daily boundary is UTC+8.
        local_start = datetime(2026, 1, 12, tzinfo=timezone.utc)
        for i in range(42):
            start = local_start + timedelta(days=7*i)
            opened = int((start - offset).timestamp()*1000)
            rows.append({"open_time":opened,"close_time":opened+7*86400000-1,
                         "open":1.0,"high":2.0,"low":0.5,"close":1.5,"volume":70.0,
                         "source_days":7,"calendar_offset_hours":16.0})
    else:
        # Eight complete months, March through October 2026.
        for month in range(3, 11):
            start = datetime(2026, month, 1, tzinfo=timezone.utc)
            days = calendar.monthrange(2026, month)[1]
            opened = int((start - offset).timestamp()*1000)
            rows.append({"open_time":opened,"close_time":opened+days*86400000-1,
                         "open":1.0,"high":2.0,"low":0.5,"close":1.5,"volume":days*10.0,
                         "source_days":days,"calendar_offset_hours":16.0})
    return rows

def sample():
    generated = datetime(2026,11,18,7,0,tzinfo=timezone.utc)
    now_ms = int(generated.timestamp()*1000)
    durations = {"1d":86400000,"12h":43200000,"4h":14400000,"1h":3600000,"15m":900000,"5m":300000,"1m":60000}
    observed = generated.isoformat()
    timeframes = {}
    for tf,duration in durations.items():
        start = now_ms - duration*300
        candles = [{"open_time":start+i*duration,"close_time":start+(i+1)*duration-1,
                    "open":1.0,"high":2.0,"low":0.5,"close":1.5,"volume":10.0} for i in range(300)]
        timeframes[tf] = {"source_status":"ok","exchange":"OKX USDT Swap","retrieved_at":observed,"candles":candles}
    return {"generated_at":observed,"symbols":{
      s: {"spot_price":{"price":100.0,"source":("Binance USD-M Futures perpetual ticker: https://fapi.binance.com" if s=="NVDAUSDT" else "Binance Spot: https://data-api.binance.vision"),"source_status":"ok","price_authority":("BINANCE_USDM_PERPETUAL" if s=="NVDAUSDT" else "BINANCE"),"reference_price_type":("perpetual_contract_last_price" if s=="NVDAUSDT" else "spot_ticker_price"),"observed_at":observed,"cross_exchange":[{"source":"OKX USDT Swap","price":100.1,"observed_at":observed}]},
          "timeframes":timeframes,
          "higher_timeframes":{"1w":{"source_exchange":"OKX USDT Swap","source_timeframe":"1d","candles":higher_bars("1w"),"wyckoff":{"status":"ok"}},
                               "1M":{"source_exchange":"OKX USDT Swap","source_timeframe":"1d","candles":higher_bars("1M"),"wyckoff":{"status":"ok"}}},
          "futures_context":{"funding_rate":{"status":"unavailable"},"open_interest":{"value":1000.0,"source":"OKX","observed_at":observed},"global_long_short_ratio":{"status":"unavailable"}}}
      for s in ("BTCUSDT","ETHUSDT","NVDAUSDT")}}

class MarketDataValidationTests(unittest.TestCase):
    def test_cross_exchange_live_ticker_basis_is_reported(self):
        d=sample()
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        basis=out["symbols"]["BTCUSDT"]["spot"]["cross_exchange_basis"]
        self.assertEqual(basis["status"], "verified")
        self.assertTrue(basis["execution_allowed"])
        self.assertAlmostEqual(basis["comparisons"][0]["difference_pct"], 0.1, places=3)

    def test_cross_exchange_live_ticker_without_timestamp_fails(self):
        d=sample()
        d["symbols"]["BTCUSDT"]["spot_price"]["cross_exchange"][0].pop("observed_at")
        with self.assertRaises(ValueError):
            validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))

    def test_cross_exchange_ticker_timestamp_misalignment_is_not_verified(self):
        d=sample()
        d["symbols"]["BTCUSDT"]["spot_price"]["cross_exchange"][0]["observed_at"]="2026-11-18T06:59:00+00:00"
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        basis=out["symbols"]["BTCUSDT"]["spot"]["cross_exchange_basis"]
        self.assertEqual(basis["status"], "unverified")
        self.assertFalse(basis["execution_allowed"])

    def test_valid_data_allows_optional_derivatives_missing(self):
        d=sample()
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        self.assertEqual(out["overall"], "ok")
        self.assertFalse(out["symbols"]["BTCUSDT"]["derivatives"]["funding_rate"]["available"])
    def test_freshness_diagnostics_include_age_limits_and_collection_duration(self):
        d=sample()
        started = datetime(2026,11,18,6,59,tzinfo=timezone.utc)
        d["collection_started_at"] = started.isoformat()
        d["collection_completed_at"] = d["generated_at"]
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        self.assertEqual(out["collection_duration_seconds"], 60.0)
        spot=out["symbols"]["BTCUSDT"]["spot"]["freshness"]
        self.assertEqual(spot["age_seconds"], 60)
        self.assertEqual(spot["max_age_seconds"], 600)
        one_min=out["symbols"]["BTCUSDT"]["timeframes"]["1m"]
        self.assertEqual(one_min["status"], "fresh")
        self.assertEqual(one_min["max_age_seconds"], 600)
        self.assertEqual(one_min["retrieval_age_seconds"], 60)
        self.assertEqual(one_min["max_retrieval_age_seconds"], 600)
        self.assertEqual(one_min["retrieval_freshness"], "fresh")
        self.assertIsNotNone(one_min["latest_closed_at"])
        week=out["symbols"]["BTCUSDT"]["higher_timeframes"]["1w"]
        self.assertEqual(week["status"], "fresh")
        self.assertIsNotNone(week["age_seconds"])

    def test_derivative_retrieval_freshness_is_reported(self):
        d=sample()
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        oi=out["symbols"]["BTCUSDT"]["derivatives"]["open_interest"]
        self.assertEqual(oi["freshness"], "fresh")
        self.assertEqual(oi["retrieval_age_seconds"], 60)
        self.assertEqual(oi["max_retrieval_age_seconds"], 600)

    def test_stale_derivative_retrieval_fails(self):
        d=sample()
        d["symbols"]["BTCUSDT"]["futures_context"]["open_interest"]["observed_at"]="2026-11-18T06:50:00+00:00"
        with self.assertRaises(ValueError):
            validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))


    def test_generated_dataset_older_than_ten_minutes_fails(self):
        d=sample()
        with self.assertRaises(ValueError):
            validate(d, datetime(2026,11,18,7,11,1,tzinfo=timezone.utc))

    def test_stale_kline_retrieval_fails_even_when_daily_candle_is_valid(self):
        d=sample()
        d["symbols"]["BTCUSDT"]["timeframes"]["1d"]["retrieved_at"]="2026-11-18T06:50:00+00:00"
        with self.assertRaises(ValueError):
            validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))

    def test_missing_kline_retrieval_timestamp_fails(self):
        d=sample()
        del d["symbols"]["ETHUSDT"]["timeframes"]["12h"]["retrieved_at"]
        with self.assertRaises(ValueError):
            validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))

    def test_kline_retrieval_timestamp_is_distinct_from_candle_close_time(self):
        d=sample()
        d["symbols"]["BTCUSDT"]["timeframes"]["1d"]["candles"][-1]["close_time"] -= 15*60*1000
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        daily=out["symbols"]["BTCUSDT"]["timeframes"]["1d"]
        self.assertGreater(daily["age_seconds"], 600)
        self.assertEqual(daily["retrieval_age_seconds"], 60)
        self.assertEqual(daily["retrieval_freshness"], "fresh")


    def test_available_derivative_without_retrieval_timestamp_fails(self):
        d=sample()
        del d["symbols"]["ETHUSDT"]["futures_context"]["open_interest"]["observed_at"]
        with self.assertRaises(ValueError):
            validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))

    def test_missing_price_fails(self):
        d=sample(); d["symbols"]["ETHUSDT"]["spot_price"]["price"]=None
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_nvda_okx_perpetual_ticker_is_accepted(self):
        d=sample()
        p=d["symbols"]["NVDAUSDT"]["spot_price"]
        p["source"]="OKX USDT Swap perpetual ticker"
        p["price_authority"]="OKX_USDT_SWAP_PERPETUAL"
        p["reference_price_type"]="perpetual_contract_last_price"
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        self.assertEqual(out["symbols"]["NVDAUSDT"]["spot"]["freshness"]["reference_price_type"],"perpetual_contract_last_price")

    def test_binance_authority_must_match_source(self):
        d=sample(); d["symbols"]["BTCUSDT"]["spot_price"]["source"]="OKX"
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_stale_spot_price_fails(self):
        d=sample(); d["symbols"]["BTCUSDT"]["spot_price"]["observed_at"]="2026-11-18T06:50:00+00:00"
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_stale_intraday_candle_fails(self):
        d=sample()
        d["symbols"]["BTCUSDT"]["timeframes"]["1m"]["candles"][-1]["close_time"] -= 20*60000
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_invalid_ohlcv_relationship_fails(self):
        d=sample(); d["symbols"]["BTCUSDT"]["timeframes"]["5m"]["candles"][-1]["high"]=0.9
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_unclosed_candle_fails(self):
        d=sample(); d["symbols"]["BTCUSDT"]["timeframes"]["1m"]["candles"][-1]["close_time"]=int(datetime(2026,11,18,7,1,tzinfo=timezone.utc).timestamp()*1000)
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_insufficient_timeframes_fails(self):
        d=sample()
        for tf in ("1d","12h","4h","1h","15m"): d["symbols"]["ETHUSDT"]["timeframes"][tf]["source_status"]="unavailable"
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))

    def test_missing_higher_timeframe_fails(self):
        d=sample(); d["symbols"]["BTCUSDT"]["higher_timeframes"]["1w"]["candles"]=[]
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_higher_timeframe_source_mismatch_fails(self):
        d=sample(); d["symbols"]["ETHUSDT"]["higher_timeframes"]["1M"]["source_exchange"]="Other exchange"
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
    def test_incomplete_higher_timeframe_period_fails(self):
        d=sample(); d["symbols"]["BTCUSDT"]["higher_timeframes"]["1w"]["candles"][0]["source_days"]=6
        with self.assertRaises(ValueError): validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))

    def test_candle_continuity_is_reported_without_rejecting_snapshot(self):
        d=sample()
        candles=d["symbols"]["BTCUSDT"]["timeframes"]["1h"]["candles"]
        candles[150]["open_time"] += 3600000
        candles[150]["close_time"] += 3600000
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        quality=out["symbols"]["BTCUSDT"]["timeframes"]["1h"]["continuity"]
        self.assertEqual(quality["status"], "gaps_detected")
        self.assertEqual(quality["gap_count"], 1)
        self.assertEqual(quality["missing_candle_count"], 1)
        self.assertEqual(out["overall"], "warning")
        self.assertEqual(out["warnings"][0]["type"], "candle_continuity")

    def test_contiguous_candle_series_has_no_continuity_warning(self):
        d=sample()
        out=validate(d, datetime(2026,11,18,7,1,tzinfo=timezone.utc))
        quality=out["symbols"]["BTCUSDT"]["timeframes"]["1h"]["continuity"]
        self.assertEqual(quality["status"], "complete")
        self.assertEqual(quality["gap_count"], 0)
        self.assertEqual(out["overall"], "ok")

    def test_continuity_diagnostic_caps_examples_but_counts_all_gaps(self):
        candles=[{"open_time":i*120000} for i in range(5)]
        result=assess_candle_continuity(candles, 60000, max_examples=2)
        self.assertEqual(result["gap_count"], 4)
        self.assertEqual(result["missing_candle_count"], 4)
        self.assertEqual(len(result["examples"]), 2)

if __name__ == "__main__": unittest.main()
