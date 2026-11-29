"""Stage 1 core and Stage 2 M0 contracts.

Stage 3 (OpenAPI export, TypeScript generation, drift checks, schema
registration) and all runtime behavior are intentionally deferred.
"""

from .account import Holding, Wallet
from .admin import (
    AdminAlertRequest,
    EraRequest,
    JitterRequest,
    PriceOverrideRequest,
    TopUpRequest,
    TradingPauseRequest,
    TradingResumeRequest,
    UserFreezeRequest,
    WhaleRequest,
)
from .alerts import Alert
from .auth import LoginRequest, LoginResponse
from .bootstrap import BootstrapResponse, BootstrapUser
from .common import (
    Action,
    ApiError,
    ApiErrorBody,
    ClientOrderId,
    EpochSeconds,
    Money,
    Ms,
    Side,
    Sym,
    TF,
)
from .market import Candle, StockTick, TickFrame
from .orders import OrderRequest, OrderResult, SlipPreview
from .ws import (
    AccountUpdatePayload,
    CashTopUpPayload,
    EraShockPayload,
    MarketStatusPayload,
    PingPayload,
    PongPayload,
)

__all__ = [
    "AccountUpdatePayload",
    "Action",
    "AdminAlertRequest",
    "Alert",
    "ApiError",
    "ApiErrorBody",
    "BootstrapResponse",
    "BootstrapUser",
    "Candle",
    "CashTopUpPayload",
    "ClientOrderId",
    "EpochSeconds",
    "EraRequest",
    "EraShockPayload",
    "Holding",
    "JitterRequest",
    "LoginRequest",
    "LoginResponse",
    "MarketStatusPayload",
    "Money",
    "Ms",
    "OrderRequest",
    "OrderResult",
    "PingPayload",
    "PongPayload",
    "PriceOverrideRequest",
    "Side",
    "SlipPreview",
    "StockTick",
    "Sym",
    "TF",
    "TickFrame",
    "TopUpRequest",
    "TradingPauseRequest",
    "TradingResumeRequest",
    "UserFreezeRequest",
    "Wallet",
    "WhaleRequest",
]
