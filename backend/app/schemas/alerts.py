"""Alert contract from Section 8.2.

The WebSocket ALERT event name is mapping metadata only; Alert has no type field.
"""

from typing import Literal

from pydantic import BaseModel

from .common import Ms

__all__ = ["Alert"]


class Alert(BaseModel):
    id: str
    message: str
    severity: Literal["info", "warn", "critical"]
    ts: Ms
