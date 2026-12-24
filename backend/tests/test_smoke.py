"""End-to-end API tests with mocked models:  pytest -q tests"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["MOCK_MODELS"] = "true"
os.environ["DATA_DIR"] = _tmp
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp) / 'test.db'}"
os.environ["EMBEDDED_WORKER"] = "false"
os.environ["SMTP_HOST"] = ""
os.environ["STAFF_SIGNUP_CODE"] = ""        # ignore the developer's real backend/.env
os.environ["STAFF_EMAIL_DOMAINS"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import itertools  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import jobs  # noqa: E402
from db.session import SessionLocal  # noqa: E402
from main import app  # noqa: E402

_n = itertools.count()
PW = "correct-horse-1"


def _jpg(w=800, h=600, flat=False) -> bytes:
    rng = np.random.default_rng(0)
    img = np.full((h, w, 3), 120, np.uint8) if flat else rng.integers(0, 255, (h, w, 3), dtype=np.uint8)
    return cv2.imencode(".jpg", img)[1].tobytes()


def _photo(name="good.jpg", flat=False):
    return [("files", (name, _jpg(flat=flat), "image/jpeg"))]


def claimant() -> TestClient:
    c = TestClient(app)
    c.__enter__()
    r = c.post("/auth/register", json={"name": "Ali", "email": f"ali{next(_n)}@example.com", "password": PW})
    assert r.status_code == 201, r.text
    return c


def adjuster() -> TestClient:
    email = f"adj{next(_n)}@insurer.com"
    db = SessionLocal()
    auth.create_user(db, email, "Sara Adjuster", PW, "adjuster")
    db.commit()
    db.close()
    c = TestClient(app)
    c.__enter__()
    assert c.post("/auth/login", json={"email": email, "password": PW, "portal": "adjuster"}).status_code == 200
    return c


def _ready_claim(c):
    r = c.post("/claims", files=_photo())
    assert r.status_code == 201, r.text
    jobs.drain()
    return r.json()["id"]


def test_auth():
    with TestClient(app) as c:
        assert c.get("/auth/me").status_code == 401
        assert c.get("/claims").status_code == 401
        assert c.post("/claims", files=_photo()).status_code == 401
        assert c.post("/auth/register", json={"name": "A", "email": "x@example.com", "password": "short"}).status_code == 422
        r = c.post("/auth/register", json={"name": "Bo", "email": "Bo@Example.com", "password": PW})
        assert r.status_code == 201 and r.json()["role"] == "claimant" and r.json()["email"] == "bo@example.com"
        assert c.get("/auth/me").json()["name"] == "Bo"
        assert c.post("/auth/register", json={"name": "Bo", "email": "bo@example.com", "password": PW}).status_code == 409
        assert c.post("/auth/logout").status_code == 204
        assert c.get("/auth/me").status_code == 401
        assert c.post("/auth/login", json={"email": "bo@example.com", "password": "wrong-pass"}).status_code == 401
        assert c.post("/auth/login", json={"email": "nobody@example.com", "password": PW}).status_code == 401
        assert c.post("/auth/login", json={"email": "BO@example.com", "password": PW}).status_code == 200


def test_portals_are_separate():
    """Each role signs in on its own page and keeps its own session, so one browser can hold both."""
    email = f"sara{next(_n)}@insurer.com"
    db = SessionLocal()
    auth.create_user(db, email, "Sara", PW, "adjuster")
    db.commit()
    db.close()
    with TestClient(app) as c:
        # wrong page for the account -> clear message, no session
        r = c.post("/auth/login", json={"email": email, "password": PW, "portal": "claimant"})
        assert r.status_code == 403 and "insurance staff" in r.json()["detail"]
        c.post("/auth/register", json={"name": "Ali", "email": f"p{next(_n)}@example.com", "password": PW})
        r = c.post("/auth/login", json={"email": c.get("/auth/me").json()["email"], "password": PW, "portal": "adjuster"})
        assert r.status_code == 403 and "policyholder" in r.json()["detail"]

        # sign in to both portals in the same "browser"
        assert c.post("/auth/login", json={"email": email, "password": PW, "portal": "adjuster"}).status_code == 200
        staff, holder = {"X-Portal": "adjuster"}, {"X-Portal": "claimant"}
        assert c.get("/auth/me", headers=staff).json()["role"] == "adjuster"
        assert c.get("/auth/me", headers=holder).json()["role"] == "claimant"
        assert c.get("/auth/me?portal=adjuster").json()["role"] == "adjuster"       # <img>/<a> links
        cid = c.post("/claims", files=_photo(), headers=holder).json()["id"]
        jobs.drain()
        assert c.post(f"/claims/{cid}/approve", headers=holder).status_code == 403
        assert c.post(f"/claims/{cid}/approve", headers=staff).status_code == 200
        assert c.get("/auth/me").status_code == 401                                # ambiguous without a portal

        # signing out of one portal keeps the other
        assert c.post("/auth/logout", headers=staff).status_code == 204
        assert c.get("/auth/me", headers=staff).status_code == 401
        assert c.get("/auth/me", headers=holder).status_code == 200
    jobs.drain()                                                                    # the decision email


def test_staff_signup_needs_invite_code(monkeypatch):
    from config import settings

    body = {"name": "New Adjuster", "email": "new.adj@insurer.com", "password": PW, "invite_code": "letmein-2026"}
    with TestClient(app) as c:
        assert c.get("/auth/config").json() == {"claimant_signup": True, "staff_signup": False}
        assert c.post("/auth/register/staff", json=body).status_code == 403          # switched off by default

        monkeypatch.setattr(settings, "STAFF_SIGNUP_CODE", "letmein-2026")
        monkeypatch.setattr(settings, "STAFF_EMAIL_DOMAINS", ["insurer.com"])
        assert c.get("/auth/config").json()["staff_signup"] is True
        r = c.post("/auth/register/staff", json={**body, "invite_code": "guess"})
        assert r.status_code == 403 and "invite code" in r.json()["detail"]
        r = c.post("/auth/register/staff", json={**body, "email": "me@gmail.com"})
        assert r.status_code == 403 and "@insurer.com" in r.json()["detail"]
        r = c.post("/auth/register/staff", json=body)
        assert r.status_code == 201 and r.json()["role"] == "adjuster"
        assert c.get("/auth/me", headers={"X-Portal": "adjuster"}).json()["email"] == "new.adj@insurer.com"
        assert c.get("/claims/stats", headers={"X-Portal": "adjuster"}).status_code == 200
        # the normal sign-up still only makes policyholders
        r = c.post("/auth/register", json={"name": "P", "email": "p.only@insurer.com", "password": PW})
        assert r.json()["role"] == "claimant"


def test_claimant_and_adjuster_flow():
    me, adj = claimant(), adjuster()

    # blurry photo only -> agent asks for photos; claimant sees the request
    r = me.post("/claims", files=_photo("flat.jpg", flat=True))
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert r.json()["status"] == "processing" and r.json()["job_state"] == "queued"
    assert r.json()["claimant_email"].startswith("ali")          # defaults to the account
    assert jobs.drain() == 1
    d = me.get(f"/claims/{cid}").json()
    assert d["status"] == "needs_photos" and d["missing_items"], d

    # claimant adds a good photo -> ready for review; claimant does NOT see the AI draft yet
    assert me.post(f"/claims/{cid}/photos", files=_photo()).status_code == 202
    jobs.drain()
    d = me.get(f"/claims/{cid}").json()
    assert d["status"] == "ready_for_review" and d["report_url"] is None
    # preliminary view: Part / Damage only, no severity or confidence
    assert [(f["part"], f["damage_type"], f["severity"], f["confidence"]) for f in d["findings"]] == \
        [("front_bumper", "dent", "", 0)]
    assert d["overall_confidence"] is None and all(p["annotated_url"] is None for p in d["photos"])
    assert me.get(f"/claims/{cid}/report").status_code == 404
    # ...and cannot add photos during review, nor review
    assert me.post(f"/claims/{cid}/photos", files=_photo()).status_code == 409
    assert me.post(f"/claims/{cid}/approve").status_code == 403
    assert me.get("/claims/stats").status_code == 403

    # adjuster sees everything and decides
    d = adj.get(f"/claims/{cid}").json()
    assert d["finding_count"] == 1 and d["findings"][0]["part"] == "front_bumper" and d["overall_confidence"]
    assert adj.get(d["report_url"]).headers["content-type"] == "application/pdf"
    assert "attachment" in adj.get(d["report_url"]).headers["content-disposition"]
    assert "inline" in adj.get(d["report_url"] + "?inline=true").headers["content-disposition"]
    good = [p for p in d["photos"] if p["quality_ok"]][0]
    assert adj.get(good["annotated_url"]).status_code == 200
    assert adj.post("/claims", files=_photo()).status_code == 403        # adjusters do not file claims
    stats = adj.get("/claims/stats").json()
    assert stats["by_status"]["ready_for_review"] >= 1
    assert any(x["id"] == cid for x in adj.get("/claims?status=ready_for_review").json())
    a = adj.post(f"/claims/{cid}/approve", json={"reviewer_notes": "ok"})
    assert a.status_code == 200 and a.json()["status"] == "approved" and a.json()["decided_by"] == "Sara Adjuster"
    jobs.drain()
    assert adj.get(f"/claims/{cid}").json()["email_status"] == "logged"

    # claimant now sees the reviewed result and can download the final report
    d = me.get(f"/claims/{cid}").json()
    assert d["summary"] and len(d["findings"]) == 1 and d["findings"][0]["original"] is None
    assert d["decided_by"] == "Sara Adjuster" and d["reviewer_notes"] == "ok"
    assert me.get(f"/claims/{cid}/report").status_code == 200
    assert me.get(good["annotated_url"]).status_code == 200
    assert me.post(f"/claims/{cid}/photos", files=_photo()).status_code == 409


def test_claimants_are_isolated():
    a, b = claimant(), claimant()
    cid = _ready_claim(a)
    photo = a.get(f"/claims/{cid}").json()["photos"][0]["url"]
    assert b.get(f"/claims/{cid}").status_code == 404
    assert b.get(f"/claims/{cid}/report").status_code == 404
    assert b.get(photo).status_code == 404
    assert b.post(f"/claims/{cid}/photos", files=_photo()).status_code == 404
    assert all(x["id"] != cid for x in b.get("/claims").json())
    assert any(x["id"] == cid for x in a.get("/claims").json())
    with TestClient(app) as anon:
        assert anon.get(photo).status_code == 401


def test_private_files_not_served():
    adj = adjuster()
    for path in ("/media/claims.db", "/media/test.db", "/media/outbox/x.eml", "/media/reports/x.pdf",
                 "/media/uploads/../test.db", "/media/uploads/" + "a" * 32 + "/..%2Ftest.db"):
        assert adj.get(path).status_code == 404, path


def test_reviewer_edits_and_decisions():
    me, adj = claimant(), adjuster()
    cid = _ready_claim(me)
    d = adj.get(f"/claims/{cid}").json()
    f = d["findings"][0]

    assert me.patch(f"/claims/{cid}/findings/{f['id']}", json={"severity": "severe"}).status_code == 403
    e = adj.patch(f"/claims/{cid}/findings/{f['id']}", json={"severity": "severe", "part": "hood"})
    assert e.status_code == 200, e.text
    fe = e.json()["findings"][0]
    assert fe["severity"] == "severe" and fe["part"] == "hood"
    assert fe["original"] == {"part": "front_bumper", "damage_type": "dent", "severity": f["severity"]}
    assert "Hood (severe)" in e.json()["summary"]

    a = adj.post(f"/claims/{cid}/findings",
                 json={"photo_id": d["photos"][0]["id"], "part": "mirror", "damage_type": "crack", "severity": "minor"})
    assert a.status_code == 201 and a.json()["finding_count"] == 2
    r = adj.patch(f"/claims/{cid}/findings/{f['id']}", json={"rejected": True})
    assert r.json()["finding_count"] == 1 and "Hood" not in r.json()["summary"]
    assert adj.patch(f"/claims/{cid}/findings/{f['id']}", json={"severity": "huge"}).status_code == 422

    assert adj.post(f"/claims/{cid}/reject", json={"reason": ""}).status_code == 422
    rj = adj.post(f"/claims/{cid}/reject", json={"reason": "Damage predates the policy"})
    assert rj.status_code == 200 and rj.json()["status"] == "rejected"
    jobs.drain()
    assert adj.post(f"/claims/{cid}/approve").status_code == 409
    assert adj.post(f"/claims/{cid}/email").status_code == 202
    jobs.drain()
    seen = me.get(f"/claims/{cid}").json()       # claimant: rejected findings hidden, reason shown
    assert seen["status"] == "rejected" and seen["reviewer_notes"] == "Damage predates the policy"
    assert [x["part"] for x in seen["findings"]] == ["mirror"]


def test_validation():
    me = claimant()
    assert me.get("/claims/nope").status_code == 404
    assert me.post("/claims").status_code == 422
    assert me.post("/claims", files=[("files", ("a.txt", b"hello", "text/plain"))]).status_code == 415
    assert me.post("/claims", files=[("files", ("a.jpg", b"not an image", "image/jpeg"))]).status_code == 422
    assert me.post("/claims", files=_photo(), data={"claimant_email": "bad"}).status_code == 422
    assert me.get("/claims").headers["X-Total-Count"] == "0"   # failed creates leave nothing behind


def test_stale_job_recovered():
    from datetime import datetime, timedelta, timezone

    from db.models import Job

    me = claimant()
    jobs.drain()                                             # leftovers from earlier tests
    cid = me.post("/claims", files=_photo()).json()["id"]
    db = SessionLocal()
    job = db.query(Job).filter(Job.claim_id == cid).one()
    job.status, job.attempts = "running", 1                  # pretend a worker took it and died
    job.started_at = datetime.now(timezone.utc) - timedelta(hours=2)
    db.commit()
    db.close()
    assert jobs.drain() == 0                                 # still "running": nobody else takes it
    jobs.recover()
    assert jobs.drain() == 1
    assert me.get(f"/claims/{cid}").json()["status"] == "ready_for_review"


def test_claimant_reports_and_safety_pdf():
    me, adj = claimant(), adjuster()
    cid = _ready_claim(me)
    assert me.get("/meta/labels").status_code == 200

    # preliminary list stays frozen while the adjuster edits
    f = adj.get(f"/claims/{cid}").json()["findings"][0]
    adj.patch(f"/claims/{cid}/findings/{f['id']}", json={"part": "hood", "severity": "severe"})
    d = me.get(f"/claims/{cid}").json()
    assert [(x["part"], x["severity"]) for x in d["findings"]] == [("front_bumper", "")]
    assert d["drive_verdict"] == "stop" and d["safety_url"]          # severe front damage -> do not drive

    # safety PDF: both roles, a real PDF
    for c in (me, adj):
        r = c.get(f"/claims/{cid}/safety?inline=true")
        assert r.status_code == 200 and r.content[:5] == b"%PDF-" and "inline" in r.headers["content-disposition"]

    # policyholder reports missed damage
    bad = [{"part": "unidentified", "damage_type": "dent"}, {"part": "hood", "damage_type": "smashed"},
           {"part": "hood", "damage_type": "dent", "photo_id": "f" * 32}]
    for body in bad:
        assert me.post(f"/claims/{cid}/reports", json=body).status_code == 422
    r1 = me.post(f"/claims/{cid}/reports", json={"part": "headlight", "damage_type": "lamp_broken", "note": "left"})
    assert r1.status_code == 201, r1.text
    assert me.post(f"/claims/{cid}/reports", json={"part": "headlight", "damage_type": "lamp_broken"}).status_code == 409
    r2 = me.post(f"/claims/{cid}/reports", json={"part": "roof", "damage_type": "scratch"}).json()["reports"]
    assert [x["status"] for x in r2] == ["pending", "pending"]
    assert adj.post(f"/claims/{cid}/reports", json={"part": "roof", "damage_type": "dent"}).status_code == 403

    # adjuster must handle reports before approving
    assert adj.post(f"/claims/{cid}/approve").status_code == 409
    rid_a, rid_d = r2[0]["id"], r2[1]["id"]
    assert me.post(f"/claims/{cid}/reports/{rid_a}/review", json={"action": "accept", "severity": "minor"}).status_code == 403
    assert adj.post(f"/claims/{cid}/reports/{rid_a}/review", json={"action": "accept"}).status_code == 422
    acc = adj.post(f"/claims/{cid}/reports/{rid_a}/review", json={"action": "accept", "severity": "moderate"})
    assert acc.status_code == 200, acc.text
    assert any(x["source"] == "claimant" and x["part"] == "headlight" for x in acc.json()["findings"])
    dis = adj.post(f"/claims/{cid}/reports/{rid_d}/review", json={"action": "dismiss", "note": "Old damage"})
    assert dis.status_code == 200
    assert adj.post(f"/claims/{cid}/reports/{rid_d}/review", json={"action": "accept", "severity": "minor"}).status_code == 409

    assert adj.post(f"/claims/{cid}/approve").status_code == 200
    jobs.drain()
    done = me.get(f"/claims/{cid}").json()
    assert {(x["part"], x["severity"]) for x in done["findings"]} == {("hood", "severe"), ("headlight", "moderate")}
    assert {r["status"]: r["decision_note"] for r in done["reports"]} == {"accepted": None, "dismissed": "Old damage"}
    assert me.post(f"/claims/{cid}/reports", json={"part": "roof", "damage_type": "dent"}).status_code == 409
    assert me.get(f"/claims/{cid}/report").status_code == 200

    # email carries both PDFs (no SMTP in tests -> written to the outbox)
    from config import settings
    eml = sorted(settings.OUTBOX_DIR.glob(f"{cid}*.eml"))
    assert eml and b"safety-next-steps" in eml[-1].read_bytes()


def test_safety_rules():
    from types import SimpleNamespace as F

    from agent import safety

    def verdict(*rows):
        return safety.evaluate([F(part=p, damage_type=d, severity=s) for p, d, s in rows]).verdict

    assert verdict() == "ok"
    assert verdict(("door", "tire_flat", "minor")) == "stop"
    assert verdict(("windshield", "glass_shatter", "minor")) == "stop"
    assert verdict(("front-window", "glass_shatter", "severe")) == "care"
    assert verdict(("windshield", "crack", "minor")) == "care"
    assert verdict(("windshield", "crack", "moderate")) == "stop"
    assert verdict(("headlight", "lamp_broken", "minor")) == "care"
    assert verdict(("front_bumper", "dent", "severe")) == "stop"        # mock label with underscore
    assert verdict(("back-bumper", "dent", "severe")) == "care"
    assert verdict(("roof", "scratch", "severe"), ("trunk", "dent", "minor")) == "ok"
    assert verdict(("roof", "scratch", "minor"), ("mirror", "crack", "minor")) == "care"
    a = safety.evaluate([F(part="roof", damage_type="scratch", severity="minor"),
                         F(part="tail-light", damage_type="lamp_broken", severity="minor")])
    assert [i["verdict"] for i in a.items] == ["care", "ok"]              # worst first
    for r in safety.R.RULES:                                            # wording rule: no severity words
        assert not any(w in r["reason"].lower() for w in ("minor", "moderate", "severe"))
