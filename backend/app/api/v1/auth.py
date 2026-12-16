from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import Db, SignedIn, check_origin
from app.core.config import get_settings
from app.core.security import CSRF_COOKIE, SESSION_COOKIE, create_session_token, csrf_token
from app.schemas import LoginIn, Me
from app.services import auth

router = APIRouter(tags=["auth"])


@router.post("/auth/login", dependencies=[Depends(check_origin)])
def login(body: LoginIn, request: Request, response: Response, db: Db) -> Me:
    client = request.client.host if request.client else "unknown"
    session = auth.login(db, body.email, body.password, client)
    settings = get_settings()
    options = {
        "max_age": settings.access_token_expire_minutes * 60,
        "samesite": "lax",
        "secure": settings.is_production,
        "path": "/",
    }
    token = create_session_token(session.id, session.expires_at)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, **options)
    # Readable by our own pages, which send it back in a header. Other sites cannot read it.
    response.set_cookie(CSRF_COOKIE, csrf_token(session.id), httponly=False, **options)
    return Me.of(auth.load_session(db, session.id))


@router.post("/auth/logout", status_code=204)
def logout(response: Response, db: Db, current: SignedIn) -> None:
    auth.logout(db, current)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


@router.get("/users/me")
def me(current: SignedIn) -> Me:
    return Me.of(current)
