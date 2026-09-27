from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from adapters.derivatives_sidecar_snapshot import DerivativesSidecarSnapshot
from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
)
from features.derivative_crowding import CrowdingEpisodeLifecycleStatus
from features.derivative_crowding_orchestrator import (
    orchestrate_one_symbol_crowding_snapshot,
)


UTC = timezone.utc
SYMBOL = "BTCUSDT"
ZERO_HASH = "0" * 64


def envelope(event_at: datetime) -> dict:
    return {
        "symbol": SYMBOL,
        "event_at": event_at,
        "available_at": event_at,
        "received_at": event_at,
        "raw_sha256": ZERO_HASH,
    }


def kline(
    event_at: datetime,
    *,
    open_: str = "100",
    high: str = "101",
    low: str = "99",
    close: str = "100",
    quote_volume: str = "100",
) -> PerpetualKline5m:
    available_at = event_at + timedelta(minutes=5)
    return PerpetualKline5m(
        symbol=SYMBOL,
        event_at=event_at,
        available_at=available_at,
        received_at=available_at,
        raw_sha256=ZERO_HASH,
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        base_volume=Decimal("1"),
        quote_volume=Decimal(quote_volume),
        trade_count=1,
        taker_buy_base=Decimal("0.5"),
        taker_buy_quote=Decimal("50"),
    )


def synthetic_snapshot(*, reclaim: bool = True) -> DerivativesSidecarSnapshot:
    episode_at = datetime(2026, 8, 1, tzinfo=UTC)
    cutoff_at = episode_at + timedelta(minutes=30)

    start = episode_at - timedelta(days=7)
    klines = [kline(start + timedelta(minutes=5 * index)) for index in range(2016)]
    by_event = {item.event_at: index for index, item in enumerate(klines)}

    def rewrite(event_at: datetime, **values: str) -> None:
        klines[by_event[event_at]] = kline(event_at, **values)

    rewrite(episode_at - timedelta(hours=24), low="70", open_="100", high="101", close="100")
    rewrite(episode_at - timedelta(hours=12), high="110")
    rewrite(episode_at - timedelta(minutes=15), open_="99", high="100", low="96", close="99")
    rewrite(episode_at - timedelta(minutes=10), open_="99", high="102", low="98", close="100")
    rewrite(episode_at - timedelta(minutes=5), open_="100", high="104", low="99", close="101")
    raid_close = "109" if reclaim else "111"
    klines.extend(
        (
            kline(episode_at, open_="109", high="111", low="108", close=raid_close),
            kline(
                episode_at + timedelta(minutes=5),
                open_="106",
                high="107",
                low="102",
                close="104",
            ),
            kline(
                episode_at + timedelta(minutes=10),
                open_="99",
                high="100",
                low="96",
                close="97",
                quote_volume="200",
            ),
            kline(episode_at + timedelta(minutes=15), open_="97", high="98", low="94", close="95"),
            kline(episode_at + timedelta(minutes=20), open_="99", high="105", low="97", close="99"),
            kline(episode_at + timedelta(minutes=25), open_="98", high="101", low="96", close="100"),
        )
    )

    oi_start = episode_at - timedelta(days=30, hours=1)
    open_interest = []
    for index in range(8653):
        event_at = oi_start + timedelta(minutes=5 * index)
        contracts = Decimal("102") if event_at == episode_at else Decimal("100")
        open_interest.append(
            OpenInterest5m(
                **envelope(event_at),
                contracts=contracts,
                quote_value=contracts * Decimal("100"),
            )
        )

    funding = []
    first_settlement = episode_at - timedelta(hours=8 * 91)
    rates = (Decimal("-0.0008"), Decimal("0"), Decimal("0.0008"))
    for index in range(91):
        event_at = first_settlement + timedelta(hours=8 * index)
        funding.append(
            FundingSettlement(
                **envelope(event_at),
                funding_rate=rates[index % len(rates)],
                mark_price=Decimal("100"),
            )
        )

    premiums = (
        PremiumSnapshot(
            **envelope(episode_at - timedelta(minutes=5)),
            mark_price=Decimal("100"),
            index_price=Decimal("100"),
            basis=Decimal("0"),
            indicative_funding_rate=Decimal("0"),
            interest_rate=Decimal("0"),
            next_funding_at=episode_at + timedelta(hours=8),
        ),
        PremiumSnapshot(
            **envelope(episode_at),
            mark_price=Decimal("100"),
            index_price=Decimal("100"),
            basis=Decimal("0"),
            indicative_funding_rate=Decimal("0.016"),
            interest_rate=Decimal("0"),
            next_funding_at=episode_at + timedelta(hours=8),
        ),
    )
    instrument_at = episode_at - timedelta(days=1)
    instrument = InstrumentSnapshot(
        symbol=SYMBOL,
        snapshot_at=instrument_at,
        available_at=instrument_at,
        received_at=instrument_at,
        status="TRADING",
        eligible=True,
        onboard_at=episode_at - timedelta(days=100),
        delivery_at=None,
        tick_size=Decimal("0.1"),
        quantity_step=Decimal("0.001"),
        minimum_notional=Decimal("5"),
        raw_sha256=ZERO_HASH,
    )
    return DerivativesSidecarSnapshot(
        database_path="synthetic.sqlite3",
        database_sha256="a" * 64,
        schema_version=1,
        cutoff_at=cutoff_at,
        cohort=(SYMBOL,),
        klines=tuple(klines),
        open_interest=tuple(open_interest),
        premiums=premiums,
        funding=tuple(funding),
        instruments=(instrument,),
        symbols_without_instrument_snapshot=(),
    )


def test_orchestrator_composes_complete_reference_plan_without_io() -> None:
    result = orchestrate_one_symbol_crowding_snapshot(
        synthetic_snapshot(),
        symbol=SYMBOL,
    )

    assert len(result.funding_states) == 2
    assert len(result.lifecycles) == 1
    lifecycle = result.lifecycles[0]
    assert lifecycle.status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN
    assert lifecycle.cost_stress is not None
    assert tuple(point.multiplier for point in lifecycle.cost_stress.points) == (1, 2, 3)
    assert len(result.terminal_lifecycles) == 1
    assert result.active_lifecycles == ()
    assert result.observation_only is True


def test_orchestrator_preserves_first_failed_raid_terminal() -> None:
    result = orchestrate_one_symbol_crowding_snapshot(
        synthetic_snapshot(reclaim=False),
        symbol=SYMBOL,
    )

    assert result.lifecycles[0].status is CrowdingEpisodeLifecycleStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED
    assert result.lifecycles[0].reference_plan_count == 0


def test_orchestrator_fails_closed_when_oi_history_is_incomplete() -> None:
    snapshot = synthetic_snapshot()
    incomplete = replace(snapshot, open_interest=snapshot.open_interest[1:])

    result = orchestrate_one_symbol_crowding_snapshot(incomplete, symbol=SYMBOL)

    assert result.lifecycles[0].status is CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT
    assert result.lifecycles[0].stage == "DATA"
    assert result.lifecycles[0].reference_plan_count == 0


def test_orchestrator_ignores_future_suffix_beyond_snapshot_cutoff() -> None:
    snapshot = synthetic_snapshot()
    future_at = snapshot.cutoff_at + timedelta(minutes=5)
    future = kline(future_at, open_="900", high="1000", low="1", close="999")
    with_future = replace(snapshot, klines=(*snapshot.klines, future))

    assert orchestrate_one_symbol_crowding_snapshot(
        with_future, symbol=SYMBOL
    ) == orchestrate_one_symbol_crowding_snapshot(snapshot, symbol=SYMBOL)


def test_orchestrator_keeps_right_censored_episode_active() -> None:
    snapshot = synthetic_snapshot()
    early_cutoff = snapshot.cutoff_at - timedelta(minutes=25)
    early = replace(snapshot, cutoff_at=early_cutoff)

    result = orchestrate_one_symbol_crowding_snapshot(early, symbol=SYMBOL)

    assert len(result.active_lifecycles) == 1
    assert result.terminal_lifecycles == ()
    assert result.lifecycles[0].status is CrowdingEpisodeLifecycleStatus.ACTIVE


def test_settled_central_reset_rearms_a_second_canonical_episode() -> None:
    snapshot = synthetic_snapshot()
    episode_at = snapshot.premiums[-1].event_at
    reset_at = episode_at + timedelta(hours=8)
    reset = FundingSettlement(
        **envelope(reset_at),
        funding_rate=Decimal("0"),
        mark_price=Decimal("100"),
    )
    later_premiums = tuple(
        PremiumSnapshot(
            **envelope(episode_at + timedelta(minutes=5 * index)),
            mark_price=Decimal("100"),
            index_price=Decimal("100"),
            basis=Decimal("0"),
            indicative_funding_rate=Decimal("0.016"),
            interest_rate=Decimal("0"),
            next_funding_at=episode_at + timedelta(hours=16),
        )
        for index in range(1, 98)
    )
    extended = replace(
        snapshot,
        cutoff_at=episode_at + timedelta(hours=8, minutes=5),
        funding=(*snapshot.funding, reset),
        premiums=(*snapshot.premiums, *later_premiums),
    )

    result = orchestrate_one_symbol_crowding_snapshot(extended, symbol=SYMBOL)

    assert len(result.funding_resets) == 1
    assert result.funding_resets[0].settlement_at == reset_at
    assert len(result.episode_machine.episode_starts) == 2
    assert len(result.lifecycles) == 2
    assert result.lifecycles[0].status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN
    assert result.lifecycles[1].status is CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT
