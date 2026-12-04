"""SAKI shared workspace API. Serve behind HTTPS for remote use."""

import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from .reader import read_document
from . import literature

app = FastAPI(title="SAKI")
ROOT = Path(__file__).resolve().parents[1]


def db():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)


@app.on_event("startup")
def startup():
    with db() as conn:
        conn.execute(literature.SCHEMA)
        conn.execute(
            """CREATE TABLE IF NOT EXISTS login_code (email text PRIMARY KEY, digest text, issued timestamptz, tries int);
        CREATE TABLE IF NOT EXISTS session_token (digest text PRIMARY KEY, email text, expires timestamptz);
        CREATE TABLE IF NOT EXISTS workspace (id text PRIMARY KEY, owner text, state jsonb, revision bigint);
        CREATE TABLE IF NOT EXISTS member (space text REFERENCES workspace(id), email text, PRIMARY KEY(space,email));
        CREATE TABLE IF NOT EXISTS review_event (seq bigserial PRIMARY KEY, space text REFERENCES workspace(id), actor text, at timestamptz DEFAULT now(), revision bigint, detail jsonb);"""
        )


def hashkey(s):
    return hashlib.sha256(s.encode()).hexdigest()


def emailaddr(value):
    s = str(value).strip().lower()
    if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", s) or len(s) > 254:
        raise HTTPException(422, "Enter a valid email")
    return s


def actor(conn, request):
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    row = conn.execute(
        "SELECT email FROM session_token WHERE digest=%s AND expires>now()",
        [hashkey(token)],
    ).fetchone()
    if not row:
        raise HTTPException(401, "Sign in with email")
    return row[0]


def grant(conn, sid, email, lock=False):
    """Check membership and optionally lock the row for an atomic compare-and-swap save."""
    query = "SELECT owner,state,revision FROM workspace WHERE id=%s AND (owner=%s OR EXISTS(SELECT 1 FROM member WHERE space=%s AND email=%s))"
    row = conn.execute(
        query + (" FOR UPDATE" if lock else ""), [sid, email, sid, email]
    ).fetchone()
    if not row:
        raise HTTPException(404, "Workspace unavailable")
    return row


def event(conn, sid, email, rev, detail):
    conn.execute(
        "INSERT INTO review_event(space,actor,revision,detail) VALUES (%s,%s,%s,%s)",
        [sid, email, rev, Jsonb(detail)],
    )


@app.get("/api/literature/{fmt}")
def literature_for_format(fmt: str):
    if fmt not in literature.FORMATS:
        raise HTTPException(404, "Unknown assay format")
    with db() as conn:
        rows = conn.execute(
            """SELECT provider, checked, refreshed, failed, records
                             FROM literature_snapshot WHERE format=%s ORDER BY provider""",
            [fmt],
        ).fetchall()
    return {
        "sources": [
            {
                "provider": name,
                "checked": at,
                "refreshed": good,
                "failed": failed,
                "records": records,
            }
            for name, at, good, failed, records in rows
        ]
    }


@app.post("/api/login")
def login(body: dict):
    email = emailaddr(body.get("email", ""))
    if not os.getenv("SMTP_HOST") or not os.getenv("LOGIN_SECRET"):
        raise HTTPException(
            503, "Configure email delivery and LOGIN_SECRET on the API host"
        )
    now = datetime.now(timezone.utc)
    code = f"{secrets.randbelow(10**8):08d}"
    digest = hmac.new(
        os.environ["LOGIN_SECRET"].encode(), (email + code).encode(), "sha256"
    ).hexdigest()
    with db() as conn:
        row = conn.execute(
            """INSERT INTO login_code VALUES (%s,%s,%s,0) ON CONFLICT(email) DO UPDATE SET digest=excluded.digest, issued=excluded.issued, tries=0 WHERE login_code.issued < now()-interval '60 seconds' RETURNING email""",
            [email, digest, now],
        ).fetchone()
        if not row:
            raise HTTPException(429, "Wait one minute before requesting another code")
        msg = EmailMessage()
        msg["From"] = os.environ["SMTP_FROM"]
        msg["To"] = email
        msg["Subject"] = "Your SAKI sign-in code"
        msg.set_content(f"Your sign-in code is {code}. It expires in ten minutes.")
        # Local integration tests can use an unauthenticated mail catcher on the private
        # Compose network. Every deployed SMTP connection uses STARTTLS by default.
        with smtplib.SMTP(
            os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=10
        ) as smtp:
            if not (
                os.getenv("SAKI_DEV_MAIL") == "1"
                and os.environ["SMTP_HOST"] == "mailpit"
            ):
                smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(msg)
    return {"sent": True}


@app.post("/api/verify")
def verify(body: dict):
    email = emailaddr(body.get("email", ""))
    code = str(body.get("code", ""))
    secret = os.environ.get("LOGIN_SECRET")
    if not secret:
        raise HTTPException(503, "Email login is unconfigured")
    digest = hmac.new(secret.encode(), (email + code).encode(), "sha256").hexdigest()
    with db() as conn:
        row = conn.execute(
            "UPDATE login_code SET tries=tries+1 WHERE email=%s AND tries<5 AND issued>now()-interval '10 minutes' RETURNING digest",
            [email],
        ).fetchone()
        ok = bool(row and hmac.compare_digest(digest, row[0]))
        if ok:
            conn.execute("DELETE FROM login_code WHERE email=%s", [email])
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO session_token VALUES (%s,%s,%s)",
                [hashkey(token), email, datetime.now(timezone.utc) + timedelta(days=7)],
            )
    if not ok:
        raise HTTPException(401, "Invalid or expired code")
    return {"token": token, "email": email}


@app.get("/api/spaces")
def spaces(request: Request):
    with db() as conn:
        email = actor(conn, request)
        rows = conn.execute(
            "SELECT id,owner FROM workspace WHERE owner=%s OR id IN (SELECT space FROM member WHERE email=%s)",
            [email, email],
        ).fetchall()
        return {"email": email, "spaces": [{"id": r[0], "owner": r[1]} for r in rows]}


def valid(state):
    if len(json.dumps(state)) > 7_000_000 or not isinstance(
        state.get("branches", {}).get("main"), dict
    ):
        raise HTTPException(422, "Invalid workspace")
    for key, b in state["branches"].items():
        if key in {"__proto__", "constructor", "prototype"} or not re.fullmatch(
            r"[\w -]{1,45}", key
        ):
            raise HTTPException(422, "Invalid branch name")
        if not isinstance(b.get("draft"), dict) or b.get("head") not in state.get(
            "commits", {}
        ):
            raise HTTPException(422, "Unknown revision")


@app.post("/api/spaces")
def create(request: Request, body: dict):
    state = body["state"]
    valid(state)
    sid = secrets.token_urlsafe(12)
    with db() as conn:
        email = actor(conn, request)
        conn.execute(
            "INSERT INTO workspace VALUES (%s,%s,%s,1)", [sid, email, Jsonb(state)]
        )
        event(conn, sid, email, 1, {"reason": "Created shared workspace"})
    return {"id": sid, "revision": 1, "owner": email, "state": state}


@app.get("/api/spaces/{sid}")
def load(sid: str, request: Request):
    with db() as conn:
        owner, state, rev = grant(conn, sid, actor(conn, request))
        return {"id": sid, "revision": rev, "owner": owner, "state": state}


def differences(a, b, path=""):
    if a == b:
        return []
    if isinstance(a, dict) and isinstance(b, dict):
        return [
            d
            for key in sorted(a.keys() | b.keys())
            for d in differences(a.get(key), b.get(key), path + "/" + key)
        ]
    return [{"field": path, "before": a, "after": b}]


@app.put("/api/spaces/{sid}")
def save(sid: str, request: Request, body: dict):
    new = body["state"]
    valid(new)
    with db() as conn:
        email = actor(conn, request)
        owner, old, rev = grant(conn, sid, email, True)
        # Compare the client's base revision while holding the row lock. A stale save
        # never replaces a teammate's draft; both clients can still inspect their own work.
        if rev != body.get("revision"):
            raise HTTPException(
                409,
                "A newer revision exists. Keep your draft and reconcile before saving.",
            )
        if any(new["commits"].get(k) != v for k, v in old["commits"].items()):
            raise HTTPException(409, "Committed revisions are immutable")
        log = new.get("audit", [])
        prior = old.get("audit", [])
        if log[: len(prior)] != prior:
            raise HTTPException(409, "Existing audit events are immutable")
        # Membership grants read access. A collaborator can only edit their own variant.
        # Only the owner may publish a variant, change the shared template or replace main.
        if email != owner:
            for k in new["branches"].keys() | old["branches"].keys():
                before = old["branches"].get(k, {})
                after = new["branches"].get(k, {})
                if before == after:
                    continue
                if (
                    k == "main"
                    or (before and before.get("author") != email)
                    or after.get("author") != email
                    or before.get("approved") != after.get("approved")
                ):
                    raise HTTPException(403, "Owner review required")
            if old.get("template") != new.get("template"):
                raise HTTPException(
                    403, "Only the owner can change the shared template"
                )
        event(
            conn,
            sid,
            email,
            rev + 1,
            {
                "events": log[len(prior) :],
                "changes": differences(old["branches"], new["branches"]),
                "reason": body.get("reason", "Workspace edits"),
            },
        )
        conn.execute(
            "UPDATE workspace SET state=%s,revision=revision+1 WHERE id=%s",
            [Jsonb(new), sid],
        )
    return {"revision": rev + 1}


@app.post("/api/spaces/{sid}/members")
def member(sid: str, request: Request, body: dict):
    with db() as conn:
        email = actor(conn, request)
        owner, _, rev = grant(conn, sid, email, True)
        if email != owner:
            raise HTTPException(403, "Owner required")
        who = emailaddr(body["email"])
        conn.execute(
            "INSERT INTO member VALUES (%s,%s) ON CONFLICT DO NOTHING", [sid, who]
        )
        event(
            conn,
            sid,
            email,
            rev,
            {"reason": "Granted collaborator access", "member": who},
        )
    return {"added": True}


@app.get("/api/spaces/{sid}/audit")
def audit(sid: str, request: Request):
    with db() as conn:
        email = actor(conn, request)
        grant(conn, sid, email)
        return [
            {"seq": s, "actor": a, "at": t, "revision": r, "detail": d}
            for s, a, t, r, d in conn.execute(
                "SELECT seq,actor,at,revision,detail FROM review_event WHERE space=%s ORDER BY seq",
                [sid],
            )
        ]


@app.post("/api/import")
async def document(request: Request, name: str):
    # A loopback-bound development/Codespaces instance can offer transient file conversion.
    # Shared workspace reads and writes always require verified membership.
    if os.environ.get("SAKI_LOCAL_IMPORT") != "1":
        with db() as conn:
            actor(conn, request)
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 4 * 1024 * 1024:
            raise HTTPException(413, "Maximum upload is 4 MB")
    try:
        return {"parts": read_document(name, bytes(data))}
    except Exception as exc:
        raise HTTPException(
            422, "Document could not be read: " + str(exc)[:160]
        ) from exc


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="workspace")
