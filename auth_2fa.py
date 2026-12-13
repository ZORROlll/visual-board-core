import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import struct
import time
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/auth", tags=["auth"])

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.db")
ISSUER_NAME = "Visual Board"


class AuthRequest(BaseModel):
    username: str
    password: str
    totp_code: Optional[str] = None


class TwoFactorVerifyRequest(BaseModel):
    code: str


class TwoFactorLoginRequest(BaseModel):
    challenge_token: str
    code: str


def _generate_base32_secret(length_bytes: int = 20) -> str:
    raw = os.urandom(length_bytes)
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _normalize_base32(secret: str) -> bytes:
    cleaned = secret.strip().replace(" ", "").upper()
    padding = "=" * ((8 - len(cleaned) % 8) % 8)
    return base64.b32decode(cleaned + padding, casefold=True)


def _hotp(secret_b32: str, counter: int, digits: int = 6) -> str:
    key = _normalize_base32(secret_b32)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (
        ((digest[offset] & 0x7F) << 24)
        | ((digest[offset + 1] & 0xFF) << 16)
        | ((digest[offset + 2] & 0xFF) << 8)
        | (digest[offset + 3] & 0xFF)
    ) % (10 ** digits)
    return str(code_int).zfill(digits)


def verify_totp(secret_b32: str, code: str, period: int = 30, valid_window: int = 1) -> bool:
    cleaned_code = (code or "").strip().replace(" ", "")
    if not cleaned_code.isdigit() or len(cleaned_code) != 6 or not secret_b32:
        return False
    now_counter = int(time.time()) // period
    for delta in range(-valid_window, valid_window + 1):
        expected = _hotp(secret_b32, now_counter + delta, digits=6)
        if hmac.compare_digest(expected, cleaned_code):
            return True
    return False


def build_otpauth_uri(username: str, secret_b32: str) -> str:
    label = quote(f"{ISSUER_NAME}:{username}")
    issuer = quote(ISSUER_NAME)
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={issuer}&algorithm=SHA1&digits=6&period=30"


def init_auth_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL,
                totp_secret TEXT,
                totp_enabled INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            )
            """
        )
        cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "totp_secret" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN totp_secret TEXT")
        if "totp_enabled" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS totp_challenges (
                challenge_token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                expires_at REAL NOT NULL
            )
            """
        )


def hash_password(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return dk.hex()


def get_user_by_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:].strip()
    if not token:
        return None
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT username FROM sessions WHERE token = ?", (token,)).fetchone()
    return row[0] if row else None


def _issue_session(conn: sqlite3.Connection, username: str) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO sessions (token, username, created_at) VALUES (?, ?, ?)",
        (token, username, time.time()),
    )
    return token


init_auth_db()


@router.post("/register")
def register_user(body: AuthRequest):
    username = (body.username or "").strip().lower()
    password = body.password or ""
    if len(username) < 3 or len(username) > 24:
        raise HTTPException(status_code=400, detail="Логін має бути від 3 до 24 символів")
    if len(password) < 4:
        raise HTTPException(status_code=400, detail="Пароль має містити щонайменше 4 символи")

    salt = secrets.token_hex(16)
    pw_hash = hash_password(password, salt)
    now = time.time()

    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                INSERT INTO users (username, salt, pw_hash, totp_secret, totp_enabled, created_at)
                VALUES (?, ?, ?, NULL, 0, ?)
                """,
                (username, salt, pw_hash, now),
            )
            token = _issue_session(conn, username)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Такий логін уже зайнятий")

    return {"username": username, "token": token, "totp_enabled": False}


@router.post("/login")
def login_user(body: AuthRequest):
    username = (body.username or "").strip().lower()
    password = body.password or ""
    now = time.time()

    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT salt, pw_hash, totp_secret, totp_enabled FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not row or hash_password(password, row[0]) != row[1]:
            raise HTTPException(status_code=401, detail="Невірний логін або пароль")

        totp_secret, totp_enabled = row[2], bool(row[3])
        if totp_enabled and totp_secret:
            if body.totp_code:
                if not verify_totp(totp_secret, body.totp_code):
                    raise HTTPException(status_code=401, detail="Невірний 6-значний код 2FA")
                token = _issue_session(conn, username)
                return {"username": username, "token": token, "totp_enabled": True}

            conn.execute("DELETE FROM totp_challenges WHERE expires_at < ?", (now,))
            challenge_token = secrets.token_urlsafe(24)
            conn.execute(
                "INSERT INTO totp_challenges (challenge_token, username, expires_at) VALUES (?, ?, ?)",
                (challenge_token, username, now + 180.0),
            )
            return {
                "requires_2fa": True,
                "challenge_token": challenge_token,
                "username": username,
            }

        token = _issue_session(conn, username)
    return {"username": username, "token": token, "totp_enabled": totp_enabled}


@router.post("/2fa/login")
def login_verify_2fa(body: TwoFactorLoginRequest):
    now = time.time()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM totp_challenges WHERE expires_at < ?", (now,))
        ch = conn.execute(
            "SELECT username, expires_at FROM totp_challenges WHERE challenge_token = ?",
            (body.challenge_token,),
        ).fetchone()
        if not ch or ch[1] < now:
            raise HTTPException(status_code=401, detail="Сесія підтвердження 2FA прострочена або недійсна")

        username = ch[0]
        user_row = conn.execute(
            "SELECT totp_secret, totp_enabled FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not user_row or not user_row[1] or not verify_totp(user_row[0], body.code):
            raise HTTPException(status_code=401, detail="Невірний 6-значний код 2FA")

        conn.execute("DELETE FROM totp_challenges WHERE challenge_token = ?", (body.challenge_token,))
        token = _issue_session(conn, username)

    return {"username": username, "token": token, "totp_enabled": True}


@router.post("/2fa/setup")
def setup_2fa(authorization: Optional[str] = Header(default=None)):
    username = get_user_by_token(authorization)
    if not username:
        raise HTTPException(status_code=401, detail="Не авторизовано")

    secret = _generate_base32_secret()
    uri = build_otpauth_uri(username, secret)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE users SET totp_secret = ?, totp_enabled = 0 WHERE username = ?",
            (secret, username),
        )
    return {"secret": secret, "otpauth_uri": uri}


@router.post("/2fa/verify-setup")
def verify_setup_2fa(body: TwoFactorVerifyRequest, authorization: Optional[str] = Header(default=None)):
    username = get_user_by_token(authorization)
    if not username:
        raise HTTPException(status_code=401, detail="Не авторизовано")

    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT totp_secret FROM users WHERE username = ?", (username,)).fetchone()
        secret = row[0] if row else None
        if not secret or not verify_totp(secret, body.code):
            raise HTTPException(status_code=400, detail="Невірний 6-значний код підтвердження")
        conn.execute("UPDATE users SET totp_enabled = 1 WHERE username = ?", (username,))

    return {"ok": True, "totp_enabled": True}


@router.get("/me")
def get_me(authorization: Optional[str] = Header(default=None)):
    username = get_user_by_token(authorization)
    if not username:
        raise HTTPException(status_code=401, detail="Не авторизовано")
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT totp_enabled FROM users WHERE username = ?", (username,)).fetchone()
    return {"username": username, "totp_enabled": bool(row[0]) if row else False}


@router.post("/logout")
def logout_user(authorization: Optional[str] = Header(default=None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    return {"ok": True}