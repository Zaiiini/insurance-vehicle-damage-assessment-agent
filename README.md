<div align="center">

# Insurance Vehicle Damage Assessment Agent

**From accident photos to a reviewed, signed-off damage report: computer vision does the first pass, a human makes the decision.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)
![YOLO](https://img.shields.io/badge/Ultralytics-YOLO_segmentation-111F68)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-5-646CFF?logo=vite&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)

<img src="docs/screenshots/sign-in.png" alt="Sign-in page: a damaged car with the detected damage outlined" width="860">

</div>

---

## Table of contents

- [Overview](#overview)
- [Features](#features)
- [Screenshots](#screenshots)
- [How it works](#how-it-works)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Using the app](#using-the-app)
- [API overview](#api-overview)
- [Safety rules engine](#safety-rules-engine)
- [Security](#security)
- [Testing](#testing)
- [Deploying to production](#deploying-to-production)
- [Limitations and roadmap](#limitations-and-roadmap)
- [Acknowledgements](#acknowledgements)
- [License](#license)

---

## Overview

Inspecting car damage for an insurance claim is slow and manual: someone has to look at every photo, work out which
parts are damaged and how badly, find the plate and VIN, and write a report.

This project automates the first pass. A policyholder uploads photos of their car; an AI agent checks the photo
quality, segments the damage and the car parts with YOLO models, reads the licence plate and VIN, decides how severe
each damage is, and drafts a PDF report. If the evidence is too weak, it asks for more photos instead of guessing.

**The AI never makes the decision.** An insurance adjuster reviews every claim, corrects or rejects findings, adds
anything that was missed, and approves or rejects the claim. Only then is the final report produced and emailed to
the policyholder.

## Features

### For policyholders
- **Guided claim filing.** Upload photos with a checklist of the shots needed (wide shots, close-ups, plate, VIN).
- **Live progress.** A four-step tracker: Submitted → Photo check → Adjuster review → Decision.
- **Preliminary result.** See which parts and damage types were found (severity stays hidden until the decision).
- **"Did we miss something?"** Report damage the AI missed. Each report goes to the adjuster to accept or dismiss.
- **"Can I drive my car?"** A clear verdict (do not drive / drive carefully / safe to drive) with a downloadable
  *Safety & next steps* PDF, available as soon as the photos are processed.
- **Final report.** Download or view the signed-off PDF and receive the decision by email.

### For insurance adjusters
- **Review queue** with counts per status, search (claim, name, email, plate) and filters.
- **Annotated photos** with damage masks drawn on them, plus plate, VIN and confidence scores.
- **Edit findings.** Change part, damage type or severity, reject false detections, add missed damage. The model's
  original output is kept for audit.
- **Policyholder reports.** Accept (choosing a severity) or dismiss with a reason. Approval is blocked until all are handled.
- **Approve or reject** with notes. The final PDF is rebuilt and the decision email is queued automatically.

### AI pipeline
- Photo quality gate (blur, brightness, size).
- Damage segmentation (dent, scratch, crack, glass shatter, broken lamp, flat tyre).
- Car part segmentation (21 exterior parts such as bumpers, doors, hood, fenders, lights, windows, wheels).
- Damage-to-part matching by mask overlap, with rule-based severity grading.
- Licence plate (fast-alpr) and VIN (PaddleOCR) reading, ordered so the most promising photos are tried first.
- Confidence check that requests more photos when the evidence is weak, naming exactly what is missing.

### Platform
- **Background job queue** stored in the database, with a separate worker process. Survives restarts and recovers
  stuck jobs.
- **Two separate portals** (policyholder and staff) with their own sign-in pages and session cookies.
- **PDF generation** for the claim report and the safety guide, both with plain-language guidelines.
- **Email delivery** over SMTP (STARTTLS or SSL); without SMTP, emails are saved to an outbox folder for development.
- **Mock mode** that runs the whole system with fake detections. No GPU or model download needed.

## Screenshots

| Policyholder: claim under review | Policyholder: decision |
|---|---|
| <img src="docs/screenshots/policyholder-under-review.png" alt="Policyholder view while the claim is under review" width="420"> | <img src="docs/screenshots/policyholder-decision.png" alt="Policyholder view after the claim was approved" width="420"> |

| Adjuster: review a claim |
|---|
| <img src="docs/screenshots/adjuster-review.png" alt="Adjuster review screen with findings, policyholder reports and the decision panel" width="640"> |

> The claim screenshots were taken in mock mode, so the photo is synthetic test data.

## How it works

```mermaid
flowchart LR
    A[Photos uploaded] --> B{Quality check}
    B -- too blurry / dark --> N[Needs photos]
    B -- usable --> C[Damage segmentation]
    C --> D[Part segmentation]
    D --> E[Plate & VIN OCR]
    E --> F[Match damage to parts<br/>+ severity rules]
    F --> G{Enough evidence?}
    G -- no --> N
    G -- yes --> H[Draft PDF report]
    H --> R[Adjuster review]
    N -. policyholder adds photos .-> A
    R -- approve / reject --> P[Final PDF + email]
```

| Step | What happens |
|---|---|
| 1. Quality check | Rejects photos that are blurry (variance of Laplacian), too dark or too bright, or too small. |
| 2. Damage segmentation | YOLO segmentation model finds damage regions and their masks. Photos are processed in batches. |
| 3. Part segmentation | A second YOLO model segments the car's exterior parts. |
| 4. Plate and VIN | fast-alpr reads the plate (photos showing a plate are tried first); PaddleOCR reads the VIN from close-ups, stopping early once a confident read is found. |
| 5. Matching and severity | Each damage mask is assigned to the part it overlaps most. Severity comes from how much of the part is damaged (under 3% minor, under 12% moderate, otherwise severe); breakage-type damage is raised one level. |
| 6. Confidence check | If there are too few usable photos or the detections are too uncertain, the claim goes to `needs_photos` with a list of what is missing. |
| 7. Draft report | Annotated photos and a draft PDF are created, and the claim moves to `ready_for_review`. |

### Claim lifecycle

```mermaid
stateDiagram-v2
    [*] --> processing: photos uploaded
    processing --> needs_photos: weak evidence
    processing --> ready_for_review: draft ready
    processing --> failed: error
    needs_photos --> processing: more photos added
    failed --> processing: more photos added
    ready_for_review --> approved: adjuster approves
    ready_for_review --> rejected: adjuster rejects
    needs_photos --> rejected
    failed --> rejected
    approved --> [*]
    rejected --> [*]
```

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[React SPA<br/>policyholder + staff portals]
    end
    subgraph Backend
        API[FastAPI<br/>auth, claims, media, PDFs]
        W[Worker<br/>YOLO + OCR pipeline, email]
    end
    DB[(SQLite / PostgreSQL<br/>claims, findings, users, jobs)]
    FS[(File storage<br/>uploads, annotated, reports)]
    SMTP[[SMTP server]]

    UI -- REST + session cookie --> API
    API -- enqueue job --> DB
    W -- claim next job --> DB
    API --- FS
    W --- FS
    W -- decision email --> SMTP
```

- The **API** never runs the models. It stores photos, writes a job to the `jobs` table and returns immediately.
- The **worker** claims jobs with an atomic update, runs the pipeline, and sends emails. Run several workers to
  scale; jobs left behind by a crashed worker are picked up again.
- For quick development, `EMBEDDED_WORKER=true` runs a worker thread inside the API process.

## Tech stack

| Layer | Technology |
|---|---|
| Backend API | Python 3.11, FastAPI, Uvicorn, Pydantic |
| Computer vision | Ultralytics YOLO (instance segmentation), OpenCV, NumPy |
| OCR | fast-alpr (licence plates, ONNX), PaddleOCR (VIN) |
| Database | SQLAlchemy 2.0, SQLite (WAL mode), PostgreSQL-ready |
| Reports and email | ReportLab (PDF), smtplib |
| Auth | scrypt password hashing (standard library), server-side sessions, HttpOnly cookies |
| Frontend | React 18, React Router 6, Vite 5 (no UI framework; hand-written CSS) |
| Testing | pytest, FastAPI TestClient, Playwright (manual end-to-end checks) |

## Project structure

```
.
├── backend/
│   ├── main.py              # FastAPI app, routers, startup
│   ├── worker.py            # Background worker: runs the job queue
│   ├── jobs.py              # Database-backed job queue (enqueue, claim, recover)
│   ├── auth.py              # Passwords, sessions, role checks
│   ├── manage.py            # CLI: create users, reset passwords, assign claims
│   ├── config.py            # All settings, read from environment / .env
│   ├── agent/
│   │   ├── pipeline.py      # Orchestrates the steps below for one claim
│   │   ├── quality.py       # 1. Photo quality gate
│   │   ├── segmentation.py  # 2-3. Damage and part segmentation (batched)
│   │   ├── ocr.py           # 4. Plate and VIN reading
│   │   ├── matching.py      # 5. Damage-to-part matching, severity rules
│   │   ├── confidence.py    # 6. Enough evidence?
│   │   ├── annotate.py      # Draws masks and labels on photos
│   │   ├── report.py        # 7. Claim report PDF with guidelines
│   │   ├── safety.py        # "Can I drive?" verdict + Safety & next steps PDF
│   │   ├── safety_rules.py  # The safety rules and wording, as reviewable data
│   │   ├── emailer.py       # Decision email (SMTP or local outbox)
│   │   └── labels.py        # Part / damage / severity vocabularies
│   ├── api/                 # Routes (auth, claims, media), schemas, upload validation
│   ├── db/                  # ORM models and session (with automatic column migration)
│   ├── models/              # Model loader; weights are downloaded into models/weights/
│   ├── tests/               # API end-to-end tests (mock models)
│   └── .env.example         # Documented configuration template
├── frontend/
│   ├── public/              # Static assets (sign-in photo)
│   └── src/
│       ├── api/client.js    # API client (cookies, portal header, errors)
│       ├── auth/            # Auth context, route guards, portal definitions
│       ├── pages/           # Start, sign-in/up, claimant/*, adjuster/*
│       ├── components/      # Findings table, approve panel, safety box, reports, ...
│       └── styles.css       # Design tokens and styles
└── docs/screenshots/
```

## Getting started

### Prerequisites

- **Python 3.11** (recommended; newer versions may lack wheels for PaddlePaddle)
- **Node.js 18+** and npm
- Optional: an NVIDIA GPU with CUDA for faster inference (CPU works)
- About 2 GB of disk space for Python dependencies and model weights

### 1. Clone the repository

```bash
git clone https://github.com/Zaiiini/insurance-vehicle-damage-assessment-agent.git
cd insurance-vehicle-damage-assessment-agent
```

### 2. Set up the backend

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env        # then edit .env (see Configuration)
```

> **Model weights** are not stored in this repository. They download automatically from Hugging Face into
> `backend/models/weights/` on the first claim (or at startup with `PRELOAD_MODELS=true`). To use your own models,
> set `DAMAGE_MODEL_URL` / `PARTS_MODEL_URL` or put the `.pt` files in that folder.

### 3. Create the first staff account

```bash
python manage.py create-user --email adjuster@example.com --name "Jane Adjuster" --role adjuster
# you will be asked for a password
```

Alternatively, set `STAFF_SIGNUP_CODE` in `.env` and staff can sign up on the website with that invite code.

### 4. Run everything (three terminals)

```bash
# Terminal 1: API  ->  http://localhost:8000  (interactive docs at /docs)
cd backend && uvicorn main:app --reload --port 8000

# Terminal 2: worker (runs the models and sends emails)
cd backend && python worker.py

# Terminal 3: frontend  ->  http://localhost:5173
cd frontend && npm install && npm run dev
```

Open **http://localhost:5173** (use `localhost`, not `127.0.0.1`, because the session cookie is set for `localhost`).

### Quick demo without models

To try the full flow without a GPU or downloading weights, put this in `backend/.env`:

```ini
MOCK_MODELS=true
EMBEDDED_WORKER=true
```

Then only run the API and the frontend. Every claim gets a fake "front bumper dent" detection.

## Configuration

All settings are read from environment variables or `backend/.env`. See [`backend/.env.example`](backend/.env.example)
for the complete, commented list. The most important ones:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/claims.db` | Database connection (PostgreSQL supported) |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Allowed frontend origins |
| `EMBEDDED_WORKER` | `false` | Run the worker inside the API (development only) |
| `MOCK_MODELS` | `false` | Fake detections instead of real models |
| `PRELOAD_MODELS` | `false` | Download and load models at startup |
| `BATCH_SIZE` | `8` | Photos per YOLO forward pass (lower it if memory runs out) |
| `DAMAGE_CONF` / `PARTS_CONF` | `0.25` / `0.30` | Detection confidence thresholds |
| `STAFF_SIGNUP_CODE` | *(empty)* | Invite code for staff self sign-up; empty disables it |
| `STAFF_EMAIL_DOMAINS` | *(empty)* | Restrict staff accounts to these email domains |
| `COOKIE_SECURE` | `false` | Set to `true` when served over HTTPS |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | *(empty)* | Email delivery; when empty, emails go to `data/outbox/` |
| `COMPANY_NAME`, `CLAIMS_HELPLINE`, `ROADSIDE_HELPLINE`, `HELPLINE_HOURS` | | Contact details printed in the PDFs |
| `EMERGENCY_NUMBER`, `POLICE_NUMBER`, `HIGHWAY_POLICE_NUMBER` | `1122`, `15`, `130` | Emergency numbers (Pakistan defaults; change for your country) |
| `APPEAL_DAYS` | `30` | Days a policyholder has to ask for a review of a rejection |

<details>
<summary><b>Sending real email with Gmail</b></summary>

1. Turn on 2-Step Verification for the Google account.
2. Create an App Password at <https://myaccount.google.com/apppasswords>.
3. In `backend/.env`:

```ini
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=your-16-character-app-password
```

The API logs a warning at startup if SMTP is not configured.
</details>

## Using the app

1. Open the start page and choose **Policyholder** or **Insurance staff**. Each has its own sign-in page and session,
   so one browser can be signed in as both (handy for testing in two tabs).
2. **As a policyholder:** create an account, click **Report damage**, upload photos and submit. Follow the progress
   tracker, check the *Can I drive?* advice, and report anything the AI missed.
3. **As an adjuster:** open the **Review queue**, pick a claim, check the annotated photos, correct the findings,
   handle any policyholder reports, then approve or reject.
4. **Back as the policyholder:** the decision, the final findings with severity, and the PDF report are now
   available, and the decision email has been sent.

### Management commands

```bash
python manage.py create-user --email ... --name ... --role adjuster|claimant
python manage.py list-users
python manage.py set-password --email ...
python manage.py assign-claims --email ...   # give claims with no owner to a policyholder
```

## API overview

Interactive OpenAPI docs are served at **http://localhost:8000/docs**. The complete endpoint reference is in
[`backend/README.md`](backend/README.md).

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/register/staff`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `GET /auth/config` |
| Claims | `POST /claims`, `GET /claims`, `GET /claims/{id}`, `POST /claims/{id}/photos`, `GET /claims/stats` |
| Review | `PATCH /claims/{id}/findings/{fid}`, `POST /claims/{id}/findings`, `POST /claims/{id}/approve`, `POST /claims/{id}/reject`, `POST /claims/{id}/email` |
| Policyholder reports | `POST /claims/{id}/reports`, `POST /claims/{id}/reports/{rid}/review` |
| Documents | `GET /claims/{id}/report`, `GET /claims/{id}/safety` (`?inline=true` to view in the browser) |
| Media | `GET /media/uploads/...`, `GET /media/annotated/...` (owner or adjuster only) |

## Safety rules engine

The *Can I drive my car?* verdict and the *Safety & next steps* PDF are produced by **fixed, versioned rules, not an
LLM**. Every sentence a policyholder reads is in
[`backend/agent/safety_rules.py`](backend/agent/safety_rules.py), so it can be reviewed and approved by the insurer
without touching code.

- Each finding (part, damage, severity) is matched against an ordered rule list. The first match wins.
- The car's overall verdict is the worst across all findings: **stop** > **care** > **ok**.
- Examples: a flat tyre or a shattered windscreen means *do not drive*; a broken headlight means *avoid driving at
  night*; scratches are cosmetic.
- Every PDF includes emergency numbers, warning signs that photos cannot show, what not to do before approval,
  what to keep, next steps for the claim's status, and a clear "photos only, not a mechanical inspection" disclaimer.
- Each PDF prints the rules version it was built with, for traceability.

## Security

- Passwords are hashed with **scrypt**; logins take the same time whether or not the email exists, so accounts cannot be discovered by timing.
- Sessions are random tokens stored **hashed** in the database and sent as **HttpOnly, SameSite=Lax** cookies.
- **Role separation:** policyholders only ever see their own claims (other claims return 404); staff endpoints
  require the adjuster role; each portal only accepts accounts of its role.
- Staff accounts cannot be created freely: invite code (compared in constant time) plus optional email domain
  allow-list, or the `manage.py` CLI.
- Uploaded photos are **not** served as public static files. Every media request is checked against the claim owner.
- Uploads are validated by content (real image decode), type and size.
- Secrets live in `.env`, which is git-ignored.

## Testing

```bash
cd backend
pytest -q tests
```

The test suite runs against a temporary database with `MOCK_MODELS=true`. It covers:
- sign-up, login and separate portals;
- staff invite codes;
- claim creation and isolation between policyholders;
- private media;
- reviewer edits, approval and rejection;
- policyholder damage reports;
- the safety rules and PDF;
- recovery of stale jobs.

Build check for the frontend:

```bash
cd frontend && npm run build
```

## Deploying to production

- Use **PostgreSQL**: `pip install psycopg2-binary` and set
  `DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/claims`.
- Serve over **HTTPS** and set `COOKIE_SECURE=true`. Put the API and the built frontend (`npm run build` → `dist/`)
  behind the same domain or set `CORS_ORIGINS` accordingly.
- Run the API with several Uvicorn workers and run **one or more `worker.py` processes** (GPU machines for
  inference). Keep `EMBEDDED_WORKER=false`.
- Store `data/` (uploads, reports) on persistent storage, or move it to object storage.
- Configure SMTP and the helpline settings.
- Add **Alembic** migrations before schema changes in production (the built-in migration only adds missing columns).

## Limitations and roadmap

- Assessment is based on photos only; hidden mechanical damage cannot be detected (the safety guide says so).
- Accuracy depends on the YOLO models and photo quality; severity is rule-based, not a repair-cost estimate.
- Planned:
  - repair cost estimation per part;
  - duplicate and fraud signals (photo reuse, EXIF checks);
  - Alembic migrations;
  - Docker Compose setup;
  - password reset by email;
  - real-time updates instead of polling.

## Acknowledgements

- [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) for segmentation training and inference.
- Pretrained weights downloaded by default from Hugging Face:
  [damage model](https://huggingface.co/abdullahg7/AUTOPS-yolo_models) and
  [car parts model](https://huggingface.co/shanexf/car-panel-yolo11s-seg-scratch). Please check their licences
  before commercial use.
- [fast-alpr](https://github.com/ankandrew/fast-alpr) for licence plate recognition.
- [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) for VIN text recognition.
- [ReportLab](https://www.reportlab.com/) for PDF generation.

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.
