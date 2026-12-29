# Permission Track

**Tagline:** *"Every Permission. Every Approval. Every Record. Verified."*

**Hackathon:** AGENTIX 2K26  
**Domain:** Digital Campus Permission & Approval Management System

---

## 1. Project Overview

**Permission Track** replaces paper permission slips and informal messaging approvals in colleges with an end-to-end, attendance-enforced digital governance platform. Every permission application flows through database-verified Role-Based Access Control (RBAC), a mandatory **75% attendance gatekeeper**, **SHA-256 duplicate document detection**, **AGENTIX** AI assistance, a **configurable multi-level Finite State Machine workflow**, a **rotating 6-digit RFC 6238 HMAC-SHA256 digital pass**, and a **tamper-evident SHA-256 linked audit chain**.

---

## 2. Key Features

- **Role-Isolated Login Portals:** Separate entry points for Students, Faculty / Coordinators, HOD / Administrators, and Campus Guards / Lab Verifiers.
- **Mandatory 75% Attendance Gatekeeper:** Calculated and enforced exclusively by the backend (`(Classes Attended / Total Classes Conducted) × 100`) at submission and before every approval action.
- **No Fake Letters — SHA-256 Document Verification:** Validates PDF/PNG/JPG/JPEG file types, magic bytes, and size; computes SHA-256 hashes to flag reused attachments for human review; extracts PDF text with `pypdf`.
- **AGENTIX AI Assistant:**
  - *Smart-Fill:* Converts natural-language requests into structured form data.
  - *Proof-Consistency Checker:* Compares form inputs against extracted PDF text and emits a review-priority signal (`Low`/`Medium`/`High`, never proven fraud).
  - *Request Summary & Attendance Advisor:* Concise reviewer briefs and attendance recovery calculations with deterministic offline fallback.
- **Configurable Multi-Level Workflow Engine (FSM):** Visual Workflow Builder for Administrators to configure approval stages and reviewer roles per permission category.
- **Rotating 6-Digit Digital Pass:** Approved applications become `APPROVED_LOCKED` and issue a 30-second rotating HMAC-SHA256 TOTP pass verified at `/verify-pass` with anti-replay and rate limiting.
- **Tamper-Evident Audit Chain:** SHA-256 chained logs (`curr_hash = SHA256(prev_hash + app_id + actor_id + action + timestamp)`) with one-click integrity verification.
- **Admin Analytics & Attendance CSV Sync:** Interactive Recharts visualizations and validated CSV bulk attendance imports.

---

## 3. Technology Stack

- **Frontend:** React 18, TypeScript, Tailwind CSS (White & Light Blue SaaS theme), React Router, Axios, Lucide React, Recharts
- **Backend:** Python 3.11, FastAPI, Pydantic, PyMongo, PyJWT, bcrypt, pypdf
- **Database:** MongoDB / MongoDB Atlas
- **AI Integration:** Groq (Llama 3) or Gemini REST API with Pydantic validation and deterministic offline fallback
- **Security:** `hashlib`, `hmac`, SHA-256, RFC 6238 HMAC-SHA256 TOTP, JWT with logout revocation, RBAC

---

## 4. Folder Structure

```text
permission-track/
├── backend/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── auth.py
│   ├── seed.py
│   ├── models/
│   ├── schemas/
│   ├── services/
│   ├── routes/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── context/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── index.css
│   ├── package.json
│   └── .env.example
├── docker-compose.yml
├── .gitignore
└── README.md
```

---

## 5. Database Setup

Permission Track uses MongoDB (local MongoDB 6.0+ or MongoDB Atlas) with 10 primary collections indexed automatically on startup (`database.py`):
- `users`, `attendance_records`, `permission_requests`, `workflows`, `approval_actions`, `uploaded_documents`, `digital_passes`, `audit_logs`, `notifications`, `verification_records`.

Ensure MongoDB is running locally on `mongodb://127.0.0.1:27017` or point `MONGODB_URI` to your MongoDB Atlas connection string.

---

## 6. Environment Variable Configuration

Copy `.env.example` to `.env` in both `backend/` and `frontend/` and replace placeholder secrets before deploying:

- **Backend (`backend/.env`):**
  - `MONGODB_URI`
  - `MONGODB_DB_NAME`
  - `JWT_SECRET_KEY` (use a strong 32+ char secret in production)
  - `TOTP_MASTER_KEY` (use a strong 32+ char secret in production)
  - `AI_PROVIDER` (`auto`, `gemini`, `groq`, or `fallback`)
  - `GEMINI_API_KEY` / `GROQ_API_KEY` (optional; deterministic fallback works offline)
- **Frontend (`frontend/.env`):**
  - `VITE_API_BASE_URL=http://127.0.0.1:8000`

Never commit `.env` files or expose database credentials, JWT secrets, or AI keys in frontend code.

---

## 7. Backend Installation

```bash
cd permission-track/backend
pip install -r requirements.txt
```

---

## 8. Frontend Installation

```bash
cd permission-track/frontend
npm install
```

*(On Windows PowerShell where script execution policy restricts `npm.ps1`, use `npm.cmd install`.)*

---

## 9. How to Run the Project

### Start Backend
```bash
cd permission-track/backend
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### Start Frontend
```bash
cd permission-track/frontend
npm run dev
```

Or run the entire stack with Docker Compose:
```bash
docker compose up --build
```

---

## 10. How to Seed Demo Users

```bash
cd permission-track/backend
python seed.py
```

---

## 11. Demo Login Credentials (Development / Demo Only)

> **Warning:** These credentials are for **development and hackathon demonstration only**. Never deploy these accounts or passwords in production.

| Role | Portal | Email / Identifier | Password | Attendance / Notes |
| --- | --- | --- | --- | --- |
| Student A | Student Portal | `aarav.student@campus.edu` (`CS23B101`) | `Student@123` | **88%** (Eligible) |
| Student B | Student Portal | `rohan.student@campus.edu` (`CS23B102`) | `Student@123` | **68%** (Blocked < 75%) |
| Faculty | Faculty Portal | `priya.faculty@campus.edu` (`EMP-FAC-101`) | `Faculty@123` | Stage 1 Reviewer |
| Coordinator | Faculty Portal | `vikram.coordinator@campus.edu` (`EMP-CRD-102`) | `Faculty@123` | Sports Coordinator |
| HOD | HOD / Admin Portal | `rajesh.hod@campus.edu` (`EMP-HOD-201`) | `Hod@123` | Dept Head & Audit |
| Admin | HOD / Admin Portal | `admin@campus.edu` (`EMP-ADM-001`) | `Admin@123` | Full System Admin |
| Guard / Verifier | Guard Verifier Portal | `guard@campus.edu` (`EMP-GRD-301`) | `Guard@123` | Pass Verification |

---

## 12. AI API Configuration

Permission Track integrates directly with real LLMs (`Groq` or `Gemini`). Set one of these in `backend/.env`:
- **Gemini:** Obtain a key from Google AI Studio (`https://aistudio.google.com/apikey`), set `GEMINI_API_KEY=...` and `AI_PROVIDER=gemini` (or `auto`).
- **Groq:** Obtain a key from Groq Console (`https://console.groq.com/keys`), set `GROQ_API_KEY=...` and `AI_PROVIDER=groq` (or `auto`).

If neither key is configured, AI endpoints return HTTP `503` (`AI_CONFIG_MISSING`) and the UI displays an explicit configuration prompt instead of faking AI results.

---

## 13. Attendance CSV Format

Administrators can import daily attendance via **Admin Dashboard → Attendance CSV & ERP Sync** (`POST /attendance/import`):

```csv
roll_number,present_days,total_days
CS23B101,88,100
CS23B102,75,100
```

- Accepts `roll_number` or `student_id`.
- Validates `0 <= present_days <= total_days` and `total_days > 0`.
- Rejects unknown students, invalid numbers, and duplicate rows in the same CSV batch.

---

## 14. API Documentation

Interactive Swagger UI and OpenAPI schema are available once the backend is running:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

---

## 15. Testing Instructions

Run the complete automated pytest suite (uses an isolated `permission_track_test` MongoDB database):

```bash
cd permission-track/backend
python -m pytest -v
```

Build and type-check the frontend:

```bash
cd permission-track/frontend
npm run build
```

---

## 16. Security Notes

- Passwords hashed with `bcrypt` (`rounds=12`).
- HttpOnly session cookies (`pt_access_token`) with double-submit CSRF protection (`X-CSRF-Token`), JWT revocation on `/auth/logout`, and prior-session invalidation on password reset (`tokens_valid_after`).
- Login and pass verification endpoints enforce sliding-window brute-force rate limiting (5 failures / 60s → HTTP `429`).
- Staff self-registration requires single-use Admin-issued invitation codes (`POST /admin/invitations`); role claims from untrusted clients are rejected.
- TOTP secrets are generated with `pyotp` (`HMAC-SHA256`, 30s period) and encrypted at rest using `TOTP_MASTER_KEY`; QR codes carry short-lived HMAC-signed opaque tokens (`PTQR1.*`) without secrets or raw personal data.
- Camera QR scanning in browsers requires `https://` or `http://localhost` / `http://127.0.0.1` secure contexts; manual QR token entry and 6-digit TOTP entry remain available as reliable checkpoints.
- SHA-256 document hashing detects byte-identical duplicates (not re-photographed or edited copies).
- Audit logs form a **tamper-evident SHA-256 hash chain** (not an immutable ledger if an attacker controls the database server).

---

## 17. Future College ERP Integration

`backend/services/attendance_adapter.py` exposes `BaseAttendanceAdapter` and `ExternalERPAttendanceAdapter`. During the hackathon prototype, simulated records are explicitly labelled `"Simulated ERP Data — API-ready integration."` To connect a live college ERP later, implement `ExternalERPAttendanceAdapter.fetch_student_attendance()` using an authorised institutional service token—never scraping private portals or collecting student ERP passwords.
