"""Causal classifier for mutually exclusive HTF playbook identities."""

from core.domain import (
    HTFSignalProvenance,
    MarketTrend,
    PlaybookClassification,
    PlaybookClassificationReason,
    PlaybookFamily,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class HTFPlaybookClassifier:
    POLICY_VERSION = "htf-playbook-separation-v1"

    def __init__(self, policy_version: str = POLICY_VERSION) -> None:
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.policy_version = policy_version

    def classify(
        self,
        signal: TradeSignal,
        provenance: HTFSignalProvenance,
    ) -> PlaybookClassification:
        signal_id = trade_signal_id(signal)
        if provenance.signal_id != signal_id:
            raise ValueError("signal and provenance identities do not match")
        direction = provenance.daily_direction_at_sweep
        break_type = provenance.daily_break_type_at_sweep
        if direction is None:
            family = PlaybookFamily.UNCLASSIFIED
            reason = PlaybookClassificationReason.DAILY_STRUCTURE_UNAVAILABLE
        else:
            aligned = (
                signal.side is SignalSide.BUY and direction is MarketTrend.BULLISH
            ) or (
                signal.side is SignalSide.SELL and direction is MarketTrend.BEARISH
            )
            family = (
                PlaybookFamily.TREND_CONTINUATION
                if aligned else PlaybookFamily.HTF_LIQUIDITY_REVERSAL
            )
            reason = (
                PlaybookClassificationReason.DAILY_STRUCTURE_ALIGNED
                if aligned else PlaybookClassificationReason.DAILY_STRUCTURE_OPPOSED
            )
        return PlaybookClassification(
            signal_id=signal_id,
            candidate_ref=provenance.candidate_ref,
            family=family,
            reason=reason,
            signal_side=signal.side,
            daily_direction_at_sweep=direction,
            daily_break_type_at_sweep=break_type,
            policy_version=self.policy_version,
        )
