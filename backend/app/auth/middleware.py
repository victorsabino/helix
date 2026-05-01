"""Auth middleware — FastAPI dependency injection for JWT."""

from fastapi import Depends, HTTPException, Header


async def get_current_user(authorization: str = Header(None)) -> dict:
    """Extract and verify JWT from Authorization: Bearer <token> header.
    Returns user dict or raises 401."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")

    token = authorization[7:]
    try:
        import jwt
        from app.auth.service import AuthService
        return AuthService().verify_token(token)
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=401, detail="Authentication failed")


async def get_optional_user(authorization: str = Header(None)) -> dict | None:
    """Like get_current_user but returns None instead of raising if no auth."""
    try:
        return await get_current_user(authorization)
    except HTTPException:
        return None
