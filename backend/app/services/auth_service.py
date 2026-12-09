from datetime import UTC, datetime
from uuid import UUID

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.profile import CandidateProfile
from app.models.user import RefreshToken, User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse


class AuthService:
    @staticmethod
    def register(db: Session, payload: RegisterRequest) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            email=normalized_email,
            password_hash=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        db.flush()

        profile = CandidateProfile(
            user_id=user.id,
            full_name=payload.full_name.strip(),
            email=normalized_email,
        )
        db.add(profile)

        tokens = AuthService._issue_tokens(db, user)
        db.commit()
        db.refresh(user)
        return tokens

    @staticmethod
    def login(db: Session, payload: LoginRequest) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        user = db.scalar(select(User).where(User.email == normalized_email))
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive.",
            )

        tokens = AuthService._issue_tokens(db, user)
        db.commit()
        return tokens

    @staticmethod
    def refresh(db: Session, refresh_token: str) -> TokenResponse:
        try:
            payload = decode_token(refresh_token, expected_type="refresh")
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token.",
            ) from exc

        jti = payload.get("jti")
        sub = payload.get("sub")
        if not jti or not sub:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Malformed refresh token.",
            )

        stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
        now = datetime.now(UTC)
        if stored is None or stored.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked.",
            )
        expires_at = stored.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has expired.",
            )

        user = db.scalar(select(User).where(User.id == UUID(sub)))
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive.",
            )

        # Rotate refresh token
        stored.revoked_at = now
        tokens = AuthService._issue_tokens(db, user)
        db.commit()
        return tokens

    @staticmethod
    def logout(db: Session, user_id: UUID, refresh_token: str | None, revoke_all: bool) -> None:
        now = datetime.now(UTC)
        if revoke_all:
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            db.commit()
            return

        if refresh_token:
            try:
                payload = decode_token(refresh_token, expected_type="refresh")
                jti = payload.get("jti")
                if jti:
                    db.execute(
                        update(RefreshToken)
                        .where(
                            RefreshToken.jti == jti,
                            RefreshToken.user_id == user_id,
                            RefreshToken.revoked_at.is_(None),
                        )
                        .values(revoked_at=now)
                    )
                    db.commit()
            except jwt.InvalidTokenError:
                pass

    @staticmethod
    def _issue_tokens(db: Session, user: User) -> TokenResponse:
        access_token = create_access_token(str(user.id))
        refresh_token, jti, exp = create_refresh_token(str(user.id))
        db.add(
            RefreshToken(
                user_id=user.id,
                jti=jti,
                expires_at=exp,
            )
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            user=UserResponse.model_validate(user),
        )
