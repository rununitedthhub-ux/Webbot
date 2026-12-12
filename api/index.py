import os
import re
import json
import time
import hmac
import hashlib
import secrets
import jwt
import httpx
from fastapi import FastAPI, Request, HTTPException
from api.mailer import send_otp_email

app = FastAPI()

JWT_SECRET = os.environ.get("MASTER_JWT_SECRET", "aether-ai-default-jwt-secret-key").strip()
UPSTASH_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").strip().strip('"').strip("'")
UPSTASH_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "").strip().strip('"').strip("'")

_DB_MEM = None
_HTTP = httpx.AsyncClient(timeout=8.0)
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def default_state() -> dict:
    return {
        "site_name": "AETHER AI",
        "users": {},
        "otps": {}
    }


async def load_db() -> dict:
    global _DB_MEM
    base = default_state()
    if not UPSTASH_URL.startswith("http") or not UPSTASH_TOKEN:
        if _DB_MEM is None:
            _DB_MEM = base
        return _DB_MEM
    try:
        r = await _HTTP.get(
            f"{UPSTASH_URL}/get/aether_ai_auth_v1",
            headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"}
        )
        raw = r.json().get("result")
        if not raw:
            await save_db(base)
            return base
        data = json.loads(raw)
        for k, v in base.items():
            if k not in data:
                data[k] = v
        _DB_MEM = data
        return data
    except Exception:
        if _DB_MEM is None:
            _DB_MEM = base
        return _DB_MEM


async def save_db(data: dict) -> None:
    global _DB_MEM
    _DB_MEM = data
    if not UPSTASH_URL.startswith("http") or not UPSTASH_TOKEN:
        return
    try:
        await _HTTP.post(
            f"{UPSTASH_URL}/set/aether_ai_auth_v1",
            headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"},
            content=json.dumps(data, ensure_ascii=False)
        )
    except Exception:
        pass


def hash_pw(password: str, salt: str = "") -> str:
    if not salt:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000).hex()
    return f"{salt}${dk}"


def check_pw(password: str, stored: str) -> bool:
    try:
        salt, dk = stored.split("$", 1)
        cand = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000).hex()
        return hmac.compare_digest(cand, dk)
    except Exception:
        return False


def sign_jwt(user_id: str, username: str, email: str, role: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": user_id, "username": username, "email": email, "role": role, "iat": now, "exp": now + 86400 * 7},
        JWT_SECRET,
        algorithm="HS256"
    )


@app.get("/api/config")
async def get_config():
    db = await load_db()
    return {"ok": True, "site_name": db.get("site_name", "AETHER AI")}


@app.post("/api/auth/send-otp")
async def api_send_otp(request: Request):
    body = await request.json()
    username = str(body.get("username", "")).strip()
    email = str(body.get("email", "")).strip().lower()

    if len(username) < 3 or not re.match(r"^[a-zA-Z0-9_.-]+$", username):
        raise HTTPException(status_code=400, detail="ชื่อผู้ใช้ต้องมีอย่างน้อย 3 ตัวอักษร (ภาษาอังกฤษ ตัวเลข หรือ _ . -)")
    if not EMAIL_REGEX.match(email):
        raise HTTPException(status_code=400, detail="รูปแบบอีเมลไม่ถูกต้อง")

    db = await load_db()
    for u in db["users"].values():
        if u["username"].lower() == username.lower():
            raise HTTPException(status_code=409, detail="ชื่อผู้ใช้นี้ถูกใช้งานแล้ว")
        if u["email"].lower() == email:
            raise HTTPException(status_code=409, detail="อีเมลนี้ถูกลงทะเบียนไว้แล้ว")

    now = int(time.time())
    existing = db["otps"].get(email)
    if existing and (now - existing.get("sent_at", 0)) < 45:
        wait_sec = 45 - (now - existing["sent_at"])
        raise HTTPException(status_code=429, detail=f"กรุณารอ {wait_sec} วินาทีก่อนขอรหัส OTP ใหม่")

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    db["otps"][email] = {
        "code": otp_code,
        "username": username,
        "sent_at": now,
        "expires_at": now + 300,
        "attempts": 0
    }
    await save_db(db)

    mail_res = await send_otp_email(email, otp_code, db.get("site_name", "AETHER AI"))
    if mail_res.get("sent"):
        return {"ok": True, "message": f"ส่งรหัส OTP ไปยัง {email} เรียบร้อยแล้ว"}

    return {
        "ok": True,
        "dev_mode": True,
        "dev_otp": otp_code,
        "message": "โหมดทดสอบ (ยังไม่ได้ตั้งค่า SMTP/Resend): ระบบแสดงรหัส OTP บนหน้าจอให้ทันที"
    }


@app.post("/api/auth/register")
async def api_register(request: Request):
    body = await request.json()
    username = str(body.get("username", "")).strip()
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", "")).strip()
    otp_input = str(body.get("otp", "")).strip()

    if len(username) < 3 or not re.match(r"^[a-zA-Z0-9_.-]+$", username):
        raise HTTPException(status_code=400, detail="รูปแบบชื่อผู้ใช้ไม่ถูกต้อง")
    if not EMAIL_REGEX.match(email):
        raise HTTPException(status_code=400, detail="รูปแบบอีเมลไม่ถูกต้อง")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษร")
    if len(otp_input) != 6 or not otp_input.isdigit():
        raise HTTPException(status_code=400, detail="กรุณากรอกรหัส OTP 6 หลักให้ถูกต้อง")

    db = await load_db()
    otp_record = db["otps"].get(email)
    if not otp_record:
        raise HTTPException(status_code=400, detail="กรุณากดขอรหัส OTP ไปยังอีเมลก่อน")

    now = int(time.time())
    if now > otp_record["expires_at"]:
        del db["otps"][email]
        await save_db(db)
        raise HTTPException(status_code=400, detail="รหัส OTP หมดอายุแล้ว กรุณาขอรหัสใหม่")

    if otp_record["attempts"] >= 5:
        del db["otps"][email]
        await save_db(db)
        raise HTTPException(status_code=429, detail="กรอกรหัส OTP ผิดเกินกำหนด กรุณาขอรหัสใหม่")

    if not hmac.compare_digest(otp_record["code"], otp_input):
        otp_record["attempts"] += 1
        await save_db(db)
        raise HTTPException(status_code=400, detail="รหัส OTP ไม่ถูกต้อง")

    for u in db["users"].values():
        if u["username"].lower() == username.lower() or u["email"].lower() == email:
            raise HTTPException(status_code=409, detail="ชื่อผู้ใช้หรืออีเมลนี้ถูกใช้งานแล้ว")

    user_id = f"USR-{secrets.token_hex(4).upper()}"
    role = "admin" if len(db["users"]) == 0 else "member"
    db["users"][user_id] = {
        "id": user_id,
        "username": username,
        "email": email,
        "password_hash": hash_pw(password),
        "role": role,
        "verified": True,
        "created_at": now
    }
    del db["otps"][email]
    await save_db(db)

    token = sign_jwt(user_id, username, email, role)
    return {
        "ok": True,
        "token": token,
        "user": {"id": user_id, "username": username, "email": email, "role": role}
    }


@app.post("/api/auth/login")
async def api_login(request: Request):
    body = await request.json()
    identifier = str(body.get("identifier", "")).strip().lower()
    password = str(body.get("password", "")).strip()

    if not identifier or not password:
        raise HTTPException(status_code=400, detail="กรุณากรอกข้อมูลให้ครบถ้วน")

    db = await load_db()
    matched_user = None
    for u in db["users"].values():
        if u["username"].lower() == identifier or u["email"].lower() == identifier:
            matched_user = u
            break

    if not matched_user or not check_pw(password, matched_user["password_hash"]):
        raise HTTPException(status_code=401, detail="ชื่อผู้ใช้/อีเมล หรือรหัสผ่านไม่ถูกต้อง")

    token = sign_jwt(matched_user["id"], matched_user["username"], matched_user["email"], matched_user["role"])
    return {
        "ok": True,
        "token": token,
        "user": {
            "id": matched_user["id"],
            "username": matched_user["username"],
            "email": matched_user["email"],
            "role": matched_user["role"]
        }
    }


@app.get("/api/auth/me")
async def api_me(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="UNAUTHORIZED")
    token = auth.split(" ", 1)[1].strip()
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="INVALID_TOKEN")

    db = await load_db()
    user = db["users"].get(claims.get("sub"))
    if not user:
        raise HTTPException(status_code=404, detail="USER_NOT_FOUND")
    return {
        "ok": True,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "role": user["role"]
        }
    }
