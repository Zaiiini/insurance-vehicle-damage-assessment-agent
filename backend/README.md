# Backend – Insurance Vehicle Damage Assessment Agent (FastAPI)

## Run
```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # optional
uvicorn main:app --reload --port 8000
python worker.py                                       # second terminal: processes the job queue
```
The API only stores photos and queues jobs (`jobs` table). `worker.py` runs the pipeline and sends emails,
so heavy inference never blocks the API and queued work survives restarts. Run several workers to scale;
`EMBEDDED_WORKER=true` runs one inside the API instead (dev only).
Docs: http://localhost:8000/docs. Model weights download automatically on the first claim
(or at startup with `PRELOAD_MODELS=true`) into `models/weights/`.

No GPU / no weights yet? `MOCK_MODELS=true uvicorn main:app` runs the whole pipeline with fake detections.
Test: `pytest -q tests`

## Auth
Session cookie (HttpOnly). `POST /auth/register` (claimants only), `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`.
Adjusters: `python manage.py create-user --role adjuster ...`. Set `COOKIE_SECURE=true` when served over HTTPS.

## Endpoints
Role in brackets: [C] claimant (own claims only), [A] adjuster, [C/A] both.

| Endpoint | Job |
|---|---|
| POST /claims [C] | multipart: `files` (1+ photos), optional `claimant_name`, `claimant_email`. Saves photos, starts the agent |
| POST /claims/{id}/photos [C/A] | multipart `files`. Adds photos and re-runs the agent |
| GET /claims/{id} [C/A] | Claim (claimants see results only after the decision) + photos + findings + status (poll while `processing`) |
| PATCH /claims/{id}/findings/{fid} [A] | JSON `{part?, damage_type?, severity?, rejected?}`. Reviewer correction (model values kept in `original`) |
| POST /claims/{id}/findings [A] | JSON `{photo_id, part, damage_type, severity}`. Reviewer adds missed damage |
| POST /claims/{id}/approve [A] | JSON `{reviewer_notes?, send_email?}`. Only from `ready_for_review`; builds the final PDF, queues the email |
| POST /claims/{id}/reject [A] | JSON `{reason, send_email?}`. From `ready_for_review`, `needs_photos` or `failed` |
| POST /claims/{id}/email [A] | Re-send the decision email |
| GET /meta/labels [C/A] | Part / damage / severity choices (review UI, policyholder damage reports) |
| GET /claims/{id}/safety [C/A] | "Safety & next steps" PDF from fixed rules (`agent/safety_rules.py`), `?inline=true`. Any status except `processing` |
| POST /claims/{id}/reports [C] | Policyholder reports missed damage `{part, damage_type, note?, photo_id?}` while `ready_for_review` / `needs_photos` |
| POST /claims/{id}/reports/{rid}/review [A] | `{action: accept\|dismiss, severity?, note?}`. Accept adds a finding (source `claimant`). Approve is refused while reports are pending |
| GET /claims [C/A] | List (`q` searches id / claimant / email / plate), newest first. `?status=&limit=&offset=`, total in `X-Total-Count` header |
| GET /claims/{id}/report [C/A] | PDF, `?inline=true` to view in the browser (draft, or final after the decision; rebuilt after reviewer edits) |
| GET /claims/stats [A] | Claim counts per status |
| /media/uploads/..., /media/annotated/... [C/A] | Photos, only for the claim's owner or an adjuster |

Status flow: `processing` -> `needs_photos` (see `message`, `missing_items`) or `ready_for_review` -> `approved` / `rejected` (or `failed`).

## Postgres later
`pip install psycopg2-binary`, then `DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/claims`. Nothing else changes.
(Add Alembic migrations before production; `create_all` only creates missing tables.)

## Layout
`api/` routes, schemas, uploads · `agent/` pipeline steps · `models/` YOLO weights + loader · `db/` ORM tables + session
