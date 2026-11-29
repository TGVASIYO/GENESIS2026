# M9 Failover & Verification Runbook

## 1. Automated Test Suite
Run from `backend/`:
```powershell
python -m pytest -v
```

## 2. 1,000-WebSocket Load Test
```powershell
python tests/load/ws_1000.py --url "ws://localhost:8000/ws?token=<PARTICIPANT_JWT>" --clients 1000 --duration 60
```

## 3. 3-Tier Failover Drill Checklist
- [ ] **Primary Stop**: Stop Tier 1 EC2 backend container; verify client switches to Tier 2 within 3 seconds.
- [ ] **HTTP Polling Fallback**: Block WSS traffic or fail 3 WS reconnects; verify polling fallback resumes market updates every 1,000 ms.
- [ ] **PostgreSQL Restore**: Restore latest 120 s `pg_dump` snapshot on Tier 2 and verify `/api/v1/portfolio/me` matches pre-failover balances and holdings.
- [ ] **Idempotency Under Drop**: Resubmit a pending `POST /api/v1/orders` request with the same `client_order_id`; verify `replayed: true` and zero duplicate fills.
