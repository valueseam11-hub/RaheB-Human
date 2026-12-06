"""RaheB Human web/API application. Development reference; not production-hardened."""
from __future__ import annotations
import base64,hashlib,hmac,ipaddress,json,os,secrets,sqlite3,ssl,smtplib
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from email.message import EmailMessage
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pathlib import Path
from typing import Any
from uuid import uuid4
from fastapi import Depends,FastAPI,HTTPException,Request,Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field

APP_ROOT=Path(__file__).resolve().parents[2]
WEB_ROOT=APP_ROOT/"web"
DB_PATH=Path(os.environ.get("RAHEB_DB_PATH",APP_ROOT/"var"/"raheb-dev.sqlite3"))
DATABASE_URL=os.environ.get("DATABASE_URL","").strip() or None
RUNTIME_DATABASE_URL=os.environ.get("RAHEB_RUNTIME_DATABASE_URL","").strip() or None
SESSION_COOKIE="raheb_session"
SESSION_TTL=timedelta(hours=12)
COOKIE_SECURE=os.environ.get("RAHEB_COOKIE_SECURE","0")=="1"
AGREEMENT_PATH=Path(os.environ.get("RAHEB_AGREEMENT_PATH",APP_ROOT/"legal"/"service-agreement.md"))
PRIVACY_PATH=Path(os.environ.get("RAHEB_PRIVACY_PATH",APP_ROOT/"legal"/"privacy-notice.md"))
SESSION_PEPPER=os.environ.get("RAHEB_SESSION_PEPPER","development-only-change-before-deployment")
ACCOUNT_TOKEN_PEPPER=os.environ.get("RAHEB_ACCOUNT_TOKEN_PEPPER","")
RAHEB_ENV=os.environ.get("RAHEB_ENV",os.environ.get("RAILWAY_ENVIRONMENT_NAME","development")).strip().lower()
PRODUCTION_CONFIGURED=(
    SESSION_PEPPER!="development-only-change-before-deployment"
    and len(SESSION_PEPPER)>=32
    and bool(DATABASE_URL)
    and bool(RUNTIME_DATABASE_URL)
    and COOKIE_SECURE
)
app=FastAPI(title="RaheB Human API",version="0.1.0",description="Human-owned professional representative application API. No external agent actions are enabled.",docs_url="/api/docs",redoc_url=None)

@app.middleware("http")
async def security_headers_and_origin_guard(request:Request,call_next):
    if request.method in {"POST","PUT","PATCH","DELETE"}:
        origin=request.headers.get("origin")
        fetch_site=request.headers.get("sec-fetch-site")
        if fetch_site=="cross-site":
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail":"Cross-site state-changing requests are not accepted."},status_code=403)
        if origin:
            from urllib.parse import urlsplit
            # Railway terminates public TLS before forwarding traffic to the
            # container. request.base_url can therefore report http internally
            # while the browser correctly sends an https Origin. Validate the
            # browser-supplied authority against the incoming Host header rather
            # than comparing schemes across the proxy boundary.
            try:
                parsed=urlsplit(origin)
                request_host=request.headers.get("host","").strip()
                valid_origin=(
                    parsed.scheme in {"http","https"}
                    and bool(parsed.netloc)
                    and not parsed.username
                    and not parsed.password
                    and parsed.path==""
                    and not parsed.query
                    and not parsed.fragment
                    and bool(request_host)
                    and parsed.netloc.casefold()==request_host.casefold()
                )
            except ValueError:
                valid_origin=False
            if not valid_origin:
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail":"Cross-origin state-changing requests are not accepted."},status_code=403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    response.headers["X-Permitted-Cross-Domain-Policies"]="none"
    response.headers["Cross-Origin-Opener-Policy"]="same-origin"
    if RAHEB_ENV=="production":
        response.headers["Strict-Transport-Security"]="max-age=31536000"
    if request.url.path=="/app" or request.url.path.startswith("/api/"):
        # Workspace and API responses can contain owner-scoped records. Never let
        # browsers or intermediary caches retain them beyond the active session.
        response.headers["Cache-Control"]="private, no-store, max-age=0"
        response.headers["Pragma"]="no-cache"
        response.headers["Expires"]="0"
    return response

class PostgresCompatConnection:
    """Translate the application's SQLite-style placeholders for psycopg."""
    def __init__(self, connection):
        self.connection = connection

    @staticmethod
    def _sql(statement: str) -> str:
        statement = statement.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
        return statement.replace("?", "%s")

    def execute(self, statement: str, parameters=()):
        return self.connection.execute(self._sql(statement), parameters)

    def executescript(self, script: str):
        # PostgreSQL migrations may contain procedural blocks (DO $ ... $)
        # with internal semicolons. Send the entire migration as one simple-query
        # batch; never split SQL text on semicolons.
        if self.connection.__class__.__module__.startswith("psycopg"):
            # Keep the baseline schema portable while translating SQLite's
            # AUTOINCREMENT primary key to PostgreSQL's native identity sequence.
            postgres_script=script.replace(
                "INTEGER PRIMARY KEY AUTOINCREMENT",
                "BIGSERIAL PRIMARY KEY",
            )
            self.connection.execute(postgres_script, prepare=False)
            return
        # SQLite migration files use one semicolon-terminated statement per line.
        clean="\n".join(line for line in script.splitlines() if not line.lstrip().startswith("--"))
        for statement in clean.split(";"):
            if statement.strip():
                self.execute(statement)


@contextmanager
def db(owner_id: str | None = None, *, migration: bool = False):
    # All application traffic uses the restricted runtime identity. Only the
    # explicit migration entry point may use DATABASE_URL (schema owner).
    dsn_value=DATABASE_URL if migration else (RUNTIME_DATABASE_URL or DATABASE_URL)
    if not migration and RAHEB_ENV=="production" and not RUNTIME_DATABASE_URL:
        raise RuntimeError("Production requires RAHEB_RUNTIME_DATABASE_URL for all application database access.")
    if dsn_value:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("DATABASE_URL is configured but psycopg is not installed.") from exc
        dsn = dsn_value
        if dsn.startswith("postgres://"):
            dsn = "postgresql://" + dsn[len("postgres://"):]
        with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=10) as raw:
            if owner_id is not None:
                # Transaction-local context cannot leak through pooled/reused connections.
                raw.execute("SELECT set_config('raheb.owner_id', %s, true)", (owner_id,))
            yield PostgresCompatConnection(raw)
        return

    DB_PATH.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(DB_PATH,timeout=10,isolation_level="DEFERRED");con.row_factory=sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON");con.execute("PRAGMA journal_mode=WAL")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally: con.close()

def utcnow(): return datetime.now(timezone.utc)
def iso_now(): return utcnow().isoformat()
def digest(value:str)->str: return hashlib.sha256(value.encode()).hexdigest()

def session_token_digest(token: str) -> str:
    """Return a keyed digest so a database-only disclosure does not expose reusable session tokens."""
    return hmac.new(SESSION_PEPPER.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()

def init_db():
    """Explicit schema migration entry point; never called automatically in production."""
    from .migrations import apply_migrations
    return apply_migrations()


def audit(con,owner_id,event,subject,payload):
    # Serialize per-owner appends in PostgreSQL. Without a transaction-scoped
    # lock, concurrent writers can read the same previous digest and fork the
    # supposedly linear evidence chain.
    if isinstance(con,PostgresCompatConnection):
        con.execute("SELECT pg_advisory_xact_lock(hashtextextended(?, 0))",(owner_id,))
    row=con.execute("SELECT record_digest FROM evidence WHERE owner_id=? ORDER BY seq DESC LIMIT 1",(owner_id,)).fetchone()
    previous=row["record_digest"] if row else "GENESIS";occurred=iso_now()
    body={"owner_id":owner_id,"event_type":event,"subject_id":subject,"payload":payload,"occurred_at":occurred,"previous_digest":previous}
    record_digest=digest(json.dumps(body,sort_keys=True,separators=(",",":")))
    con.execute("INSERT INTO evidence(owner_id,event_type,subject_id,payload_json,occurred_at,previous_digest,record_digest) VALUES(?,?,?,?,?,?,?)",
                (owner_id,event,subject,json.dumps(payload,sort_keys=True),occurred,previous,record_digest))

def verify_evidence(con,owner_id):
    previous="GENESIS"
    for row in con.execute("SELECT * FROM evidence WHERE owner_id=? ORDER BY seq",(owner_id,)).fetchall():
        body={"owner_id":row["owner_id"],"event_type":row["event_type"],"subject_id":row["subject_id"],"payload":json.loads(row["payload_json"]),"occurred_at":row["occurred_at"],"previous_digest":row["previous_digest"]}
        expected=digest(json.dumps(body,sort_keys=True,separators=(",",":")))
        if row["previous_digest"]!=previous or not hmac.compare_digest(expected,row["record_digest"]): return False
        previous=row["record_digest"]
    return True

def password_hash(password,salt=None):
    """Use Argon2id when installed; retain PBKDF2 verification for legacy hashes."""
    salt=salt or secrets.token_bytes(16)
    try:
        from argon2 import PasswordHasher
        from argon2.low_level import Type
        hasher=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2,hash_len=32,salt_len=16)
        return hasher.hash(password)
    except ImportError:
        derived=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,600000)
        return "pbkdf2_sha256$600000$" + salt.hex() + "$" + derived.hex()

def password_matches(password,stored):
    try:
        if stored.startswith("$argon2"):
            from argon2 import PasswordHasher
            from argon2.exceptions import VerifyMismatchError, VerificationError
            try:
                PasswordHasher().verify(stored,password)
                return True
            except (VerifyMismatchError,VerificationError):
                return False
        algorithm,rounds,salt_hex,expected=stored.split("$")
        if algorithm!="pbkdf2_sha256" or int(rounds) not in {310000,600000}:return False
        actual=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt_hex),int(rounds)).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError,ImportError):return False

def legal_status():
    agreement=AGREEMENT_PATH.is_file();privacy=PRIVACY_PATH.is_file()
    return {"published":agreement and privacy,"agreement_available":agreement,"privacy_notice_available":privacy,"account_creation_enabled":False,"reason":"The approved service agreement and privacy notice have not been supplied and published."}

def session_user(request:Request):
    token=request.cookies.get(SESSION_COOKIE)
    if not token:raise HTTPException(status_code=401,detail="Authentication required")
    with db() as con:
        row=con.execute("SELECT u.id,u.email,s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND u.disabled=0",(session_token_digest(token),)).fetchone()
    if not row or datetime.fromisoformat(row["expires_at"])<=utcnow():raise HTTPException(status_code=401,detail="Session expired or invalid")
    return {"id":row["id"],"email":row["email"]}

class RegisterIn(BaseModel):
    email:str=Field(min_length=5,max_length=254)
    password:str=Field(min_length=12,max_length=128)
class LoginIn(BaseModel):
    email:str
    password:str
class PasswordResetRequestIn(BaseModel):
    email:str=Field(min_length=5,max_length=254)
class PasswordResetCompleteIn(BaseModel):
    token:str=Field(min_length=20,max_length=256)
    password:str=Field(min_length=12,max_length=128)
class RepresentativeIn(BaseModel):
    label:str=Field(min_length=2,max_length=80)
    profession:str=Field(min_length=2,max_length=100)
class KnowledgeIn(BaseModel):
    representative_id:str
    fixture_id:str|None=Field(default=None,pattern="^(month_end|reporting|controls)$")
    title:str|None=Field(default=None,min_length=3,max_length=120)
    content:str|None=Field(default=None,min_length=20,max_length=10000)
class TaskIn(BaseModel):
    representative_id:str
    task_type:str=Field(pattern="^(reconciliation_checklist|management_report_outline|control_summary)$")
    request_text:str=Field(min_length=4,max_length=2000)
class ReviewIn(BaseModel):
    decision:str=Field(pattern="^(approve_draft|reject_draft)$")
    note:str=Field(default="",max_length=1000)

@app.on_event("startup")
def startup():
    if RAHEB_ENV=="production":
        if not DATABASE_URL:
            raise RuntimeError("Production requires DATABASE_URL for migration/readiness; SQLite is not accepted.")
        if not RUNTIME_DATABASE_URL:
            raise RuntimeError("Production requires RAHEB_RUNTIME_DATABASE_URL for restricted tenant access.")
        if not COOKIE_SECURE:
            raise RuntimeError("Production requires RAHEB_COOKIE_SECURE=1 behind HTTPS.")
        if SESSION_PEPPER=="development-only-change-before-deployment" or len(SESSION_PEPPER)<32:
            raise RuntimeError("Production requires a high-entropy RAHEB_SESSION_PEPPER of at least 32 characters.")
        if os.environ.get("RAHEB_TRUST_PROXY_HEADERS")=="1" and not os.environ.get("RAHEB_TRUSTED_PROXY_CIDRS"):
            raise RuntimeError("Proxy headers cannot be trusted without an explicit trusted-proxy allowlist.")
    if DATABASE_URL:
        from .migrations import assert_schema_current
        assert_schema_current()
    else:
        init_db()

@app.get("/api/health")
def health():
    with db() as con:
        con.execute("SELECT 1")
    return {"status":"ok","service":"raheb-human-api","version":"0.2.0","mode":"configured-reference" if PRODUCTION_CONFIGURED else "development-reference","database_backend":"postgresql" if DATABASE_URL else "sqlite","external_actions_enabled":False}
@app.get("/api/public-config")
def public_config():return {"product":"RaheB Human","ai_disclosure":"This is an AI representative, not the human owner.","legal":legal_status(),"account_creation_enabled":False,"personal_data_upload_enabled":False,"external_actions_enabled":False}
@app.get("/api/legal-status")
def get_legal_status():return legal_status()
@app.post("/api/auth/register",status_code=403)
def register(_:RegisterIn):raise HTTPException(status_code=403,detail="Account creation is disabled until the approved service agreement and privacy notice are published and reviewed.")
AUTH_WINDOW=timedelta(minutes=15)
AUTH_MAX_ATTEMPTS=8
DEMO_SESSION_MAX_ATTEMPTS=5

def _auth_bucket_keys(email:str,request:Request)->list[str]:
    client_ip=request.client.host if request.client else "unknown"
    # Forwarded addresses are trusted only when the immediate peer is in the
    # operator-supplied proxy allowlist. Never trust arbitrary X-Forwarded-For.
    forwarded=request.headers.get("x-forwarded-for","").split(",",1)[0].strip()
    trusted=False
    if forwarded and os.environ.get("RAHEB_TRUST_PROXY_HEADERS")=="1":
        try:
            peer=ipaddress.ip_address(client_ip)
            networks=[ipaddress.ip_network(v.strip(),strict=False) for v in os.environ.get("RAHEB_TRUSTED_PROXY_CIDRS","").split(",") if v.strip()]
            trusted=any(peer in network for network in networks)
            if trusted:
                client_ip=str(ipaddress.ip_address(forwarded))
        except ValueError:
            trusted=False
    values=[f"account|{email.strip().lower()}|{client_ip}",f"network|{client_ip}"]
    return [hmac.new(SESSION_PEPPER.encode(),v.encode(),hashlib.sha256).hexdigest() for v in values]

def _reserve_auth_attempts(con,bucket_keys:list[str],max_attempts:int=AUTH_MAX_ATTEMPTS)->bool:
    """Atomically reserve an attempt in each bucket; return whether any is over limit."""
    now=iso_now()
    cutoff=(utcnow()-AUTH_WINDOW).isoformat()
    blocked=False
    for bucket_key in bucket_keys:
        row=con.execute("""INSERT INTO auth_rate_limits(bucket_key,window_started_at,attempts) VALUES(?,?,1)
                           ON CONFLICT(bucket_key) DO UPDATE SET
                           window_started_at=CASE WHEN auth_rate_limits.window_started_at < ? THEN excluded.window_started_at ELSE auth_rate_limits.window_started_at END,
                           attempts=CASE WHEN auth_rate_limits.window_started_at < ? THEN 1 ELSE auth_rate_limits.attempts+1 END
                           RETURNING attempts""",
                        (bucket_key,now,cutoff,cutoff)).fetchone()
        if int(row["attempts"])>max_attempts:
            blocked=True
    return blocked

@app.post("/api/auth/login")
def login(body:LoginIn,request:Request,response:Response):
    email=body.email.strip().lower()
    buckets=_auth_bucket_keys(email,request)
    failure=False
    blocked=False
    authenticated_user=None
    expires=None
    token=None
    with db() as con:
        blocked=_reserve_auth_attempts(con,buckets)
        if not blocked:
            row=con.execute("SELECT * FROM users WHERE email=? AND disabled=0",(email,)).fetchone()
            if not row or not password_matches(body.password,row["password_hash"]):
                failure=True
            else:
                # Upgrade legacy PBKDF2 hashes to Argon2id after successful authentication.
                if not row["password_hash"].startswith("$argon2"):
                    con.execute("UPDATE users SET password_hash=? WHERE id=?",(password_hash(body.password),row["id"]))
                con.execute("DELETE FROM auth_rate_limits WHERE bucket_key IN (?,?)",tuple(buckets))
                token=secrets.token_urlsafe(48);expires=utcnow()+SESSION_TTL
                con.execute("DELETE FROM sessions WHERE expires_at<=?",(iso_now(),))
                con.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",(session_token_digest(token),row["id"],expires.isoformat(),iso_now()))
                authenticated_user={"id":row["id"],"email":row["email"]}
        # Bound storage growth from abandoned login attempts.
        con.execute("DELETE FROM auth_rate_limits WHERE window_started_at<?",((utcnow()-timedelta(days=1)).isoformat(),))
    # These responses occur after transaction commit so abuse counters persist.
    if blocked:
        raise HTTPException(status_code=429,detail="Too many sign-in attempts. Try again later.")
    if failure:
        raise HTTPException(status_code=401,detail="Email or password is incorrect")
    response.set_cookie(SESSION_COOKIE,token,httponly=True,secure=COOKIE_SECURE,samesite="strict",max_age=int(SESSION_TTL.total_seconds()),path="/")
    return {"authenticated":True,"user":authenticated_user,"expires_at":expires.isoformat()}

PASSWORD_RESET_RESPONSE={"message":"If an eligible account exists, password-reset instructions will be sent."}

def _send_password_reset_email(recipient: str, raw_token: str) -> None:
    """Deliver a reset link only through explicitly configured authenticated STARTTLS SMTP."""
    host=os.environ.get("RAHEB_SMTP_HOST","").strip()
    port_text=os.environ.get("RAHEB_SMTP_PORT","587").strip()
    username=os.environ.get("RAHEB_SMTP_USERNAME","")
    password=os.environ.get("RAHEB_SMTP_PASSWORD","")
    sender=os.environ.get("RAHEB_EMAIL_FROM","").strip()
    base=os.environ.get("RAHEB_PASSWORD_RESET_URL","").strip()
    if not all((host,username,password,sender,base)):
        raise RuntimeError("Password-reset email delivery is not configured.")
    from urllib.parse import urlsplit, urlencode
    parsed=urlsplit(base)
    if parsed.scheme!="https" or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise RuntimeError("Password reset URL must be a fixed HTTPS origin/path without credentials, query or fragment.")
    try:
        port=int(port_text)
    except ValueError as exc:
        raise RuntimeError("Invalid SMTP port.") from exc
    if not 1<=port<=65535:
        raise RuntimeError("Invalid SMTP port.")
    link=base+("&" if "?" in base else "?")+urlencode({"token":raw_token})
    message=EmailMessage()
    message["Subject"]="Reset your RaheB Human password"
    message["From"]=sender
    message["To"]=recipient
    message.set_content("A password reset was requested for your RaheB Human account. Use this one-time link within 30 minutes:\n\n"+link+"\n\nIf you did not request this, ignore this message.")
    with smtplib.SMTP(host,port,timeout=10) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(username,password)
        smtp.send_message(message)

def _mail_encryption_key() -> bytes:
    encoded=os.environ.get('RAHEB_MAIL_ENCRYPTION_KEY','')
    try:
        key=base64.urlsafe_b64decode(encoded.encode('ascii'))
    except Exception as exc:
        raise RuntimeError('Mail encryption key must be URL-safe base64 for 32 random bytes.') from exc
    if len(key)!=32:
        raise RuntimeError('Mail encryption key must decode to exactly 32 bytes.')
    return key

def _queue_password_reset_email(con,recipient: str,raw_token: str,token_digest: str) -> None:
    from uuid import uuid4
    outbox_id=str(uuid4())
    nonce=secrets.token_bytes(12)
    encrypted=AESGCM(_mail_encryption_key()).encrypt(nonce,raw_token.encode('utf-8'),outbox_id.encode('utf-8'))
    payload=base64.urlsafe_b64encode(nonce+encrypted).decode('ascii')
    now=iso_now()
    con.execute('INSERT INTO account_email_outbox(id,recipient,encrypted_payload,token_digest,purpose,created_at,available_at) VALUES(?,?,?,?,?,?,?)',
                (outbox_id,recipient,payload,token_digest,'password_reset',now,now))

@app.post('/api/auth/password-reset/request',status_code=202)
def request_password_reset(body:PasswordResetRequestIn,request:Request):
    email=body.email.strip().lower()
    buckets=_auth_bucket_keys('password-reset:'+email,request)
    try:
        _mail_encryption_key()
        mail_encryption_ready=True
    except Exception:
        mail_encryption_ready=False
    with db() as con:
        blocked=_reserve_auth_attempts(con,buckets)
        if not blocked:
            row=con.execute('SELECT id,email FROM users WHERE email=? AND disabled=0 AND id NOT LIKE ?', (email,'demo-%')).fetchone()
            configured=len(ACCOUNT_TOKEN_PEPPER)>=32 and mail_encryption_ready and all(os.environ.get(k) for k in ('RAHEB_SMTP_HOST','RAHEB_SMTP_USERNAME','RAHEB_SMTP_PASSWORD','RAHEB_EMAIL_FROM','RAHEB_PASSWORD_RESET_URL'))
            if row and configured:
                from .account_tokens import create_account_token
                raw_token,token_digest,expires=create_account_token('password_reset',ACCOUNT_TOKEN_PEPPER)
                now=iso_now()
                con.execute('UPDATE account_action_tokens SET invalidated_at=? WHERE user_id=? AND purpose=? AND consumed_at IS NULL AND invalidated_at IS NULL',(now,row['id'],'password_reset'))
                con.execute("UPDATE account_email_outbox SET failed_at=?,recipient='',encrypted_payload='',locked_until=NULL,lock_token=NULL,last_error='superseded' WHERE token_digest IN (SELECT token_digest FROM account_action_tokens WHERE user_id=? AND purpose='password_reset' AND invalidated_at=?) AND sent_at IS NULL AND failed_at IS NULL",(now,row['id'],now))
                con.execute('INSERT INTO account_action_tokens(token_digest,user_id,purpose,expires_at,created_at) VALUES(?,?,?,?,?)',(token_digest,row['id'],'password_reset',expires.isoformat(),now))
                _queue_password_reset_email(con,row['email'],raw_token,token_digest)
        con.execute('DELETE FROM auth_rate_limits WHERE window_started_at<?',((utcnow()-timedelta(days=1)).isoformat(),))
    return PASSWORD_RESET_RESPONSE
@app.post("/api/auth/password-reset/complete")
def complete_password_reset(body:PasswordResetCompleteIn,response:Response):
    if len(ACCOUNT_TOKEN_PEPPER)<32:
        raise HTTPException(status_code=503,detail="Password recovery is not configured.")
    from .account_tokens import consume_account_token
    with db() as con:
        user_id=consume_account_token(con,body.token,"password_reset",ACCOUNT_TOKEN_PEPPER)
        if not user_id:
            raise HTTPException(status_code=400,detail="The password-reset link is invalid or expired.")
        row=con.execute("SELECT id,disabled FROM users WHERE id=?",(user_id,)).fetchone()
        if not row or row["disabled"]:
            raise HTTPException(status_code=400,detail="The password-reset link is invalid or expired.")
        con.execute("UPDATE users SET password_hash=? WHERE id=?",(password_hash(body.password),user_id))
        con.execute("DELETE FROM sessions WHERE user_id=?",(user_id,))
        con.execute("UPDATE account_action_tokens SET invalidated_at=? WHERE user_id=? AND consumed_at IS NULL AND invalidated_at IS NULL",(iso_now(),user_id))
    response.delete_cookie(SESSION_COOKIE,path="/",secure=COOKIE_SECURE,httponly=True,samesite="strict")
    return {"password_reset":True,"sessions_revoked":True}

@app.post("/api/auth/logout")
def logout(request:Request,response:Response):
    token=request.cookies.get(SESSION_COOKIE)
    if token:
        with db() as con:con.execute("DELETE FROM sessions WHERE token_hash=?",(session_token_digest(token),))
    response.delete_cookie(SESSION_COOKIE,path="/",secure=COOKIE_SECURE,httponly=True,samesite="strict")
    return {"authenticated":False}
@app.get("/api/auth/me")
def me(user=Depends(session_user)):return {"user":user,"authenticated":True}

@app.post("/api/demo/session")
def create_demo_session(request:Request,response:Response):
    """Create or resume an isolated short-lived workspace populated only with server fixtures."""
    existing_token=request.cookies.get(SESSION_COOKIE)
    blocked=False
    with db() as con:
        if existing_token:
            existing=con.execute("SELECT u.id,s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND u.disabled=0",
                                 (session_token_digest(existing_token),)).fetchone()
            if existing and existing["id"].startswith("demo-") and datetime.fromisoformat(existing["expires_at"])>utcnow():
                remaining=max(1,int((datetime.fromisoformat(existing["expires_at"])-utcnow()).total_seconds()))
                response.set_cookie(SESSION_COOKIE,existing_token,httponly=True,secure=COOKIE_SECURE,samesite="strict",
                                    max_age=remaining,path="/")
                return {"authenticated":True,"mode":"synthetic_demo","expires_at":existing["expires_at"],
                        "resumed":True,"notice":"Resumed your temporary synthetic-only workspace. Do not enter personal, employer or client information."}

        # Limit creation of new anonymous demo identities. Existing valid sessions
        # can resume without consuming another slot. Buckets are HMACed and use
        # forwarded IP data only when the immediate peer is explicitly trusted.
        buckets=_auth_bucket_keys("demo-session",request)
        blocked=_reserve_auth_attempts(con,buckets,DEMO_SESSION_MAX_ATTEMPTS)
        if not blocked:
            # Expired synthetic sessions are cleaned up; cascading deletes remove their demo records.
            expired=con.execute("SELECT id FROM users WHERE id LIKE ? AND id IN (SELECT user_id FROM sessions WHERE expires_at<=?)",
                                ("demo-%",iso_now())).fetchall()
            for row in expired:
                con.execute("DELETE FROM users WHERE id=?",(row["id"],))
            uid="demo-"+str(uuid4())
            email=uid+"@demo.rahebhuman.invalid"
            token=secrets.token_urlsafe(48)
            expires=utcnow()+timedelta(hours=2)
            con.execute("INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                        (uid,email,password_hash(secrets.token_urlsafe(32)),iso_now()))
            con.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
                        (session_token_digest(token),uid,expires.isoformat(),iso_now()))
            response.set_cookie(SESSION_COOKIE,token,httponly=True,secure=COOKIE_SECURE,samesite="strict",
                                max_age=7200,path="/")
            result={"authenticated":True,"mode":"synthetic_demo","expires_at":expires.isoformat(),"resumed":False,
                    "notice":"Temporary synthetic-only workspace. Do not enter personal, employer or client information."}
        con.execute("DELETE FROM auth_rate_limits WHERE window_started_at<?",
                    ((utcnow()-timedelta(days=1)).isoformat(),))
    if blocked:
        raise HTTPException(status_code=429,detail="Temporary demo session limit reached. Try again later.")
    return result

@app.delete("/api/demo/session")
def end_demo_session(request:Request,response:Response):
    token=request.cookies.get(SESSION_COOKIE)
    if token:
        with db() as con:
            row=con.execute("SELECT user_id FROM sessions WHERE token_hash=?",(session_token_digest(token),)).fetchone()
            if row and row["user_id"].startswith("demo-"):
                con.execute("DELETE FROM users WHERE id=?",(row["user_id"],))
            else:
                con.execute("DELETE FROM sessions WHERE token_hash=?",(session_token_digest(token),))
    response.delete_cookie(SESSION_COOKIE,path="/",secure=COOKIE_SECURE,httponly=True,samesite="strict")
    return {"ended":True}

@app.post("/api/representatives",status_code=201)
def create_representative(body:RepresentativeIn,user=Depends(session_user)):
    rid=str(uuid4())
    with db(user["id"]) as con:
        con.execute("INSERT INTO representatives(id,owner_id,label,profession,version,state,ai_disclosure,created_at) VALUES(?,?,?,?,?,?,?,?)",(rid,user["id"],body.label,body.profession,1,"DRAFT","This is an AI representative, not the human owner.",iso_now()))
        audit(con,user["id"],"REPRESENTATIVE_CREATED",rid,{"profession":body.profession,"state":"DRAFT"})
    return {"id":rid,"label":body.label,"profession":body.profession,"version":1,"state":"DRAFT","ai_disclosure":"This is an AI representative, not the human owner.","note":"Draft only. No authority, model access or external actions are enabled."}
@app.get("/api/representatives")
def list_representatives(user=Depends(session_user)):
    with db(user["id"]) as con:rows=con.execute("SELECT id,label,profession,version,state,ai_disclosure,created_at FROM representatives WHERE owner_id=? ORDER BY created_at DESC",(user["id"],)).fetchall()
    return [dict(row) for row in rows]
def owned_rep(con,owner_id,rep_id):
    row=con.execute("SELECT * FROM representatives WHERE id=? AND owner_id=?",(rep_id,owner_id)).fetchone()
    if not row:raise HTTPException(status_code=404,detail="Representative not found")
    return row
DEMO_FIXTURES={
 "month_end":("Month-end reconciliation procedure","Match synthetic ledger entries to synthetic approved invoices. Flag unmatched items. Record exceptions for owner review."),
 "reporting":("Management reporting checklist","State reporting period, reconcile synthetic source totals, explain material variances and identify missing evidence."),
 "controls":("Two-person review control","A second authorized human reviews sensitive changes. Record reviewer, decision, timestamp and evidence.")
}

@app.post("/api/knowledge",status_code=201)
def submit_knowledge(body:KnowledgeIn,user=Depends(session_user)):
    if not user["id"].startswith("demo-"):
        raise HTTPException(status_code=403,detail="Personal knowledge ingestion remains disabled until approved legal documents and persistent-memory consent controls are published.")
    with db(user["id"]) as con:
        owned_rep(con,user["id"],body.representative_id)
        if body.title is not None or body.content is not None:
            if body.title is None or body.content is None:
                raise HTTPException(status_code=422,detail="Provide both a synthetic source title and content, or select a built-in fixture.")
            title=body.title.strip()
            content=body.content.strip()
            if len(title)<3 or len(content)<20:
                raise HTTPException(status_code=422,detail="Synthetic source title or content is too short.")
        elif body.fixture_id:
            title,content=DEMO_FIXTURES[body.fixture_id]
        else:
            raise HTTPException(status_code=422,detail="Select a built-in synthetic source or provide both a title and content.")
        kid=str(uuid4());content_digest=digest(content)
        row=con.execute("SELECT COALESCE(MAX(version),0)+1 AS next FROM knowledge WHERE owner_id=? AND title=?",(user["id"],title)).fetchone()
        version=row["next"]
        con.execute("""INSERT INTO knowledge(id,owner_id,representative_id,title,source_type,source_origin,content,content_digest,data_scope,version,state,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (kid,user["id"],body.representative_id,title,"synthetic_demo","RaheB built-in fixture",content,content_digest,"demo:synthetic",version,"PENDING_OWNER_REVIEW",iso_now()))
        audit(con,user["id"],"DEMO_KNOWLEDGE_SUBMITTED",kid,{"title":title,"digest":content_digest,"state":"PENDING_OWNER_REVIEW"})
    return {"id":kid,"title":title,"content":content,"content_digest":content_digest,"data_scope":"demo:synthetic","version":version,"state":"PENDING_OWNER_REVIEW"}

@app.post("/api/knowledge/{knowledge_id}/approve")
def approve_knowledge(knowledge_id:str,user=Depends(session_user)):
    if not user["id"].startswith("demo-"):
        raise HTTPException(status_code=403,detail="Persistent personal knowledge approval is not enabled.")
    with db(user["id"]) as con:
        row=con.execute("SELECT * FROM knowledge WHERE id=? AND owner_id=?",(knowledge_id,user["id"])).fetchone()
        if not row:raise HTTPException(status_code=404,detail="Knowledge record not found")
        if row["state"]!="PENDING_OWNER_REVIEW":raise HTTPException(status_code=409,detail="Knowledge record is not pending review")
        if digest(row["content"])!=row["content_digest"]:raise HTTPException(status_code=409,detail="Knowledge content integrity check failed")
        con.execute("UPDATE knowledge SET state='APPROVED',reviewed_at=? WHERE id=?",(iso_now(),knowledge_id))
        audit(con,user["id"],"DEMO_KNOWLEDGE_APPROVED",knowledge_id,{"digest":row["content_digest"]})
    return {"id":knowledge_id,"state":"APPROVED"}
@app.get("/api/knowledge")
def list_knowledge(user=Depends(session_user)):
    with db(user["id"]) as con:rows=con.execute("SELECT id,representative_id,title,source_type,source_origin,content_digest,data_scope,version,state,created_at,reviewed_at FROM knowledge WHERE owner_id=? ORDER BY created_at DESC",(user["id"],)).fetchall()
    return [dict(row) for row in rows]
@app.post("/api/tasks",status_code=201)
def create_task(body:TaskIn,user=Depends(session_user)):
    if not user["id"].startswith("demo-"):
        raise HTTPException(status_code=403,detail="Real task processing is not enabled. No model or external action will be invoked.")
    with db(user["id"]) as con:
        owned_rep(con,user["id"],body.representative_id)
        sources=con.execute("SELECT * FROM knowledge WHERE owner_id=? AND representative_id=? AND state='APPROVED' AND data_scope='demo:synthetic' ORDER BY created_at",(user["id"],body.representative_id)).fetchall()
        if not sources:raise HTTPException(status_code=409,detail="No owner-approved synthetic knowledge is available.")
        labels={"reconciliation_checklist":"Reconciliation checklist draft","management_report_outline":"Management report outline","control_summary":"Control considerations summary"}
        bullets={
          "reconciliation_checklist":["Confirm reporting period and ledger extract.","Match each ledger entry to an approved invoice.","List unmatched items and supporting evidence.","Prepare exceptions for owner review."],
          "management_report_outline":["State reporting period and source scope.","Summarise reconciled totals.","Describe material variances and unresolved items.","Identify evidence gaps and decisions required."],
          "control_summary":["Identify sensitive or irreversible steps.","Require a second authorized human for sensitive changes.","Record reviewer, decision, timestamp and evidence."]
        }
        tid=str(uuid4());draft={"title":labels[body.task_type],"bullets":bullets[body.task_type],"generated_by":"deterministic_synthetic_demo","ai_model_invoked":False,"external_action_performed":False}
        source_ids=[row["id"] for row in sources]
        con.execute("""INSERT INTO tasks(id,owner_id,representative_id,task_type,request_text,draft_json,source_ids_json,state,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (tid,user["id"],body.representative_id,body.task_type,body.request_text,json.dumps(draft),json.dumps(source_ids),"AWAITING_HUMAN_REVIEW",iso_now()))
        audit(con,user["id"],"DEMO_TASK_DRAFT_CREATED",tid,{"task_type":body.task_type,"source_ids":source_ids,"state":"AWAITING_HUMAN_REVIEW"})
    source_refs=[{"id":row["id"],"title":row["title"],"version":row["version"],"content_digest":row["content_digest"]} for row in sources]
    return {"id":tid,**draft,"source_ids":source_ids,"source_refs":source_refs,"state":"AWAITING_HUMAN_REVIEW"}
@app.get("/api/tasks")
def list_tasks(user=Depends(session_user)):
    with db(user["id"]) as con:
        rows=con.execute("SELECT id,representative_id,task_type,request_text,draft_json,source_ids_json,state,created_at,reviewed_at,review_note FROM tasks WHERE owner_id=? ORDER BY created_at DESC",(user["id"],)).fetchall()
        result=[]
        for row in rows:
            item=dict(row)
            source_ids=json.loads(item["source_ids_json"])
            if source_ids:
                placeholders=",".join("?" for _ in source_ids)
                refs=con.execute("SELECT id,title,version,content_digest FROM knowledge WHERE owner_id=? AND id IN ("+placeholders+") ORDER BY created_at",(user["id"],*source_ids)).fetchall()
            else:
                refs=[]
            item["source_refs"]=[dict(source) for source in refs]
            result.append(item)
    return result
@app.post("/api/tasks/{task_id}/review")
def review_task(task_id:str,body:ReviewIn,user=Depends(session_user)):
    with db(user["id"]) as con:
        row=con.execute("SELECT * FROM tasks WHERE id=? AND owner_id=?",(task_id,user["id"])).fetchone()
        if not row:raise HTTPException(status_code=404,detail="Task not found")
        if row["state"]!="AWAITING_HUMAN_REVIEW":raise HTTPException(status_code=409,detail="Task is not awaiting review")
        state="HUMAN_REVIEWED_DRAFT" if body.decision=="approve_draft" else "REJECTED_BY_HUMAN"
        con.execute("UPDATE tasks SET state=?,reviewed_at=?,review_note=? WHERE id=?",(state,iso_now(),body.note,task_id))
        audit(con,user["id"],"TASK_DRAFT_REVIEWED",task_id,{"decision":body.decision,"state":state})
    return {"id":task_id,"state":state,"external_action_performed":False}
@app.get("/api/evidence")
def evidence(user=Depends(session_user)):
    with db(user["id"]) as con:
        rows=con.execute("SELECT seq,event_type,subject_id,payload_json,occurred_at,previous_digest,record_digest FROM evidence WHERE owner_id=? ORDER BY seq",(user["id"],)).fetchall()
        valid=verify_evidence(con,user["id"])
    return {"integrity_valid":valid,"records":[{**dict(row),"payload":json.loads(row["payload_json"])} for row in rows],"integrity_note":"Hash linkage detects alteration relative to this database chain; it does not prove truth or independent attestation."}
@app.get("/app")
def app_page():return FileResponse(WEB_ROOT/"app.html")
@app.get("/")
def home_page():return FileResponse(WEB_ROOT/"index.html")
if WEB_ROOT.exists():app.mount("/",StaticFiles(directory=WEB_ROOT,html=True),name="web-assets")