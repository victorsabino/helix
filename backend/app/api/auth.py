"""Auth API endpoints."""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, EmailStr, Field

from app.auth.service import AuthService
from app.auth.middleware import get_current_user

router = APIRouter()


class RegisterRequest(BaseModel):
    email: str = Field(..., description="User email")
    password: str = Field(..., min_length=6, description="Password (min 6 chars)")
    name: str = Field(..., min_length=1, description="Display name")
    role: str = Field("doctor", description="Role: doctor, researcher, admin")


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthResponse(BaseModel):
    token: str
    user: dict


@router.post("/register", response_model=AuthResponse, summary="Register new user")
async def register(request: RegisterRequest) -> AuthResponse:
    """Register a new user account. Returns JWT token."""
    try:
        result = AuthService().register(
            email=request.email,
            password=request.password,
            name=request.name,
            role=request.role,
        )
        return AuthResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/login", response_model=AuthResponse, summary="Login")
async def login(request: LoginRequest) -> AuthResponse:
    """Authenticate and receive a JWT token."""
    try:
        result = AuthService().login(request.email, request.password)
        return AuthResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/me", summary="Get current user profile")
async def me(current_user: dict = Depends(get_current_user)) -> dict:
    """Return the authenticated user's profile."""
    return current_user
