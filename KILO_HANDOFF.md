# KILO_HANDOFF.md — GENESIS 2026 Backend Development Handoff

## Instructions for Kilo: Start Here

1. **Read this entire document before doing any work.**
2. **Inspect the repository yourself before acting.** This document is a handoff, not a substitute for current repository state.
3. **Work one stage at a time.** Do not start Stage 3C or any later stage until the user explicitly approves it.
4. **Explain WHY before HOW.** Before implementation, state the goal, constraints, proposed files, tooling/dependency choices, and risks.
5. **Do not modify runtime behavior merely to match proposed M0 contracts.** M0 contracts are definitions/artifacts, not runtime changes.
6. **Do not stage, commit, or push anything unless the user explicitly requests it.**
7. **Preserve all existing uncommitted work.** Never overwrite unrelated files or "clean up" untracked work.
8. **Use focused tests after each implementation stage.** Report exact commands and exact results; never claim a test passed unless it was actually run.
9. **Ask for approval before moving to the next stage.**

---

## 1. Project overview

GENESIS 2026 is a virtual stock market simulation platform for VIT Bhopal University. It is designed for ~500 concurrent participants trading 30 fictional companies through 10 macroeconomic eras. The repository contains:

- **FastAPI backend** under `backend/app/`
- **React/Vite frontend** under `frontend/`
- **PostgreSQL schema** under `db/`
- **Nginx deployment configuration** under `nginx/`
- **Docker Compose** deployment files
- **Authoritative PRD PDF**: `GENESIS_2026_Virtual_Stock_Market_Simulation_PRD.pdf`
- **Additional docs**: `README.md`, `READMEbyRishab.md`, `RUNNING_THE_PROJECT.md`, `docs/ARCHITECTURE.md`, `docs/TEAM_TASKS.md`

Runtime architecture from `docs/ARCHITECTURE.md`:

```text
Browser (React SPA)
  -> Nginx :443
  -> FastAPI (one uvicorn worker)
  -> PostgreSQL private network

FastAPI process holds RAM state:
  - prices / anchors
  - flags
  - leaderboard cache
  - WebSocket hub

Background tasks:
  - tick_engine.supervisor()  (5-8s jitter, RAM only)
  - leaderboard_loop()
```

Important runtime facts verified in the repository:

- Runtime entry point is `backend/app/main.py` (`uvicorn app.main:app` in `docker-compose.yml`).
- Runtime has inline `/api/health` and `/ws` in `app/main.py`.
- Runtime routers are under `backend/app/routers/`.
- Runtime WebSocket manager supports `PRICE_UPDATE`, `ERA_TRIGGERED`, `RANK_UPDATE`, `MARKET_STATUS`, and `PONG`.
- Runtime uses one uvicorn worker because prices and the WebSocket hub are process-local RAM state.
- PostgreSQL is private; clients communicate only through FastAPI.
- The frontend currently has no TypeScript configuration and no generated-contract tooling.

### Assignment

The user's assignment is **M0 Contracts + M1 Core**.

- **M0 Contracts** means defining and verifying the API/data contract layer only:
  - Pydantic schema models
  - deterministic OpenAPI artifact
  - deterministic WebSocket event manifest
  - TypeScript contract generation
  - contract drift detection
  - Makefile/CI integration
  - focused contract tests
- **M1 Core** means implementing the next core backend phase from the authoritative specification. M1 has **not** started in this work.

M0 deliberately does **not** change runtime behavior, authentication, admin/trading/database logic, WebSocket runtime behavior, or frontend runtime code.

---

## 2. Requirement-status labels: `[DEF]`, `[PROPOSED]`, `[MAIN]`, `[SUGGESTED]`

A repository-wide text search did **not** find literal `[DEF]`, `[PROPOSED]`, `[MAIN]`, or `[SUGGESTED]` markers in the checked files. These labels came from the assignment/specification brief used during the OpenCode work and should be treated as requirement provenance supplied with the task, not as labels present in repository text files.

Use them as follows:

| Label | Meaning for this work |
|---|---|
| `[DEF]` | Definitive/authoritative requirement. Implement exactly as specified unless the user changes it. |
| `[PROPOSED]` | Proposed contract shape. It may be desired for M0 artifacts but is **not** evidence that runtime already implements it. Do not alter runtime to match it without explicit approval. |
| `[MAIN]` | Existing mainline runtime implementation in the repository. Preserve it unless the user explicitly authorizes runtime changes. |
| `[SUGGESTED]` | Non-authoritative idea or recommendation. Do not implement it without approval. |

Practical implication: many M0 contract shapes differ from `[MAIN]` runtime behavior. Those differences are recorded, not fixed.

---

## 3. Specification sources inspected

The following were inspected:

- `GENESIS_2026_Virtual_Stock_Market_Simulation_PRD.pdf`
  - The local PDF has a damaged xref table, but `pdftotext -layout ... -` recovered readable text.
  - Relevant sections include §7 peace-time market engine, §8 trading/dealer model, §8.2 collateralized short selling and margin accounting, §10 bounding graph, §13 network hardening, §14 PostgreSQL schema, §15 REST/WebSocket protocol, §16 load testing.
- `README.md`
- `READMEbyRishab.md`
- `RUNNING_THE_PROJECT.md`
- `docs/ARCHITECTURE.md`
- `docs/TEAM_TASKS.md`
- `backend/app/`
- `backend/contracts/`
- `backend/tests/contract/`
- `frontend/package.json` and `frontend/` directory listing
- `Makefile`, `docker-compose.yml`, `backend/requirements.txt`
- Git branch/remotes/HEAD/status

The PDF PRD contains a WebSocket example using `event: "PRICE_TICK"` with `data`, while `docs/ARCHITECTURE.md` and runtime use different event names. Stage 3B's eight-event manifest is an M0 contract artifact and does not reconcile these runtime/spec conflicts.

---

## 4. Completed implementation history

## Stage 1 — Pydantic models

**Status:** implemented, reviewed, and approved.

### Files created

```text
backend/app/schemas/__init__.py
backend/app/schemas/common.py
backend/app/schemas/account.py
backend/app/schemas/market.py
backend/app/schemas/alerts.py
backend/app/schemas/bootstrap.py
backend/app/schemas/orders.py
backend/tests/contract/test_model_contracts.py
```

### Models and important decisions

- `common.py`
  - `Money = float`, `Ms = int`, `EpochSeconds = int`, `Sym = str`
  - `Side = Literal["LONG", "SHORT"]`
  - `Action = Literal["BUY", "SELL", "SHORT", "COVER"]`
  - `TF = Literal["5s", "15s", "1m"]`
  - `ClientOrderId = Annotated[UUID, AfterValidator(_require_uuid4)]`
  - `ApiErrorBody(code, message, retry_after_ms)`
  - `ApiError(error)`
  - No decimal precision validator, rounding, coercion, retry-header conversion, or serialization policy.
  - `retry_after_ms` omit-vs-null behavior remains unresolved. Pydantic's ordinary default is not asserted as a contract.
- `account.py`
  - `Wallet(cash, locked_collateral, unrealized_pnl, net_worth, buying_power)`
  - `Holding(symbol, type, qty, avg_entry_price, market_price, unrealized_pnl, unrealized_pnl_pct)`
  - `Holding.qty` is a plain `float`; no invented validation.
- `market.py`
  - `Candle(t, o, h, l, c, v)` where `t` is epoch seconds.
  - `StockTick(p, chg_pct, vol, buy_vol_30s, sell_vol_30s, impact_pct)`
  - `TickFrame(type="tick", seq, ts, paused, stocks)` where `ts` is UTC epoch milliseconds.
  - Cadence is runtime behavior, not a Pydantic field or validator.
- `alerts.py`
  - `Alert(id, message, severity, ts)`
  - `Alert` has **no** `type` field.
- `bootstrap.py`
  - `BootstrapUser(user_id, reg_no, is_frozen)`
  - `BootstrapResponse(server_time, user, wallet, holdings, tick, candles, news)`
- `orders.py`
  - `OrderRequest(client_order_id, symbol, action, qty)` with `qty: int > 0`
  - `OrderResult(...)` with `qty: float` and nested `Wallet`/`Holding`
  - `SlipPreview(est_exec_price, impact_pct, required_margin, buying_power)`

### Tests

Verified in this handoff:

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_model_contracts.py
13 passed in 0.36s
```

Stage 1 + Stage 2 combined:

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_model_contracts.py tests/contract/test_stage2_contracts.py
50 passed
```

### Constraints / unresolved decisions

- No financial formulas or validators were invented.
- `Money` stays a JSON number; no two-decimal precision rule.
- `retry_after_ms` omit-vs-null remains unresolved.
- `Alert` has no `type` field.
- Runtime order/auth/WebSocket behavior was not changed.

---

## Stage 2 — Auth, admin, and WebSocket schemas

**Status:** implemented, reviewed, and approved.

### Files created or modified

```text
backend/app/schemas/auth.py                 (created)
backend/app/schemas/admin.py                (created; later modified in Stage 2.1)
backend/app/schemas/ws.py                   (created)
backend/app/schemas/__init__.py             (exports updated)
backend/tests/contract/test_stage2_contracts.py (created; later modified in Stage 2.1)
```

### Auth schemas

- `LoginRequest(reg_no: str, credential: str)`
- `LoginResponse(access_token: str, token_type: Literal["bearer"])`
- Credential scheme is opaque and unresolved. No password/hashing/encoding semantics were invented.
- Runtime `backend/app/routers/auth.py` uses `LoginIn(email, password)`, which conflicts with M0 `LoginRequest`. That conflict was intentionally not fixed.

### Admin schemas

Stage 2 created:

- `TopUpRequest(reg_no, amount)`
- `TradingPauseRequest(message | None = None)`
- `TradingResumeRequest(message | None = None)`
- `JitterRequest(enabled)`
- `EraRequest(era_id)`
- `PriceOverrideRequest(symbol, price)`
- `WhaleRequest(symbol, side, qty)`
- `UserFreezeRequest(reg_no, frozen)`

Canonical admin prefix is `/api/v1/admin`; no endpoints were created or modified. No `/admin/users/balance` schema exists.

### WebSocket payload schemas

- `PingPayload(type="ping")`
- `PongPayload(type="pong")`
- `CashTopUpPayload(type="CASH_TOPUP", amount, wallet)`
- `MarketStatusPayload(type="MARKET_STATUS", paused, message | None)`
- `EraShockPayload(type="ERA_SHOCK", era_id, name, headline, ts)`
- `AccountUpdatePayload(type="ACCOUNT_UPDATE", wallet, is_frozen)`
- `Alert` and `TickFrame` are reused directly, not duplicated.
- No discriminated union was created because not every payload has a `type` field.
- No cadence, interval, timing, or connection behavior was encoded.

### Tests

Verified in this handoff:

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_stage2_contracts.py
37 passed in 0.41s
```

The current Stage 2 test file includes Stage 2.1 tests.

---

## Stage 2.1 — Admin alert schema

**Status:** implemented, reviewed, and approved.

### Files modified

```text
backend/app/schemas/admin.py
backend/app/schemas/__init__.py
backend/tests/contract/test_stage2_contracts.py
```

### Model

```python
class AdminAlertRequest(BaseModel):
    message: str
    severity: Literal["info", "warn", "critical"]
```

### Tests

Included in the Stage 2 run above (37 passed). No separate Stage 2.1 command was run in this handoff.

### Constraints

- No alert runtime behavior was changed.
- No WebSocket event contract was changed.
- `/admin/users/balance` remains unresolved and absent.

---

## Stage 3A — OpenAPI contract export

**Status:** implemented, reviewed, and approved.

### Files created

```text
backend/app/contracts/__init__.py
backend/app/contracts/openapi.py
backend/contracts/openapi.json
backend/tests/contract/test_openapi_stage3a_contracts.py
```

### Implementation details

- Standalone OpenAPI `3.1.0` artifact.
- Info:
  - title: `GENESIS 2026 M0 Contracts`
  - version: `0.1.0`
- `paths` is `{}`; no fake endpoints or operations.
- All 30 approved public M0 Pydantic models are in `components.schemas`.
- Nested references are preserved using `ref_template="#/components/schemas/{model}"`.
- Non-model aliases (`Money`, `Ms`, `Sym`, `Side`, `Action`, `TF`, `ClientOrderId`, `EpochSeconds`) are not standalone components.
- Output path is derived from `__file__`, independent of current working directory:
  - `backend/contracts/openapi.json`
- Serialization is deterministic:
  - `json.dumps(..., indent=2, sort_keys=True, ensure_ascii=False) + "\n"`
  - UTF-8, LF newline
- Regeneration command:
  ```bash
  cd backend
  PYTHONDONTWRITEBYTECODE=1 python -m app.contracts.openapi
  ```

### Exported model names

```text
AccountUpdatePayload
AdminAlertRequest
Alert
ApiError
ApiErrorBody
BootstrapResponse
BootstrapUser
Candle
CashTopUpPayload
EraRequest
EraShockPayload
Holding
JitterRequest
LoginRequest
LoginResponse
MarketStatusPayload
OrderRequest
OrderResult
PingPayload
PongPayload
PriceOverrideRequest
SlipPreview
StockTick
TickFrame
TopUpRequest
TradingPauseRequest
TradingResumeRequest
UserFreezeRequest
Wallet
WhaleRequest
```

### Tests and verification

Verified in this handoff:

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_openapi_stage3a_contracts.py
8 passed in 0.49s
```

Read-only verification in this handoff also confirmed:

- 30 artifact schemas match 30 public Pydantic models.
- All field names and JSON Schema type shapes match source models.
- No field/type mismatches.
- All `$ref`s resolve.
- No `$defs` or `definitions` keys remain.
- Artifact bytes match fresh serialization.
- `paths` is `{}`.
- No `new_cash` or `delta` fields.

### Known Stage 3A concerns

These were reported during review and not fixed:

- **Medium:** `test_all_approved_m0_models_are_exported` compares against implementation-derived `M0_MODEL_NAMES`, not an independent hard-coded approved list.
- **Medium:** `ApiErrorBody.retry_after_ms` exports `"default": null`; this is Pydantic's validation default but could be read as resolving the unresolved omit-vs-null behavior.
- **Medium:** Pydantic is not directly pinned in `backend/requirements.txt`, so byte determinism is environment-scoped.
- **Low:** `backend/app/schemas/__init__.py` still says Stage 3 is "intentionally deferred," which is stale after Stage 3A/3B.

---

## Stage 3B — WebSocket event registry / event manifest

**Status:** implementation authorized and completed; final read-only review passed all checks with no concerns. No explicit post-review approval message was captured in the available context, but the work is complete and ready to proceed only when the user approves Stage 3C.

### Files created

```text
backend/app/contracts/websocket.py
backend/contracts/websocket-events.json
backend/tests/contract/test_websocket_stage3b_contracts.py
```

### Artifact structure

Path:

```text
backend/contracts/websocket-events.json
```

Top-level shape:

```json
{
  "events": [
    {
      "direction": "client_to_server | server_to_client",
      "name": "exact-wire-event-name",
      "payload": {
        "$ref": "openapi.json#/components/schemas/SchemaName"
      }
    }
  ]
}
```

Exactly eight events in stable specified order:

| Direction | Event | Payload reference |
|---|---|---|
| `client_to_server` | `ping` | `openapi.json#/components/schemas/PingPayload` |
| `server_to_client` | `pong` | `openapi.json#/components/schemas/PongPayload` |
| `server_to_client` | `tick` | `openapi.json#/components/schemas/TickFrame` |
| `server_to_client` | `CASH_TOPUP` | `openapi.json#/components/schemas/CashTopUpPayload` |
| `server_to_client` | `ALERT` | `openapi.json#/components/schemas/Alert` |
| `server_to_client` | `MARKET_STATUS` | `openapi.json#/components/schemas/MarketStatusPayload` |
| `server_to_client` | `ERA_SHOCK` | `openapi.json#/components/schemas/EraShockPayload` |
| `server_to_client` | `ACCOUNT_UPDATE` | `openapi.json#/components/schemas/AccountUpdatePayload` |

### Important decisions

- Exact event-name casing is preserved.
- `ALERT` maps directly to `Alert`; `Alert` has no `type` field.
- `tick` maps directly to `TickFrame`.
- No duplicate Pydantic models were created.
- No discriminated union was introduced.
- No cadence, interval, timing, or heartbeat fields were introduced.
- The manifest is separate from OpenAPI; it only uses relative JSON references into `openapi.json`.
- `websocket.py` imports only stdlib modules (`json`, `pathlib`, `typing`) and does not import runtime WebSocket code or `app.main`.
- Output path is derived from `__file__`, independent of working directory.
- Serialization is deterministic with sorted keys, fixed indentation, UTF-8, and LF final newline.
- Regeneration command:
  ```bash
  cd backend
  PYTHONDONTWRITEBYTECODE=1 python -m app.contracts.websocket
  ```

### Tests and verification

Verified in this handoff:

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_websocket_stage3b_contracts.py
9 passed in 0.35s
```

Final read-only review results: all 9 requested checks returned **PASS** with no concerns:

1. exactly eight events with correct names/casing/order/directions/payloads
2. every external JSON reference resolves
3. `ALERT` references `Alert` directly with no `type` field
4. `tick` references `TickFrame` directly
5. no timing rules, cadence, discriminated unions, or invented payload fields
6. deterministic UTF-8 serialization with LF final newline
7. default output path independent of cwd
8. tests verify the generated artifact, not only the in-memory manifest
9. no runtime or frontend files modified

---

## 5. Verified test totals

Verified in this handoff:

```text
cd backend
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_model_contracts.py
13 passed in 0.36s

PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_stage2_contracts.py
37 passed in 0.41s

PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_openapi_stage3a_contracts.py
8 passed in 0.49s

PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_websocket_stage3b_contracts.py
9 passed in 0.35s
```

Combined focused contract suite:

```text
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/test_model_contracts.py tests/contract/test_stage2_contracts.py tests/contract/test_openapi_stage3a_contracts.py tests/contract/test_websocket_stage3b_contracts.py
67 passed in 0.63s
```

Therefore the claimed total of **67 tests passed** is verified.

### Unrelated test limitation

`backend/tests/contract/test_openapi_contracts.py` is an existing runtime OpenAPI test and was not modified. It cannot collect locally because `asyncpg` is not installed:

```text
ModuleNotFoundError: No module named 'asyncpg'
1 error in 0.94s
```

No dependency was installed and `backend/requirements.txt` was not changed.

---

## 6. File-by-file inventory

### M0 contract source files

| File | Purpose |
|---|---|
| `backend/app/schemas/__init__.py` | Public exports for all M0 Pydantic schemas and aliases. |
| `backend/app/schemas/common.py` | Common primitives, `ApiErrorBody`, `ApiError`, UUIDv4 `ClientOrderId`. |
| `backend/app/schemas/account.py` | `Wallet`, `Holding`. |
| `backend/app/schemas/market.py` | `Candle`, `StockTick`, `TickFrame`. |
| `backend/app/schemas/alerts.py` | `Alert` with no `type` field. |
| `backend/app/schemas/bootstrap.py` | `BootstrapUser`, `BootstrapResponse`. |
| `backend/app/schemas/orders.py` | `OrderRequest`, `OrderResult`, `SlipPreview`. |
| `backend/app/schemas/auth.py` | `LoginRequest`, `LoginResponse`. |
| `backend/app/schemas/admin.py` | Admin request schemas including `AdminAlertRequest`. |
| `backend/app/schemas/ws.py` | WebSocket payload schemas; reuses `Alert` and `TickFrame`. |
| `backend/app/contracts/__init__.py` | Package marker/docstring only; deliberately no eager imports. |
| `backend/app/contracts/openapi.py` | Builds/serializes/exports Stage 3A OpenAPI artifact. |
| `backend/app/contracts/websocket.py` | Builds/serializes/exports Stage 3B WebSocket event manifest. |

### Generated artifacts

| File | Purpose |
|---|---|
| `backend/contracts/openapi.json` | Standalone OpenAPI 3.1 document with 30 M0 schemas and empty `paths`. |
| `backend/contracts/websocket-events.json` | Standalone eight-event WebSocket manifest using relative refs into `openapi.json`. |

### Contract tests

| File | Purpose |
|---|---|
| `backend/tests/contract/test_model_contracts.py` | Stage 1 schema field/type/validation tests. |
| `backend/tests/contract/test_stage2_contracts.py` | Stage 2/2.1 login, admin, WS payload tests. |
| `backend/tests/contract/test_openapi_stage3a_contracts.py` | Stage 3A OpenAPI artifact tests. |
| `backend/tests/contract/test_websocket_stage3b_contracts.py` | Stage 3B event manifest tests. |
| `backend/tests/contract/test_openapi_contracts.py` | Existing runtime OpenAPI test; unmodified; blocked locally by missing `asyncpg`. |

### Relevant runtime/config files (not modified for M0)

| File | Relevance |
|---|---|
| `backend/app/main.py` | Live FastAPI app; inline `/api/health` and `/ws`; imports runtime routers and background tasks. |
| `backend/app/routers/auth.py` | Runtime auth uses inline `RegisterIn`/`LoginIn` with `email`/`password`. |
| `backend/app/routers/admin.py` | Runtime admin endpoints; no `/users/balance`. |
| `backend/app/routers/trade.py` | Runtime inline `OrderRequest`, `OrderPreviewRequest`, `OrderIn`. |
| `backend/app/services/ws_manager.py` | Runtime WS event names differ from M0 manifest. |
| `docs/ARCHITECTURE.md` | Runtime WS table and design rules. |
| `backend/requirements.txt` | Runtime dependency pins; no explicit Pydantic pin or TS generator dependency. |
| `Makefile` | Only `up`, `down`, `logs`, `test`, `seed`; no contract targets yet. |
| `frontend/package.json` | Vite/React only; no TypeScript dependency or generation script. |
| `docker-compose.yml` | Runs backend with one uvicorn worker. |

---

## 7. Architectural decisions and restrictions

These are binding for continued M0 work:

1. **Do not modify existing runtime behavior merely to make it match proposed contracts.**
2. **Do not invent unspecified business rules, authentication semantics, financial rules, or payload fields.**
3. **Keep M0 contract artifacts separate from live runtime OpenAPI.**
   - Stage 3A does not import `app.main`.
   - Stage 3A emits no paths/operations.
4. **Do not add fake API endpoints.**
5. **Do not introduce WebSocket cadence validators or timing fields into Pydantic schemas.**
6. **Reuse `Alert` directly for ALERT and `TickFrame` directly for tick.**
7. **Preserve deterministic artifact generation.**
   - Stable ordering
   - `sort_keys=True`
   - UTF-8
   - LF final newline
   - output path from `__file__`
8. **Do not modify frontend runtime code as part of M0.**
9. **Do not stage, commit, or push unless explicitly requested.**
10. **Preserve all existing uncommitted work and never overwrite unrelated changes.**

---

## 8. Known issues, conflicts, and unresolved questions

### Runtime vs M0 contract conflicts — deliberately not fixed

| Area | M0 contract | Runtime / repository | Status |
|---|---|---|---|
| Login | `LoginRequest(reg_no, credential)` | `LoginIn(email, password)` in `app/routers/auth.py` | Conflict recorded; runtime untouched. |
| Login response | `access_token`, `token_type="bearer"` | runtime returns `token`, `role`, `name` | Conflict recorded; runtime untouched. |
| WS events | exact eight-event manifest | uppercase `PING`/`PONG`, `PRICE_UPDATE`, `ERA_TRIGGERED`, `RANK_UPDATE`, `MARKET_STATUS` with `open` | Conflict recorded; runtime untouched. |
| `MARKET_STATUS` payload | `paused: bool`, optional `message` | `{"type": "MARKET_STATUS", "open": bool}` | Conflict recorded; runtime untouched. |
| Order schemas | M0 `OrderRequest` in `app/schemas/orders.py` | inline `OrderRequest` in `app/routers/trade.py` | Both exist; runtime untouched. |
| Validation errors | target HTTP `400 VALIDATION_ERROR` from proposed contract context | runtime currently uses FastAPI/HTTPException patterns including `422` | Not migrated; requires separate approval. |

### Other unresolved items

- `ApiErrorBody.retry_after_ms` omit-vs-null behavior is unresolved. Stage 3A artifact contains Pydantic's `"default": null`; no serialization policy was chosen.
- `/admin/users/balance` is unresolved and intentionally absent.
- Runtime WebSocket cadence is 15s client ping in the PRD and 5-8s tick jitter in runtime; no timing behavior is included in M0 schemas or the event manifest.
- Pydantic is not directly pinned in `backend/requirements.txt`; local versions differ from requirements pins.
- `asyncpg` is missing locally, blocking runtime OpenAPI test collection.
- No `.github/` directory or CI workflow exists.
- No `frontend/tsconfig.json` and no TypeScript generator dependency exist.
- `backend/app/schemas/__init__.py` contains a stale docstring saying Stage 3 is deferred.
- Stage 3A tests use implementation-derived `M0_MODEL_NAMES` for the approved-name assertion.

### Local environment observed

```text
fastapi 0.165.0
pydantic 2.10.3
pydantic-settings 2.6.1
httpx 0.28.1
pytest 8.3.4
pytest-asyncio not installed
asyncpg not installed
```

`backend/requirements.txt` pins:

```text
fastapi==0.115.*
httpx==0.27.*
asyncpg==0.29.*
pytest==8.*
pytest-asyncio==0.23.*
```

Do not install dependencies or change requirements to work around local test failures unless explicitly approved.

---

## 9. Current Git state

Inspected at handoff creation time:

```text
Branch: feature/vinayak-m0-contracts

Remotes:
origin   https://github.com/bhagatvinayak79-ux/GENESIS2026.git (fetch/push)
upstream https://github.com/genaicommunityofficial/GENESIS2026.git (fetch/push)

Latest commit:
c644f3d643c4b3b94ebf991d3e161b4ffc01a324
Merge pull request #7 from AdityaVerma2809/feature/m4-m9-trading-verification
NITIN SHARMA <nitin.25bai11122@vitbhopal.ac.in>
2026-11-29T10:01:41+05:30
```

Tracked modifications:

```text
git diff --name-only
(no output)
```

Staged changes:

```text
git diff --cached --name-only
(no output)
```

Untracked files at inspection time (before `KILO_HANDOFF.md` was created):

```text
?? backend/app/contracts/__init__.py
?? backend/app/contracts/openapi.py
?? backend/app/contracts/websocket.py
?? backend/app/schemas/__init__.py
?? backend/app/schemas/account.py
?? backend/app/schemas/admin.py
?? backend/app/schemas/alerts.py
?? backend/app/schemas/auth.py
?? backend/app/schemas/bootstrap.py
?? backend/app/schemas/common.py
?? backend/app/schemas/market.py
?? backend/app/schemas/orders.py
?? backend/app/schemas/ws.py
?? backend/contracts/openapi.json
?? backend/contracts/websocket-events.json
?? backend/tests/contract/test_model_contracts.py
?? backend/tests/contract/test_openapi_stage3a_contracts.py
?? backend/tests/contract/test_stage2_contracts.py
?? backend/tests/contract/test_websocket_stage3b_contracts.py
```

No M0 work has been committed or pushed. HEAD is still the pre-existing merge commit above. After this handoff file is created, `KILO_HANDOFF.md` will also appear as an untracked file.

---

## 10. Next task — Stage 3C TypeScript contract generation

**Do not start Stage 3C until the user explicitly approves implementation.**

Kilo should first perform read-only reconnaissance:

1. Inspect existing TypeScript setup and available tooling.
   - Verified: `frontend/package.json` has only `dev`, `build`, `preview`.
   - Verified: no `frontend/tsconfig.json`.
   - Verified: no generated contract directory.
2. Inspect generated contract artifacts:
   - `backend/contracts/openapi.json`
   - `backend/contracts/websocket-events.json`
3. Evaluate a suitable TypeScript generator compatible with:
   - OpenAPI 3.1 JSON Schema output
   - empty `paths` (schema-only document)
   - external relative refs from the WebSocket manifest into `openapi.json`
   - deterministic generation requirements
4. Before implementation, explain:
   - WHY that generator is appropriate
   - proposed dependency/package changes
   - proposed generated output path (likely under `frontend/contracts/generated-ts/`, but not yet approved)
   - how deterministic generation will be ensured
   - how tests will verify generated output
5. Wait for approval before creating/modifying files.

### Later planned stages — not started

- **Stage 3D:** deterministic contract drift detection.
- **Stage 3E:** Makefile/CI integration.
- **M0 final verification.**
- **M1 Core implementation**, following the authoritative project specification.

Do not assume any of these later stages have begun.

---

## 11. Operating instructions for Kilo

For every stage:

1. Read `KILO_HANDOFF.md`.
2. Inspect repository and Git state again.
3. State the goal and constraints.
4. Explain WHY before HOW.
5. Propose exact files/dependencies before implementation.
6. Wait for explicit approval if the stage is gated.
7. Implement narrowly; no unrelated changes.
8. Run focused tests with exact commands, e.g.:
   ```bash
   cd backend
   PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider -q tests/contract/<file>.py
   ```
9. Report exactly:
   - files created
   - files modified
   - files deleted
   - commands executed
   - actual results
   - unresolved issues
10. Ask before moving to the next stage.
11. Never stage, commit, or push without an explicit request.
12. Preserve all existing uncommitted work.
