"""Auth service — bcrypt passwords, JWT tokens."""

import os
from datetime import datetime, timezone, timedelta

import bcrypt
import jwt

from app.auth import db as user_db

SECRET = os.environ.get("JWT_SECRET", "helix-dev-secret-change-me")
ALGORITHM = "HS256"
TOKEN_EXPIRE_DAYS = 30


class AuthService:
    # ── Registration ───────────────────────────────────────────────────────────

    def register(self, email: str, password: str, name: str, role: str = "doctor") -> dict:
        """Register a new user. Returns {token, user}."""
        if not email or not password or not name:
            raise ValueError("email, password, and name are required")
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters")
        if role not in ("doctor", "researcher", "admin"):
            raise ValueError("role must be doctor, researcher, or admin")

        existing = user_db.get_user_by_email(email)
        if existing:
            raise ValueError("Email already registered")

        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        user = user_db.create_user(email, name, pw_hash, role)
        token = self._make_token(user)
        return {"token": token, "user": self._safe_user(user)}

    # ── Login ──────────────────────────────────────────────────────────────────

    def login(self, email: str, password: str) -> dict:
        """Authenticate user. Returns {token, user} or raises ValueError."""
        user = user_db.get_user_by_email(email)
        if not user:
            raise ValueError("Invalid email or password")
        if not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
            raise ValueError("Invalid email or password")
        token = self._make_token(user)
        return {"token": token, "user": self._safe_user(user)}

    # ── Token verification ─────────────────────────────────────────────────────

    def verify_token(self, token: str) -> dict:
        """Decode and verify JWT. Returns user dict or raises jwt.InvalidTokenError."""
        try:
            payload = jwt.decode(token, SECRET, algorithms=[ALGORITHM])
        except jwt.ExpiredSignatureError:
            raise jwt.InvalidTokenError("Token has expired")
        except jwt.InvalidTokenError:
            raise jwt.InvalidTokenError("Invalid token")

        user_id = payload.get("sub")
        if not user_id:
            raise jwt.InvalidTokenError("Token missing subject")

        user = user_db.get_user_by_id(user_id)
        if not user:
            raise jwt.InvalidTokenError("User not found")

        return self._safe_user(user)

    # ── Get user ───────────────────────────────────────────────────────────────

    def get_user(self, user_id: str) -> dict:
        """Get user by ID. Raises ValueError if not found."""
        user = user_db.get_user_by_id(user_id)
        if not user:
            raise ValueError(f"User {user_id} not found")
        return self._safe_user(user)

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _make_token(self, user: dict) -> str:
        payload = {
            "sub": user["id"],
            "email": user["email"],
            "role": user["role"],
            "exp": datetime.now(timezone.utc) + timedelta(days=TOKEN_EXPIRE_DAYS),
            "iat": datetime.now(timezone.utc),
        }
        return jwt.encode(payload, SECRET, algorithm=ALGORITHM)

    def _safe_user(self, user: dict) -> dict:
        """Return user dict without password_hash."""
        return {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "role": user["role"],
            "created_at": user["created_at"],
        }
