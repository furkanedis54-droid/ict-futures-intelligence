"""Immutable domain contracts."""

from .contracts import Candlestick, DataValidationResult
from .alpha import ALPHA_STAGE, AlphaQualityPolicy, AlphaQualityRejection, AlphaReason
from .backtest import BacktestResult, PerformanceMetrics
from .execution import Order, OrderStatus, OrderType
from .exit_plan import (
    ExitPlan,
    ExitPolicy,
    ExitPolicyReport,
    ExitTradeResult,
    TargetLevel,
    TargetType,
)
from .entry_audit import EntryPathAudit, IntrabarOutcome, StopPathClass
from .entry_confirmation import EntryConfirmationResult, EntryConfirmationStatus
from .entry_route import EntryRoute, EntryRouteResult, EntryRouteStatus
from .pd_array_quality import (
    DailyValueLocation,
    FVGBodyBand,
    FVGWidthBand,
    PDArrayQualityObservation,
)
from .participation import ParticipationObservation, RelativeVolumeBand
from .playbook import (
    PlaybookClassification,
    PlaybookClassificationReason,
    PlaybookFamily,
)
from .strategy_metadata import (
    StrategyMetadataObservation,
    StrategyMetadataQuality,
)
from .strategy_evaluation import (
    StrategyEvaluationObservation,
    StrategyEvaluationQuality,
    StrategyEvaluationStatus,
)
from .strategy_portfolio import validate_strategy_portfolio_registry
from .market_delivery import (
    L1ExecutionSnapshot,
    MarketDeliveryAssessment,
    MarketDeliveryReason,
)
from .market_depth import BookWalkEstimate, DepthExecutionSnapshot, DepthLevel
from .cost_stress import (
    CostStressContext,
    CostStressResult,
    CostStressStatus,
)
from .collection_gap import CollectionDataGap, CollectionGapStatus
from .paper_execution import (
    PaperOrderEvent,
    PaperOrderReason,
    PaperOrderStatus,
)
from .venue_reconciliation import (
    ReconciliationDisposition,
    ReconciliationReason,
    VenueOrderState,
    VenueOrderStatus,
    VenueOrderUpdate,
    VenueReconciliationDecision,
    VenueUpdateSource,
)
from .portfolio_risk import (
    PortfolioExposure,
    PortfolioRiskDecision,
    PortfolioRiskReason,
    PortfolioRiskVerdict,
)
from .portfolio_dependence import PortfolioReturnObservation, PortfolioReturnQuality
from .execution_scheduling import (
    ExecutionSchedulingDecision,
    SchedulingReason,
    SchedulingVerdict,
)
from .shadow_trade import (
    HTFShadowTradeObservation,
    HTFShadowTradePlan,
    ShadowTradeOutcome,
)
from .opportunity import (
    OpportunityAssessment,
    OpportunityReason,
    OpportunityStage,
)
from .notification_lifecycle import (
    LifecycleNotificationDecision,
    NotificationAuthorization,
    NotificationDisposition,
    NotificationPhase,
    NotificationReason,
)
from .htf_swing import HTFSignalProvenance, HTFSwingRejection, HTFSwingRejectReason
from .htf_replay import HTFReplayOutcome, HTFTradeReplayResult
from .htf_entry_path import HTFEntryPathAudit
from .trade_management import (
    ManagedTradeResult,
    ManagementAction,
    TradeManagementPolicy,
    TradeManagementReport,
)
from .order_lifecycle import (
    OrderLifecycleReason,
    PendingOrderExpiry,
    PendingOrderInvalidation,
    PendingOrderLifecyclePolicy,
    StructuralFreshnessPolicy,
)
from .imbalance import (
    BreakerBlock,
    BreakerStatus,
    BreakerType,
    FVGStatus,
    FVGType,
    FairValueGap,
    OBStatus,
    OBType,
    OrderBlock,
)
from .liquidity import (
    LiquidityPool,
    LiquiditySweep,
    LiquidityType,
    PoolStatus,
    SweepType,
)
from .portfolio import (
    Position,
    PositionSide,
    PositionStatus,
    PortfolioState,
)
from .signal import EntryPolicy, SignalSide, SignalStatus, TradeSignal, trade_signal_id
from .structure import (
    DealingRange,
    MarketTrend,
    StructureBreak,
    StructureBreakType,
    StructureLevel,
    SwingPoint,
    SwingType,
)

__all__ = [
    "Candlestick",
    "ALPHA_STAGE",
    "AlphaQualityPolicy",
    "AlphaQualityRejection",
    "AlphaReason",
    "BreakerBlock",
    "BreakerStatus",
    "BreakerType",
    "BacktestResult",
    "DataValidationResult",
    "DealingRange",
    "FVGStatus",
    "FVGType",
    "FairValueGap",
    "ExitPlan",
    "ExitPolicy",
    "ExitPolicyReport",
    "ExitTradeResult",
    "EntryPathAudit",
    "EntryConfirmationResult",
    "EntryConfirmationStatus",
    "EntryRoute",
    "EntryRouteResult",
    "EntryRouteStatus",
    "DailyValueLocation",
    "FVGBodyBand",
    "FVGWidthBand",
    "PDArrayQualityObservation",
    "ParticipationObservation",
    "RelativeVolumeBand",
    "PlaybookClassification",
    "PlaybookClassificationReason",
    "PlaybookFamily",
    "StrategyMetadataObservation",
    "StrategyMetadataQuality",
    "StrategyEvaluationObservation",
    "StrategyEvaluationQuality",
    "StrategyEvaluationStatus",
    "validate_strategy_portfolio_registry",
    "EntryPolicy",
    "MarketDeliveryAssessment",
    "MarketDeliveryReason",
    "L1ExecutionSnapshot",
    "BookWalkEstimate",
    "DepthExecutionSnapshot",
    "DepthLevel",
    "CostStressContext",
    "CostStressResult",
    "CostStressStatus",
    "CollectionDataGap",
    "CollectionGapStatus",
    "PaperOrderEvent",
    "PaperOrderReason",
    "PaperOrderStatus",
    "ReconciliationDisposition",
    "ReconciliationReason",
    "VenueOrderState",
    "VenueOrderStatus",
    "VenueOrderUpdate",
    "VenueReconciliationDecision",
    "VenueUpdateSource",
    "PortfolioExposure",
    "PortfolioRiskDecision",
    "PortfolioRiskReason",
    "PortfolioRiskVerdict",
    "PortfolioReturnObservation",
    "PortfolioReturnQuality",
    "ExecutionSchedulingDecision",
    "SchedulingReason",
    "SchedulingVerdict",
    "HTFShadowTradeObservation",
    "HTFShadowTradePlan",
    "ShadowTradeOutcome",
    "LiquidityPool",
    "IntrabarOutcome",
    "HTFSwingRejection",
    "HTFSwingRejectReason",
    "HTFSignalProvenance",
    "HTFReplayOutcome",
    "HTFTradeReplayResult",
    "HTFEntryPathAudit",
    "LiquiditySweep",
    "LiquidityType",
    "PoolStatus",
    "PerformanceMetrics",
    "Position",
    "PositionSide",
    "PositionStatus",
    "PortfolioState",
    "SignalSide",
    "SignalStatus",
    "MarketTrend",
    "ManagedTradeResult",
    "ManagementAction",
    "OBStatus",
    "OBType",
    "Order",
    "OpportunityAssessment",
    "OpportunityReason",
    "OpportunityStage",
    "LifecycleNotificationDecision",
    "NotificationAuthorization",
    "NotificationDisposition",
    "NotificationPhase",
    "NotificationReason",
    "OrderStatus",
    "OrderType",
    "OrderBlock",
    "StructureBreak",
    "StructureBreakType",
    "StructureLevel",
    "SwingPoint",
    "StopPathClass",
    "OrderLifecycleReason",
    "PendingOrderExpiry",
    "PendingOrderInvalidation",
    "PendingOrderLifecyclePolicy",
    "StructuralFreshnessPolicy",
    "SwingType",
    "SweepType",
    "TargetLevel",
    "TargetType",
    "TradeManagementPolicy",
    "TradeManagementReport",
    "TradeSignal",
    "trade_signal_id",
]
