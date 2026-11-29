"""Stage 2 login schemas.

The credential scheme is UNRESOLVED: `credential` is an opaque string only.
No password, hashing, encoding, or authentication behavior is defined here,
and no existing auth route or runtime behavior is modified.
"""

from typing import Literal

from pydantic import BaseModel

__all__ = ["LoginRequest", "LoginResponse"]


class LoginRequest(BaseModel):
    reg_no: str
    credential: str  # opaque; scheme UNRESOLVED


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
