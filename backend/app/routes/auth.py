"""
QueryMind AI - Authentication & RBAC Routes
Registration, Login, Password Reset, Team Management, and RBAC dependencies.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.orm_models import User, UserRole
from app.schemas.schemas import (
    UserRegister,
    UserLogin,
    UserResponse,
    TokenResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    InviteUserRequest,
)
from app.utils.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    generate_reset_token,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])

security_bearer = HTTPBearer(auto_error=False)


# ── Dependency: Get Current Authenticated User ───────────────────────────────

def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Dependency requiring a valid JWT Bearer token."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload is missing subject.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User associated with this token was not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account has been deactivated.",
        )

    return user


def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Optional authentication dependency: returns User if token provided, else None."""
    if not credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    if not payload:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    try:
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user and user.is_active:
            return user
    except Exception:
        return None
    return None


def require_role(allowed_roles: List[str]):
    """RBAC dependency factory. Restricts access to specified roles."""
    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Requires one of the following roles: {', '.join(allowed_roles)}.",
            )
        return current_user
    return _role_checker


# ── Routes: Registration & Login ─────────────────────────────────────────────

@router.post("/register", response_model=TokenResponse)
def register(request: UserRegister, db: Session = Depends(get_db)):
    """Register a new user account and return JWT access token."""
    email = request.email.strip().lower()

    # Check if user already exists
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    # First registered user is automatically designated as admin
    user_count = db.query(User).count()
    assigned_role = UserRole.admin.value if user_count == 0 else (request.role or UserRole.viewer.value)
    if assigned_role not in [UserRole.admin.value, UserRole.viewer.value]:
        assigned_role = UserRole.viewer.value

    user = User(
        email=email,
        full_name=request.full_name.strip(),
        hashed_password=hash_password(request.password),
        role=assigned_role,
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    logger.info("New user registered: %s (role: %s, id: %d)", user.email, user.role, user.id)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(request: UserLogin, db: Session = Depends(get_db)):
    """Authenticate with email and password to receive a JWT access token."""
    email = request.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if not user or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated. Please contact an administrator.",
        )

    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    logger.info("User logged in: %s (id: %d)", user.email, user.id)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return profile information of the currently authenticated user."""
    return UserResponse.model_validate(current_user)


# ── Routes: Password Reset ───────────────────────────────────────────────────

@router.post("/forgot-password")
def forgot_password(request: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Generate a password reset token for the specified email."""
    email = request.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if not user:
        # Avoid user enumeration by returning a generic success message
        return {
            "message": "If an account exists for this email, password reset instructions have been generated.",
            "reset_token": None,
        }

    token = generate_reset_token()
    user.reset_token = token
    user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    db.commit()

    logger.info("Password reset token generated for user: %s", user.email)
    return {
        "message": "Password reset token generated successfully.",
        "reset_token": token,  # In demo/dev mode, returned for convenience
    }


@router.post("/reset-password")
def reset_password(request: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Reset user password using a valid reset token."""
    user = db.query(User).filter(User.reset_token == request.token).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token.",
        )

    now = datetime.now(timezone.utc)
    if user.reset_token_expires_at:
        # SQLite returns naive datetimes, handle timezone comparison
        expires_at = user.reset_token_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if now > expires_at:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reset token has expired. Please request a new one.",
            )

    user.hashed_password = hash_password(request.new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    db.commit()

    logger.info("Password reset successfully for user: %s", user.email)
    return {"message": "Password has been reset successfully. You can now log in with your new password."}


# ── Routes: RBAC & Team Management (Admin Only) ──────────────────────────────

@router.get("/users", response_model=List[UserResponse])
def list_team_members(
    current_user: User = Depends(require_role([UserRole.admin.value])),
    db: Session = Depends(get_db),
):
    """Admin Only: View all registered team members and their roles."""
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserResponse.model_validate(u) for u in users]


@router.post("/invite", response_model=UserResponse)
def invite_team_member(
    request: InviteUserRequest,
    current_user: User = Depends(require_role([UserRole.admin.value])),
    db: Session = Depends(get_db),
):
    """Admin Only: Invite a new team member with an assigned role (admin or viewer)."""
    email = request.email.strip().lower()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email address already exists.",
        )

    role = request.role if request.role in [UserRole.admin.value, UserRole.viewer.value] else UserRole.viewer.value
    # Set a temporary default password
    temp_password = generate_reset_token()[:12] + "!A1"

    new_user = User(
        email=email,
        full_name=request.full_name.strip(),
        hashed_password=hash_password(temp_password),
        role=role,
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    logger.info("Admin %s invited new member %s with role %s", current_user.email, email, role)
    return UserResponse.model_validate(new_user)
