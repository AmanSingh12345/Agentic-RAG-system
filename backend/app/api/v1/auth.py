import uuid
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, Request, Response
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import InvalidCredentialsError, InvalidOrExpiredTokenError
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from app.db.models import RefreshToken, User
from app.db.session import get_db
from app.schemas.auth import AccessTokenResponse, LoginRequest

router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)

REFRESH_COOKIE_NAME = "refresh_token"


def _refresh_cookie_kwargs(max_age_seconds: int) -> dict:
    return {
        "key": REFRESH_COOKIE_NAME,
        "httponly": True,
        "secure": True,
        "samesite": "strict",
        "max_age": max_age_seconds,
        "path": "/api/v1/auth",
    }


async def _issue_tokens(db: AsyncSession, response: Response, user: User) -> AccessTokenResponse:
    settings = get_settings()

    access_token = create_access_token(str(user.id), user.role.value)
    refresh_token = create_refresh_token(str(user.id), user.role.value)
    payload = decode_token(refresh_token, TokenType.REFRESH)

    db.add(
        RefreshToken(
            jti=uuid.UUID(payload["jti"]),
            user_id=user.id,
            issued_at=datetime.now(timezone.utc),
            expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
        )
    )
    await db.commit()

    response.set_cookie(
        value=refresh_token,
        **_refresh_cookie_kwargs(settings.refresh_token_expire_days * 24 * 3600),
    )
    return AccessTokenResponse(
        access_token=access_token,
        expires_in_minutes=settings.access_token_expire_minutes,
    )


@router.post("/login", response_model=AccessTokenResponse)
@limiter.limit("5/minute")
async def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AccessTokenResponse:
    user = await db.scalar(select(User).where(User.email == body.email))
    if user is None or not user.is_active or not verify_password(body.password, user.hashed_password):
        raise InvalidCredentialsError()

    return await _issue_tokens(db, response, user)


@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AccessTokenResponse:
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_token is None:
        raise InvalidOrExpiredTokenError()

    try:
        payload = decode_token(raw_token, TokenType.REFRESH)
        jti = uuid.UUID(payload["jti"])
        user_id = uuid.UUID(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise InvalidOrExpiredTokenError()

    stored = await db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if stored is None or stored.revoked or stored.expires_at < datetime.now(timezone.utc):
        raise InvalidOrExpiredTokenError()

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise InvalidOrExpiredTokenError()

    # Rotate: revoke the old refresh token before issuing a new one.
    stored.revoked = True
    await db.commit()

    return await _issue_tokens(db, response, user)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> None:
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_token:
        try:
            payload = decode_token(raw_token, TokenType.REFRESH)
            await db.execute(
                update(RefreshToken)
                .where(RefreshToken.jti == uuid.UUID(payload["jti"]))
                .values(revoked=True)
            )
            await db.commit()
        except (jwt.InvalidTokenError, KeyError, ValueError):
            pass

    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/v1/auth")
