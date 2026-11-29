"""Common Section 8.2 primitives and the ApiError envelope.

Stage 1 scope: definitions only. No financial validators, rounding, coercion,
retry-header conversion, or omit-vs-null serialization policy is applied here.

UNRESOLVED: whether `ApiErrorBody.retry_after_ms` is omitted or serialized as
`null` when absent. The field keeps Pydantic's ordinary default behavior; no
field exclusion, model serializer, or global serialization policy is chosen.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel

# JSON number contracts. Python aliases are wire mappings only; they do not
# enforce decimal precision or perform rounding.
Money = float
Ms = int
EpochSeconds = int
Sym = str

Side = Literal["LONG", "SHORT"]
Action = Literal["BUY", "SELL", "SHORT", "COVER"]
TF = Literal["5s", "15s", "1m"]


def _require_uuid4(value: UUID) -> UUID:
    """Enforce the specified UUIDv4 rule; Pydantic still serializes as a JSON string."""
    if value.version != 4:
        raise ValueError("client_order_id must be a UUIDv4")
    return value


ClientOrderId = Annotated[UUID, AfterValidator(_require_uuid4)]


class ApiErrorBody(BaseModel):
    """Error body shape.

    `retry_after_ms` is optional for validation only. The omit-vs-null wire
    behavior is UNRESOLVED; Pydantic's incidental default (currently emitting
    null when absent) is not a chosen contract and is not asserted by tests.
    """

    code: str
    message: str
    retry_after_ms: float | None = None


class ApiError(BaseModel):
    error: ApiErrorBody


__all__ = [
    "Action",
    "ApiError",
    "ApiErrorBody",
    "ClientOrderId",
    "EpochSeconds",
    "Money",
    "Ms",
    "Side",
    "Sym",
    "TF",
]
