"""Open/high/low/volume on daily bars: cleaning, storage and the upgrade of version-1 caches."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.datasets import load_dataset_modules
from app.market_data.cache import (
    _CLOSE_FIELDS_V1,
    _CLOSE_PRICES_V1,
    CLOSE_PRICES,
    COVERAGE,
    PRICE_HISTORY,
    HistoricalCache,
    close_file,
    upgrade_close_prices,
)
from app.market_data.models import DailyBar
from app.market_data.service import MarketDataService, _clean_range
from app.persistence import open_persistence
from app.persistence.derived import derived_registry
from app.persistence.parquet import ParquetStore
from app.persistence.schemas import META_VERSION, DatasetSchema
from tests.fakes import FIXED_NOW, FakeProvider

STAMP = datetime(2026, 11, 16, tzinfo=UTC)


def bar(day: date = date(2026, 11, 12), close: float = 10.0, **fields: object) -> DailyBar:
    return DailyBar(ticker="T", trading_date=day, close=close, adjusted_close=None, currency="USD",
                    provider="fake", fetched_at=STAMP, **fields)  # type: ignore[arg-type]


# -- cleaning -----------------------------------------------------------------------------------


@pytest.mark.parametrize(("fields", "expected"), [
    ({"open": 9.5, "high": 10.5, "low": 9.0, "volume": 100}, (9.5, 10.5, 9.0, 100)),
    # Kept as reported: close outside the range (FX), a flat session, zero volume.
    ({"open": 9.5, "high": 9.8, "low": 9.0, "volume": 0}, (9.5, 9.8, 9.0, 0)),
    ({"open": 9.0, "high": 9.0, "low": 9.0}, (9.0, 9.0, 9.0, None)),
    # Cleared together: high below low, a non-positive or missing price.
    ({"open": 9.5, "high": 9.0, "low": 9.6, "volume": 5}, (None, None, None, 5)),
    ({"open": 0.0, "high": 10.5, "low": 9.0}, (None, None, None, None)),
    ({"open": 9.5, "high": None, "low": 9.0}, (None, None, None, None)),
    ({"open": 9.5, "high": float("inf"), "low": 9.0}, (None, None, None, None)),
    ({"volume": -3}, (None, None, None, None)),
])
def test_clean_range(fields: dict[str, object], expected: tuple[object, ...]) -> None:
    cleaned = _clean_range(bar(**fields))
    assert (cleaned.open, cleaned.high, cleaned.low, cleaned.volume) == expected
    assert cleaned.close == 10.0


def test_service_stores_cleaned_ranges(store: ParquetStore) -> None:
    provider = FakeProvider()
    provider.set_closes("AAPL", {date(2026, 11, 12): 100.0, date(2026, 11, 13): 101.0})
    service = MarketDataService(provider, store, derived_registry, archive_threshold=1000, clock=lambda: FIXED_NOW)
    bars = service.get_history(["AAPL"], date(2026, 11, 12), date(2026, 11, 13))["AAPL"].bars
    assert [(b.open, b.high, b.low, b.close, b.volume) for b in bars] == [
        (99.5, 102.0, 98.0, 100.0, 1000), (100.495, 103.02, 98.98, 101.0, 1001),
    ]
    history = store.read(PRICE_HISTORY).to_pylist()
    assert [(r["high"], r["volume"]) for r in history] == [(102.0, 1000), (103.02, 1001)]


def test_cache_round_trip_keeps_missing_values(store: ParquetStore) -> None:
    cache = HistoricalCache(store)
    day = date(2026, 11, 12)
    cache.store_fetch("T", "fake", day, day, [bar(day, open=9.5, high=10.5, low=9.0, volume=2**40)])
    cache.store_fetch("U", "fake", day, day, [bar(day).model_copy(update={"ticker": "U"})])
    got = cache.read(["T", "U"], day, day)
    assert (got["T"][0].high, got["T"][0].volume) == (10.5, 2**40)
    assert (got["U"][0].open, got["U"][0].volume) == (None, None)


# -- upgrade from version 1 ---------------------------------------------------------------------

_HISTORY_V1 = DatasetSchema("price_history", 1, pa.schema(_CLOSE_FIELDS_V1), key=("ticker", "trading_date"),
                            path=PRICE_HISTORY.path)
DAYS = [date(2026, 11, 12), date(2026, 11, 13)]


def v1_rows(day: date) -> pa.Table:
    return pa.Table.from_pylist(
        [{"ticker": t, "trading_date": day, "close": c, "adjusted_close": c * 0.99, "currency": "USD",
          "provider": "fake", "fetched_at": STAMP} for t, c in (("AAPL", 100.0), ("MSFT", 400.0))],
        schema=_CLOSE_PRICES_V1.schema,
    )


def write_v1_cache(store: ParquetStore) -> None:
    for day in DAYS:
        store.write(_CLOSE_PRICES_V1, v1_rows(day), close_file(day))
    store.write(_HISTORY_V1, pa.concat_tables([v1_rows(d) for d in DAYS]))
    store.write(COVERAGE, pa.Table.from_pylist(
        [{"ticker": "AAPL", "provider": "fake", "start_date": DAYS[0], "end_date": DAYS[1], "fetched_at": STAMP}],
        schema=COVERAGE.schema))


def version(path: Path) -> str:
    return (pq.read_schema(path).metadata or {})[META_VERSION].decode()


def open_data(data_dir: Path):  # type: ignore[no-untyped-def]
    load_dataset_modules()
    return open_persistence(data_dir, lock_timeout=5, backup_retention=3, backup_on_startup=True)


def test_startup_upgrades_version_1_cache(data_dir: Path) -> None:
    store = open_data(data_dir).store  # creates the directory
    write_v1_cache(store)

    persistence = open_data(data_dir)
    store = persistence.store
    for day in DAYS:
        assert version(store.resolve(close_file(day))) == "2"
        rows = store.read(CLOSE_PRICES, close_file(day)).to_pylist()
        assert [(r["ticker"], r["close"], r["adjusted_close"], r["open"], r["volume"]) for r in rows] == [
            ("AAPL", 100.0, 99.0, None, None), ("MSFT", 400.0, 396.0, None, None),
        ]
    assert store.read(COVERAGE).num_rows == 0  # everything is downloaded again when next needed
    history = store.read(PRICE_HISTORY)  # rebuilt as version 2
    assert version(store.resolve(PRICE_HISTORY.path)) == "2" and history.num_rows == 4  # type: ignore[arg-type]

    # Nothing left to do on the next start.
    assert upgrade_close_prices(store) == 0


def test_history_is_downloaded_again_after_upgrade(data_dir: Path) -> None:
    write_v1_cache(open_data(data_dir).store)
    store = open_data(data_dir).store
    provider = FakeProvider()
    provider.set_closes("AAPL", {DAYS[0]: 100.0, DAYS[1]: 100.5})
    service = MarketDataService(provider, store, derived_registry, archive_threshold=1000, clock=lambda: FIXED_NOW)

    bars = service.get_history(["AAPL", "MSFT"], DAYS[0], DAYS[1])
    assert [(b.close, b.high) for b in bars["AAPL"].bars] == [(100.0, 102.0), (100.5, 102.51)]
    # MSFT has no data at the provider now; its stored closes are kept without a range.
    assert [(b.close, b.high) for b in bars["MSFT"].bars] == [(400.0, None), (400.0, None)]


def test_upgrade_resumes_after_interruption(data_dir: Path) -> None:
    store = open_data(data_dir).store
    write_v1_cache(store)
    # As if a previous upgrade stopped after clearing coverage and converting the first file.
    store.write(COVERAGE, COVERAGE.empty_table())
    first = v1_rows(DAYS[0])
    for field in CLOSE_PRICES.schema:
        if field.name not in first.column_names:
            first = first.append_column(field, pa.nulls(first.num_rows, field.type))
    store.write(CLOSE_PRICES, first, close_file(DAYS[0]))

    store = open_data(data_dir).store
    assert [version(store.resolve(close_file(d))) for d in DAYS] == ["2", "2"]
    assert store.read(PRICE_HISTORY).num_rows == 4


def test_upgrade_leaves_unknown_versions_alone(data_dir: Path) -> None:
    store = open_data(data_dir).store
    newer = DatasetSchema("close_prices", 3, _CLOSE_PRICES_V1.schema, key=("ticker",))
    store.write(newer, v1_rows(DAYS[0]), close_file(DAYS[0]))
    assert upgrade_close_prices(store) == 0
    assert version(store.resolve(close_file(DAYS[0]))) == "3"
