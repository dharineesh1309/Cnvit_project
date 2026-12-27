# HTTP API (backend -> frontend)

Bodies are the models in `models.py` (TypeScript: `types.ts`). Errors are `{"detail": "..."}` with 4xx/5xx.

| Method and path | Body | Returns |
|---|---|---|
| GET `/api/health` | | `{"ok": true}` |
| GET `/api/cases` | | `Case[]`, main demo company only |
| GET `/api/cases/{case_id}` | | `Case` or 404 |
| POST `/api/cases/{case_id}/investigate` | | `RunStarted` |
| GET `/api/runs/{run_id}/events` | | server-sent events, each `data: <StepEvent JSON>` |
| POST `/api/cases/{case_id}/decision` | `Decision` | `Case` with action results. 409 unless AWAITING_APPROVAL |
| POST `/api/sandbox` | | `SandboxOptions` |
| POST `/api/sandbox/{sandbox_id}/steps` | `FraudStep` | `StepResult` |
| POST `/api/sandbox/{sandbox_id}/submit` | `{"payment_id": "..."}` | `SubmitResult` |
| GET `/api/eval` | | `EvalReport` |
| GET `/api/access-risks` | | `AccessRisk[]`, main demo company only (stage 2) |
| POST `/api/access-risks/{risk_id}/fix` | `{"approver": "Asha"}` | `AccessRisk[]` scanned again with every approved fix in place. `closed_by` is set on those that are gone. Undone after five minutes, like a decided case |
| GET `/api/redteam` | | `RedTeamReport` (stage 2) |

- `Case.decided_by` and `decided_at` are set once a person approves or declines.
- Main demo cases go back to `OPEN` five minutes after they were last investigated or decided, so each visitor can watch a live run.
- Event streams replay from `seq` 1 when a client reconnects, so ignore any `seq` already seen.
- Close the `EventSource` on `done`. Otherwise the browser reconnects forever.
- Everything else is served from `frontend/dist`, so the whole product is one deployed app.

# Python entry points (between backend and world)

- `from world import open_world` : see `world_api.py`.
- `from backend.service import investigate` : `investigate(payment_id, sandbox_id=None, mode="agent" | "rules_only") -> Case`.
  Used by `world/eval`. Synchronous; raises `KeyError` for an unknown payment.
- `world/eval/report.json` holds an `EvalReport`. Backend serves it at `/api/eval`, or an empty report if missing.
- `world/eval/redteam.json` holds a `RedTeamReport`, served the same way at `/api/redteam`.
