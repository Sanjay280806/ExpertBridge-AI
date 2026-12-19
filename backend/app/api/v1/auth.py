from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import Db, SignedIn, check_origin
from app.core.client_ip import client_ip
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    CSRF_COOKIE,
    CSRF_HEADER,
    REFRESH_COOKIE,
    REFRESH_PATH,
    SESSION_COOKIE,
    create_session_token,
    csrf_matches,
    csrf_token,
    read_refresh_token,
    refresh_token,
)
from app.schemas import (
    AcceptInvitationIn,
    ForgotPasswordIn,
    ForgotPasswordOut,
    InvitationLookupOut,
    LoginIn,
    Me,
    RegisterIn,
    RegistrationOut,
    ResetLookupOut,
    ResetPasswordIn,
)
from app.services import auth, email, password_reset, people_admin

router = APIRouter(tags=["auth"])


def _set_cookies(response: Response, tokens: auth.Tokens) -> None:
    settings = get_settings()
    session = tokens.session
    # The cookies live as long as the session may. The login token inside expires sooner and is
    # renewed through the refresh endpoint while the user is active.
    options = {
        "max_age": settings.refresh_token_expire_minutes * 60,
        "samesite": "lax",
        "secure": settings.is_production,
    }
    token = create_session_token(session.id, tokens.access_expires_at)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, path="/", **options)
    # Readable by our own pages, which send it back in a header. Other sites cannot read it.
    response.set_cookie(CSRF_COOKIE, csrf_token(session.id), httponly=False, path="/", **options)
    if tokens.refresh_secret is not None:
        response.set_cookie(
            REFRESH_COOKIE,
            refresh_token(session.id, tokens.refresh_secret),
            httponly=True,
            path=REFRESH_PATH,
            **options,
        )


def _clear_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH)


@router.post("/auth/login", dependencies=[Depends(check_origin)])
def login(body: LoginIn, request: Request, response: Response, db: Db) -> Me:
    client = client_ip(request)
    tokens = auth.login(db, body.email, body.password, client)
    _set_cookies(response, tokens)
    return Me.of(auth.load_session(db, tokens.session.id))


@router.post("/auth/refresh", dependencies=[Depends(check_origin)])
def refresh(request: Request, response: Response, db: Db) -> Me:
    """Renew the login cookie of an active user, and replace the refresh token.

    Needs the security token in a header too, so another website cannot make the browser do it.
    """
    token = request.cookies.get(REFRESH_COOKIE)
    parsed = read_refresh_token(token) if token else None
    if parsed and not csrf_matches(parsed[0], request.headers.get(CSRF_HEADER)):
        raise AppError(
            403, "CSRF_FAILED", "This request could not be verified. Refresh the page and retry."
        )
    try:
        tokens = auth.refresh(db, token)
    except AppError as error:
        error.headers = {
            **(error.headers or {}),
            "Set-Cookie": f"{REFRESH_COOKIE}=; Max-Age=0; Path={REFRESH_PATH}",
        }
        raise
    _set_cookies(response, tokens)
    return Me.of(auth.load_session(db, tokens.session.id))


@router.post("/auth/logout", status_code=204)
def logout(response: Response, db: Db, current: SignedIn) -> None:
    auth.logout(db, current)
    _clear_cookies(response)


@router.get("/users/me")
def me(current: SignedIn) -> Me:
    return Me.of(current)


def _client(request: Request) -> str:
    return client_ip(request)


# --- Invitations and self-registration (slice 6.1) ---------------------------------------------


@router.get("/auth/invitations/{token}")
def invitation(token: str, db: Db) -> InvitationLookupOut:
    """Who the link is for. `404 INVITATION_INVALID` for a used, expired or withdrawn link."""
    found = people_admin.find_invitation(db, token)
    return InvitationLookupOut(
        name=found.name,
        email=found.email,
        role=found.role,
        team=found.team.name if found.team else None,
        expires_at=found.expires_at,
    )


@router.post("/auth/invitations/{token}/accept", dependencies=[Depends(check_origin)])
def accept_invitation(
    token: str, body: AcceptInvitationIn, request: Request, response: Response, db: Db
) -> Me:
    """Sets the password, uses up the link and signs the new person in."""
    tokens = people_admin.accept(db, token, body.password, _client(request))
    _set_cookies(response, tokens)
    return Me.of(auth.load_session(db, tokens.session.id))


@router.get("/auth/registration")
def registration(db: Db) -> RegistrationOut:
    """Whether the sign-in page offers to create an account."""
    return RegistrationOut(enabled=people_admin.registration_open(db))


@router.post("/auth/register", status_code=201, dependencies=[Depends(check_origin)])
def register(body: RegisterIn, request: Request, response: Response, db: Db) -> Me:
    """Creates a junior account, only while self-registration is on (`403` otherwise)."""
    tokens = people_admin.register(db, body.name, body.email, body.password, _client(request))
    _set_cookies(response, tokens)
    return Me.of(auth.load_session(db, tokens.session.id))


# --- Password resets (slice 6.2) ---------------------------------------------------------------

FORGOT_ANSWER = (
    "If this email belongs to an active account, an administrator has been told. They will "
    "confirm it is you and give you a link to choose a new password."
)
# With email (slice 7.7). An administrator can still help those whom email cannot reach.
FORGOT_ANSWER_EMAIL = (
    "If this email belongs to an active account, a link to choose a new password is on its way. "
    "Look in your spam folder too. If nothing arrives, ask an administrator for a link."
)


@router.post("/auth/forgot-password", status_code=202, dependencies=[Depends(check_origin)])
def forgot_password(body: ForgotPasswordIn, request: Request, db: Db) -> ForgotPasswordOut:
    """The same answer whether or not the email exists. With email set up, the person gets a link;
    otherwise administrators are told in the app."""
    password_reset.request(db, body.email, _client(request))
    return ForgotPasswordOut(message=FORGOT_ANSWER_EMAIL if email.enabled() else FORGOT_ANSWER)


@router.get("/auth/password-resets/{token}")
def reset_link(token: str, db: Db) -> ResetLookupOut:
    """Who the link is for. `404 RESET_LINK_INVALID` for a used, expired or unknown link."""
    found = password_reset.find(db, token)
    return ResetLookupOut(name=found.user.name, email=found.user.email, expires_at=found.expires_at)


@router.post("/auth/password-resets/{token}", status_code=204, dependencies=[Depends(check_origin)])
def reset_password(
    token: str, body: ResetPasswordIn, request: Request, response: Response, db: Db
) -> None:
    """Sets the new password and ends every session, so the person signs in again."""
    password_reset.use(db, token, body.password, _client(request))
    _clear_cookies(response)
