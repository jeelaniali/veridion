import importlib.util

import pytest

HAVE_AB = all(importlib.util.find_spec(m) for m in ("app.specimens", "app.simulate", "app.agents.liveness",
                                                    "app.agents.document"))
pytestmark = pytest.mark.skipif(not HAVE_AB, reason="builder A/B modules not present yet")

EXPECT = {"genuine": {"approve"}, "low_light": {"recapture"}, "replay": {"reject", "live_call"},
          "injection_swap": {"reject"}, "tampered_doc": {"live_call", "reject"},
          "ai_generated_doc": {"live_call", "reject"}, "ring_member": {"reject", "live_call"}}


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


def login(client, username, password):
    """Log in, return Bearer headers, and drop the cookie so every call below states its own auth."""
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    token = r.cookies.get("veridion_token")
    client.cookies.clear()
    assert token
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def admin(client):
    import os
    return login(client, os.environ["VERIDION_ADMIN_USER"], os.environ["VERIDION_ADMIN_PASSWORD"])


def new_applicant(client, admin, name="Priya Sharma"):
    r = client.post("/api/admin/applicants", json={"name": name, "phone": "+91 9000000001", "product": "Savings account"},
                    headers=admin)
    assert r.status_code == 200, r.text
    j = r.json()
    return j, login(client, j["username"], j["password"])


def test_health(client):
    j = client.get("/api/health").json()
    assert j["ok"] is True and "llm" in j and "face_model" in j and "ocr" in j


def test_start_challenge(client, admin):
    _, appl = new_applicant(client, admin, "Kavya Rao")
    j = client.post("/api/sessions/start?language=ta", headers=appl).json()
    ch = j["challenge"]
    assert j["session_id"].startswith("A-")
    assert len(ch["flash"]) == 8 and all(200 <= f["ms"] <= 350 for f in ch["flash"])
    assert len(ch["digits"]) == 3 and ch["language"] == "ta" and len(ch["digit_words"]) == 3
    assert ch["head"] in ("left", "right")


def test_scenarios_listed(client, admin):
    names = {s["name"] for s in client.get("/api/scenarios", headers=admin).json()}
    assert names == set(EXPECT)


@pytest.mark.parametrize("name", list(EXPECT))
def test_scenario_recommendation(client, admin, name):
    r = client.post(f"/api/scenarios/{name}/run", headers=admin)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["recommendation"]["decision"] in EXPECT[name], (name, j["recommendation"])
    lo, hi = j["recommendation"]["interval"]
    assert lo <= j["recommendation"]["score"] <= hi
    ids = [s["id"] for s in j["signals"]]
    assert ids == [f"S{i}" for i in range(1, len(ids) + 1)] and len(ids) == 9
    assert j["explanation"]["text"] and j["explanation"]["source"]
    assert len(j["timeline"]) == 13
    if name == "ring_member":
        assert j["cluster"] and j["cluster"]["id"] == "C-7"


def test_queue_decision_report_graph(client, admin):
    q = client.get("/api/queue", headers=admin).json()
    assert 10 <= q["stats"]["pending"] and q["items"] and q["top_cluster"]["id"] == "C-7"
    assert all(i["recommendation"] == "reject"
               for i in client.get("/api/queue?filter=reject", headers=admin).json()["items"])
    sid = q["items"][0]["id"]
    s = client.get(f"/api/sessions/{sid}", headers=admin).json()
    assert s["id"] == sid and s["recommendation"]
    d = client.post(f"/api/sessions/{sid}/decision", json={"decision": "reject", "reviewer": "R. Iyer", "note": "t"},
                    headers=admin).json()
    assert d["status"] == "rejected" and d["decision"]["reviewer"] == "R. Iyer"
    pdf = client.get(f"/api/sessions/{sid}/report.pdf", headers=admin)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    ring = client.post("/api/scenarios/ring_member/run", headers=admin).json()
    g = client.get("/api/graph", headers=admin).json()
    c7 = next(c for c in g["clusters"] if c["id"] == "C-7")
    assert ring["id"] in c7["members"] and c7["size"] >= 12 and c7["opened"] == 3
    assert any(n["id"] == ring["id"] and n["cluster"] == "C-7" for n in g["nodes"])
    assert all(0 <= n["x"] <= 820 and 0 <= n["y"] <= 600 for n in g["nodes"])


def test_samples(client, admin):
    _, appl = new_applicant(client, admin, "Arjun Mehta")
    for h in (admin, appl):  # the applicant flow uses the specimens too
        s = client.get("/api/samples", headers=h).json()
        assert {x["id"] for x in s} >= {"genuine", "tampered"}
        img = client.get("/api/samples/genuine.jpg", headers=h)
        assert img.status_code == 200 and img.content[:2] == b"\xff\xd8"


def live_submission(challenge):
    import base64

    import cv2
    import numpy as np
    img = np.full((240, 320, 3), 120, np.uint8)
    cv2.circle(img, (160, 120), 60, (150, 170, 200), -1)
    url = "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", img)[1].tobytes()).decode()
    sched = [{"t0": i * 300, "t1": i * 300 + 250, "color": f["color"]} for i, f in enumerate(challenge["flash"])]
    return {"applicant": {"name": "Priya Sharma", "dob": "14/03/1992", "aadhaar": "", "pan": "", "phone": "+91 9000000001",
                          "address": "", "product": "Savings account", "language": "en"},
            "behaviour": {"started_at": 0, "submitted_at": 200000, "fields": {}},
            "device": {"track_label": "FaceTime HD Camera", "frame_intervals": [33.0, 34.1, 32.2] * 20,
                       "timezone": "Asia/Kolkata", "fingerprint": "f" * 64, "ip": None},
            "geo": {"lat": 13.0, "lon": 80.2, "accuracy": 30},
            "flash": {"schedule": sched, "samples": [{"t": t, "r": 120, "g": 120, "b": 120} for t in range(0, 2400, 33)]},
            "frames": {"neutral": [url] * 4, "turn": [url] * 3, "speak": [url] * 3},
            "document": {"type": "aadhaar", "image": None, "sample": "genuine"}}


def test_live_submit_with_frames(client, admin):
    """Admin creates a login -> applicant logs in, starts, submits -> admin list shows it submitted."""
    created, appl = new_applicant(client, admin)
    cid = created["case"]["id"]
    assert cid.startswith("K-") and created["username"].startswith("kyc-priya-") and len(created["password"]) == 12
    assert created["case"]["status"] == "invited"

    me = client.get("/api/auth/me", headers=appl).json()
    assert me["role"] == "applicant" and me["case"]["id"] == cid and me["case"]["can_start"]
    start = client.post("/api/sessions/start", headers=appl).json()
    sid = start["session_id"]
    assert client.get("/api/me/case", headers=appl).json()["status"] == "in_progress"

    body = live_submission(start["challenge"])
    r = client.post(f"/api/sessions/{sid}/submit", json=body, headers=appl)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["id"] == sid and out["outcome"] in ("approve", "recapture", "call")
    assert "signals" not in out and "recommendation" not in out  # no risk details for applicants
    mine = client.get("/api/me/case", headers=appl).json()
    assert mine["status"] == "submitted" and mine["title"] and "score" not in str(mine)

    j = client.get(f"/api/sessions/{sid}", headers=admin).json()  # full result is for the bank only
    assert j["frames"]["selfie"].startswith("data:image/jpeg") and j["frames"]["challenge"]
    assert len(j["signals"]) == 9 and not any(s["simulated"] for s in j["signals"] if s["agent"] == "camera")
    assert any(h["item"] == "ID document image" for h in j["evidence_hashes"])
    assert j["applicant"]["aadhaar"].startswith("XXXX")
    assert client.post(f"/api/sessions/{sid}/submit", json=body, headers=appl).status_code == 409

    lst = client.get("/api/admin/applicants", headers=admin).json()
    row = next(c for c in lst["items"] if c["id"] == cid)
    assert row["status"] == "submitted" and row["session_id"] == sid and row["last_login_at"]
    assert row["session"]["recommendation"] == j["recommendation"]["decision"]
    assert row["session"]["score"] == j["recommendation"]["score"]
    assert lst["counts"]["submitted"] >= 1

    # a second start is refused unless the recommendation was re-capture
    rec = j["recommendation"]["decision"]
    assert out["outcome"] == {"approve": "approve", "recapture": "recapture"}.get(rec, "call")
    again = client.post("/api/sessions/start", headers=appl)
    assert again.status_code == (200 if out["outcome"] == "recapture" else 409)


def test_recapture_allows_new_session(client, admin):
    """A re-capture recommendation lets the applicant start again; the case keeps the latest session."""
    from app import db
    created, appl = new_applicant(client, admin, "Lakshmi Pillai")
    cid = created["case"]["id"]
    start = client.post("/api/sessions/start", headers=appl).json()
    assert client.post(f"/api/sessions/{start['session_id']}/submit", json=live_submission(start["challenge"]),
                       headers=appl).status_code == 200
    row = db.get_session(start["session_id"])
    res = row["result"]
    res["recommendation"]["decision"] = "recapture"  # force the route under test
    db.update_session(row["id"], status="pending", result=res)
    mine = client.get("/api/me/case", headers=appl).json()
    assert mine["outcome"] == "recapture" and mine["can_start"]
    again = client.post("/api/sessions/start", headers=appl)
    assert again.status_code == 200
    case = db.get_case(cid)
    assert case["session_id"] == again.json()["session_id"] != start["session_id"] and case["status"] == "in_progress"
    # a reviewer's signed decision overrides: after "reject" the applicant cannot start again
    db.update_case(cid, status="submitted", session_id=row["id"])
    assert client.post(f"/api/sessions/{row['id']}/decision", json={"decision": "reject"}, headers=admin).status_code == 200
    assert client.get("/api/me/case", headers=appl).json()["can_start"] is False
    assert client.post("/api/sessions/start", headers=appl).status_code == 409


def test_applicant_cannot_use_admin_apis(client, admin):
    created, appl = new_applicant(client, admin, "Rahul Verma")
    for method, path in [("get", "/api/queue"), ("get", "/api/admin/applicants"), ("get", "/api/graph"),
                         ("get", "/api/scenarios"), ("post", "/api/scenarios/genuine/run"), ("get", "/api/datasets"),
                         ("get", "/api/sessions/A-0000"), ("post", f"/api/admin/applicants/{created['case']['id']}/reset-password")]:
        assert getattr(client, method)(path, headers=appl).status_code == 403, path
    assert client.post("/api/admin/applicants", json={"name": "X"}, headers=appl).status_code == 403
    # an admin is not an applicant: no session start for staff
    assert client.post("/api/sessions/start", headers=admin).status_code == 403


def test_applicant_cannot_submit_other_session(client, admin):
    _, a1 = new_applicant(client, admin, "Meera Nair")
    _, a2 = new_applicant(client, admin, "Vikram Singh")
    sid = client.post("/api/sessions/start", headers=a1).json()["session_id"]
    assert client.post(f"/api/sessions/{sid}/submit", json={}, headers=a2).status_code == 403


def test_no_token_401(client):
    client.cookies.clear()
    for method, path in [("get", "/api/queue"), ("get", "/api/admin/applicants"), ("get", "/api/auth/me"),
                         ("post", "/api/sessions/start"), ("get", "/api/samples"), ("get", "/api/me/case"),
                         ("get", "/api/sessions/A-0000/report.pdf")]:
        assert getattr(client, method)(path).status_code == 401, path
    assert client.get("/api/queue", headers={"Authorization": "Bearer not-a-real-token"}).status_code == 401
    assert client.get("/api/health").status_code == 200


def test_wrong_password_401(client, admin):
    from app import auth
    created, _ = new_applicant(client, admin, "Anil Kumar")
    r = client.post("/api/auth/login", json={"username": created["username"], "password": "wrong-password"})
    assert r.status_code == 401 and "veridion_token" not in r.cookies
    assert client.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code == 401
    for _ in range(auth.LOGIN_FAIL_LIMIT):
        client.post("/api/auth/login", json={"username": "throttled", "password": "x"})
    assert client.post("/api/auth/login", json={"username": "throttled", "password": "x"}).status_code == 429
    auth.reset_throttle()


def test_reset_password_and_deactivate(client, admin):
    created, appl = new_applicant(client, admin, "Sneha Iyer")
    cid, user = created["case"]["id"], created["username"]
    r = client.post(f"/api/admin/applicants/{cid}/reset-password", headers=admin)
    assert r.status_code == 200 and r.json()["username"] == user
    new_pw = r.json()["password"]
    assert new_pw != created["password"] and len(new_pw) == 12
    assert client.get("/api/auth/me", headers=appl).status_code == 401  # old sessions are signed out
    assert client.post("/api/auth/login", json={"username": user, "password": created["password"]}).status_code == 401
    appl2 = login(client, user, new_pw)
    assert client.get("/api/me/case", headers=appl2).json()["id"] == cid

    assert client.delete(f"/api/admin/applicants/{cid}", headers=admin).status_code == 200
    assert client.get("/api/me/case", headers=appl2).status_code == 401
    assert client.post("/api/auth/login", json={"username": user, "password": new_pw}).status_code == 401
    row = next(c for c in client.get("/api/admin/applicants", headers=admin).json()["items"] if c["id"] == cid)
    assert row["active"] is False
    assert client.post(f"/api/admin/applicants/{cid}/reset-password", headers=admin).status_code == 409
    assert client.post("/api/admin/applicants/K-9999/reset-password", headers=admin).status_code == 404


def test_logout(client, admin):
    _, appl = new_applicant(client, admin, "Deepa Menon")
    assert client.post("/api/auth/logout", headers=appl).status_code == 200
    assert client.get("/api/auth/me", headers=appl).status_code == 401


def test_read_id_prefills_and_masks(client, admin):
    import base64
    from app.specimens import make_specimen, sample_people
    p = sample_people()[1]
    _, app_h = new_applicant(client, admin, name=p["name"])
    img = "data:image/jpeg;base64," + base64.b64encode(make_specimen(p, "genuine")).decode()
    r = client.post("/api/me/read-id", json={"image": img}, headers=app_h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["quality"] == "good" and j["dob"] == p["dob"] and j["aadhaar_valid"] is True
    assert j["aadhaar_last4"] == p["aadhaar"][-4:] and p["aadhaar"] not in r.text   # full number never returned
    assert client.post("/api/me/read-id", json={"image": "nope"}, headers=app_h).status_code == 400
    assert client.post("/api/me/read-id", json={"image": img}).status_code == 401
