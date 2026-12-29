#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later

"""MagiCP accounts and enrollment for the multi-contest CWS."""

import hmac
import ipaddress
import json
import re
import secrets
from collections.abc import Iterable
from functools import lru_cache
from importlib.resources import files
from io import BytesIO

from PIL import Image, ImageOps
from sqlalchemy import false, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import load_only
from tornado.web import HTTPError

from cms import config
from cms.db import Contest, Participation, Session, Team, User
from cms.db.user import (
    PROFILE_SOCIALS, contest_banners, portal_names, user_avatars, user_banners, user_profiles,
)
from cms.server.contest.authentication import (
    authenticate_request, login_cookie, password_proof,
    set_login_cookie,
)
from cmscommon.crypto import hash_password, validate_password
from .base import BaseHandler


PORTAL_COOKIE = "magicp_account"
AVATAR_PATH = "magicp/portal/avatar/"
MAX_AVATAR_BYTES = 2 * 1024 * 1024


class AccountError(HTTPError):
    """Only these messages may be exposed to the client."""

    def __init__(self, status: int, message: str):
        super().__init__(status)
        self.message = message


def portal_user(handler: BaseHandler) -> User | None:
    """Authenticate independently of per-contest cookies and impersonation."""
    data = handler.get_secure_cookie(
        PORTAL_COOKIE, max_age_days=config.contest_web_server.portal_cookie_duration / 86400)
    if not data:
        return None
    user_id, _, proof = data.partition(b".")
    if not user_id.isdigit() or not proof:
        return None
    user = User.get_from_id(int(user_id), handler.sql_session)
    if user is None or not hmac.compare_digest(
            proof, password_proof(user, user.password).encode()):
        return None
    return user


def avatar_urls(handler: BaseHandler, usernames: Iterable[str]) -> dict[str, str]:
    """Return URLs relative to the portal root, fetching only opaque tokens."""
    names = set(usernames)
    if not names:
        return {}
    rows = (handler.sql_session.query(User.username, user_avatars.c.token)
            .select_from(User).join(user_avatars, User.id == user_avatars.c.user_id)
            .filter(User.username.in_(names)))
    return {name: AVATAR_PATH + token for name, token in rows}


def avatar_url(handler: BaseHandler, user: User) -> str | None:
    return avatar_urls(handler, [user.username]).get(user.username)


def portal_admin_filter(session: Session):
    """Resolve configured keys by account ID once their owners change name."""
    configured = set(config.contest_web_server.portal_admins)
    if not configured:
        return false()
    names = portal_names.c
    bound = session.query(portal_names).filter(names.admin_key, names.username.in_(configured))
    return (User.id.in_(bound.with_entities(names.user_id)) |
            (User.username.in_(configured) & ~User.username.in_(bound.with_entities(names.username))))


def portal_admin_names(session: Session) -> set[str]:
    if not config.contest_web_server.portal_admins:
        return set()
    return {name for name, in session.query(User.username).filter(portal_admin_filter(session))}


def is_portal_admin(user: User | None) -> bool:
    if user is None or not config.contest_web_server.portal_admins:
        return False
    session = user.sa_session
    return (session.query(User.id).filter(User.id == user.id, portal_admin_filter(session))
            .first() is not None)


def username_available(session: Session, username: str, owner: User | None = None) -> bool:
    """Serialize claims, including case variants, until the transaction commits."""
    key = username.lower()
    session.query(func.pg_advisory_xact_lock(func.hashtext("cms.username:" + key))).scalar()
    names = portal_names.c
    active = session.query(User.id).filter(func.lower(User.username) == key)
    reserved = session.query(names.user_id).filter(func.lower(names.username) == key)
    if owner is not None:
        active = active.filter(User.id != owner.id)
        reserved = reserved.filter(names.user_id != owner.id)
    if active.first() or reserved.first():
        return False
    for admin in config.contest_web_server.portal_admins:
        if admin.lower() == key:
            # A configured name is never claimable, even before its first login.
            if owner is None:
                return False
            if owner.username != admin and not session.query(names.user_id).filter(
                    names.username == admin, names.user_id == owner.id, names.admin_key).first():
                return False
    return True


def public_fields(handler: BaseHandler, user: User) -> dict:
    banner = (handler.sql_session.query(user_banners.c.preset, user_banners.c.token)
              .filter(user_banners.c.user_id == user.id).one_or_none())
    record = (handler.sql_session.query(user_profiles)
              .filter(user_profiles.c.user_id == user.id).one_or_none())
    return {
        "username": user.username,
        "admin": is_portal_admin(user),
        "avatar": avatar_url(handler, user),
        "banner": {"preset": banner.preset, "token": banner.token} if banner else None,
        "bio": (record.bio or "") if record else "",
        "socials": {name: getattr(record, name) for name in PROFILE_SOCIALS
                    if record and getattr(record, name)},
    }


def account_data(handler: BaseHandler, user: User | None) -> dict | None:
    """Private fields for the account owner only."""
    if user is None:
        return None
    return {
        **public_fields(handler, user),
        "id": user.id,
        "firstName": user.first_name, "lastName": user.last_name,
        "email": user.email or "",
    }


def _thumbnail(image: Image.Image) -> bytes:
    """Store only a static, square PNG with no source metadata."""
    thumb = ImageOps.fit(image.convert("RGBA"), (256, 256), method=Image.Resampling.LANCZOS)
    thumb.info.clear()
    output = BytesIO()
    thumb.save(output, format="PNG")
    return output.getvalue()


@lru_cache(maxsize=12)
def _preset_avatar(index: int) -> bytes:
    sheet = files("cms.server.contest").joinpath("static", "magicp", "avatars.webp")
    row, col = divmod(index, 4)
    with sheet.open("rb") as source, Image.open(source) as image:
        width, height = image.width // 4, image.height // 3
        return _thumbnail(image.crop((col * width, row * height,
                                      (col + 1) * width, (row + 1) * height)))


def _uploaded_image(data: bytes) -> Image.Image:
    if len(data) > MAX_AVATAR_BYTES:
        raise AccountError(413, "L’immagine non può superare 2 MB.")
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 16_000_000 or max(image.size) > 8192:
                raise AccountError(413, "Riduci la risoluzione dell’immagine.")
            if getattr(image, "is_animated", False):
                raise AccountError(400, "Scegli un’immagine non animata.")
            return ImageOps.exif_transpose(image)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise AccountError(400, "Scegli un file PNG, JPEG o WebP valido.") from None


def _password_matches(user: User | None, password: str) -> bool:
    if user is None or not password:
        return False
    try:
        return validate_password(user.password, password)
    except ValueError:
        # A malformed or disabled CMS credential cannot be used to log in.
        return False


def clear_contest_sessions(handler: BaseHandler, keep: User | None = None):
    # A previous account may still be logged in to a contest on this
    # browser. Keep ongoing contests open only for the same user.
    names = [name.removesuffix("_login") for name in handler.request.cookies
             if name.endswith("_login")]
    if names:
        for name, in handler.sql_session.query(Contest.name).filter(Contest.name.in_(names)):
            key = name + "_login"
            if keep is not None:
                try:
                    username, _, _, admin = json.loads(handler.get_secure_cookie(key) or b"null")
                    if not admin and username == keep.username:
                        continue
                except (ValueError, TypeError):
                    pass
            handler.clear_cookie(key)


class AccountHandler(BaseHandler):
    """Form POSTs use Tornado's normal XSRF validation."""

    def prepare(self):
        super().prepare()
        self.set_header("Cache-Control", "private, no-store")

    def write_error(self, status_code, **kwargs):
        exc = kwargs.get("exc_info")
        if exc and isinstance(exc[1], AccountError):
            message = exc[1].message
        elif status_code == 403:
            message = "Ricarica la pagina e riprova."
        else:
            message = "Impossibile completare la richiesta."
        self.set_header("Cache-Control", "private, no-store")
        self.write({"error": message})

    def require_user(self) -> User:
        user = portal_user(self)
        if user is None:
            raise AccountError(401, "Sessione scaduta. Accedi di nuovo.")
        return user

    def sign_in(self, user: User):
        clear_contest_sessions(self, keep=user)
        proof = password_proof(user, user.password)
        set_login_cookie(self, PORTAL_COOKIE, f"{user.id}.{proof}".encode(),
                         duration=config.contest_web_server.portal_cookie_duration)
        self.write({"user": account_data(self, user)})

    def profile_fields(self) -> dict:
        first = self.get_body_argument("firstName", "")
        last = self.get_body_argument("lastName", "")
        email = self.get_body_argument("email", "")
        if not (1 <= len(first) <= 50 and 1 <= len(last) <= 50):
            raise AccountError(400, "Inserisci nome e cognome, massimo 50 caratteri ciascuno.")
        if email and (len(email) > 50 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
            raise AccountError(400, "Inserisci un indirizzo email valido, massimo 50 caratteri.")
        return {"first_name": first, "last_name": last, "email": email or None}

    def new_username(self) -> str:
        username = self.get_body_argument("username", "", strip=False)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", username):
            raise AccountError(400, "Usa da 1 a 50 lettere latine, numeri, trattini o underscore.")
        return username

    def new_password(self) -> str:
        password = self.get_body_argument("password", "", strip=False)
        if not 8 <= len(password) <= 50 or len(password.encode()) > 72:
            raise AccountError(400, "Usa da 8 a 50 caratteri per la password, massimo 72 byte.")
        if password.strip() != password:
            raise AccountError(400, "La password non può iniziare o finire con uno spazio.")
        return hash_password(password)

    def selected_contest(self) -> Contest:
        from .training_contest import TRAINING_CONTEST

        name = self.get_body_argument("contest", "")
        contest = self.sql_session.query(Contest).filter_by(name=name).one_or_none()
        if contest is None or contest.main_group is None or name == TRAINING_CONTEST:
            raise AccountError(404, "Gara non disponibile.")
        return contest


class AccountLoginHandler(AccountHandler):
    def post(self):
        username = self.get_body_argument("username", "")
        password = self.get_body_argument("password", "", strip=False)
        user = self.sql_session.query(User).filter_by(username=username).one_or_none()
        if not _password_matches(user, password):
            raise AccountError(401, "Nome utente o password non validi.")
        self.sign_in(user)


class AccountRegisterHandler(AccountHandler):
    def post(self):
        from .training_contest import enroll_training_users

        if not config.contest_web_server.portal_registration:
            raise AccountError(403, "La creazione di nuovi account è disabilitata.")
        username = self.new_username()
        if not username_available(self.sql_session, username):
            raise AccountError(409, "Nome utente già in uso.")
        fields = self.profile_fields()
        user = User(username=username, password=self.new_password(), **fields)
        self.sql_session.add(user)
        try:
            self.sql_session.flush()
            enroll_training_users(self.sql_session, user.id)
            self.sql_session.commit()
        except IntegrityError:
            self.sql_session.rollback()
            raise AccountError(409, "Nome utente già in uso.") from None
        self.sign_in(user)


class AccountLogoutHandler(AccountHandler):
    def post(self):
        self.clear_cookie(PORTAL_COOKIE)
        clear_contest_sessions(self)
        self.write({"user": None})


class ProfileHandler(AccountHandler):
    def public_changes(self) -> dict:
        # Older clients omit public fields. Only overwrite explicitly sent ones.
        changes = {}
        bio = self.get_body_argument("bio", None)
        if bio is not None:
            bio = bio.replace("\r\n", "\n").replace("\r", "\n")
            if len(bio) > 500:
                raise AccountError(400, "La bio può contenere al massimo 500 caratteri.")
            changes["bio"] = bio or None
        for name in PROFILE_SOCIALS:
            handle = self.get_body_argument(name, None)
            if handle is None:
                continue
            if handle:
                handle = handle.removeprefix("@")
                if not re.fullmatch(r"[\w.-]{1,50}", handle) or handle in (".", ".."):
                    raise AccountError(400, f"Inserisci solo lo username {name}, "
                                       "senza link o spazi, massimo 50 caratteri.")
            changes[name] = handle or None
        return changes

    def post(self):
        user = self.require_user()
        changes = self.public_changes()
        for field, value in self.profile_fields().items():
            setattr(user, field, value)
        if changes:
            statement = insert(user_profiles).values(user_id=user.id, **changes)
            self.sql_session.execute(statement.on_conflict_do_update(
                index_elements=[user_profiles.c.user_id], set_=changes))
        self.sql_session.commit()
        self.write({"user": account_data(self, user)})


class PublicProfileHandler(AccountHandler):
    def get(self, username: str):
        from .portal_profile import on_live_board, profile_statistics

        user = (self.sql_session.query(User).options(load_only(User.username))
                .filter_by(username=username).one_or_none())
        if user is None:
            raise AccountError(404, "Profilo non disponibile.")
        fields = public_fields(self, user)
        stats = profile_statistics(self.sql_session, user, self.timestamp, self.service.standings_cache)
        # Don't reveal the identity of a hidden member in a private installation.
        if (stats["competitions"]["rank"] is None and stats["training"]["rank"] is None
                and not (fields["bio"] or fields["socials"]) and portal_user(self) != user
                and not on_live_board(self.sql_session, user, self.timestamp)):
            raise AccountError(404, "Profilo non disponibile.")
        viewer = portal_user(self)
        if viewer and viewer != user:
            from .portal_events import relationships
            fields["friendship"] = relationships(self.sql_session, viewer).get(user.id)
        self.write({**fields, **stats})


class UsernameHandler(AccountHandler):
    def post(self):
        user = self.require_user()
        username = self.new_username()
        current = self.get_body_argument("currentPassword", "", strip=False)
        if not _password_matches(user, current):
            raise AccountError(403, "La password attuale non è corretta.")
        session = self.sql_session
        # A concurrent rename or password change may have invalidated this login.
        session.refresh(user, with_for_update=True)
        if portal_user(self) is None:
            raise AccountError(401, "Sessione scaduta. Accedi di nuovo.")
        if username == user.username:
            raise AccountError(400, "Scegli un nome diverso da quello attuale.")
        if not username_available(session, username, user):
            raise AccountError(409, "Nome utente già in uso o riservato.")
        previous = user.username
        admin_key = previous in config.contest_web_server.portal_admins
        try:
            # Keep the old public name unavailable to other accounts. An admin
            # binding only grants access while its key remains in portal_admins.
            claim = insert(portal_names).values(
                username=previous, user_id=user.id, admin_key=admin_key)
            session.execute(claim.on_conflict_do_update(
                index_elements=[portal_names.c.username],
                set_={"admin_key": portal_names.c.admin_key | admin_key},
                where=portal_names.c.user_id == user.id))
            user.username = username
            # A return to a previous username must not revive its portal cookies.
            if len(current.encode()) <= 72:
                user.password = hash_password(current)
            session.commit()
        except IntegrityError:
            session.rollback()
            raise AccountError(409, "Nome utente già in uso o riservato.") from None
        self.sign_in(user)


class PasswordHandler(AccountHandler):
    def post(self):
        user = self.require_user()
        current = self.get_body_argument("currentPassword", "", strip=False)
        if not _password_matches(user, current):
            raise AccountError(403, "La password attuale non è corretta.")
        user.password = self.new_password()
        self.sql_session.commit()
        self.sign_in(user)


class AvatarHandler(AccountHandler):
    def post(self):
        user = self.require_user()
        preset = self.get_body_argument("preset", None)
        if preset is not None and not re.fullmatch(r"[0-9]|1[01]", preset):
            raise AccountError(400, "Seleziona un avatar della galleria.")
        if self.get_body_argument("remove", "") == "1":
            self.sql_session.execute(user_avatars.delete().where(
                user_avatars.c.user_id == user.id))
        else:
            if preset is not None:
                image = _preset_avatar(int(preset))
            else:
                uploads = self.request.files.get("avatar", [])
                if len(uploads) != 1:
                    raise AccountError(400, "Scegli un’immagine per il profilo.")
                image = _thumbnail(_uploaded_image(uploads[0].body))
            fields = {"token": secrets.token_hex(16), "image": image}
            statement = insert(user_avatars).values(user_id=user.id, **fields)
            self.sql_session.execute(statement.on_conflict_do_update(
                index_elements=[user_avatars.c.user_id], set_=fields))
        self.sql_session.commit()
        self.write({"user": account_data(self, user)})


class BannerHandler(AccountHandler):
    def post(self):
        if not is_portal_admin(self.require_user()):
            raise AccountError(403, "Solo gli amministratori possono modificare i banner.")
        self.save_banner(contest_banners, contest_banners.c.contest_id, self.selected_contest().id)

    def save_banner(self, table, owner, owner_id):
        mode = self.get_body_argument("mode", "")
        uploads = self.request.files.get("banner", [])
        if mode == "auto" and not uploads:
            self.sql_session.execute(table.delete().where(owner == owner_id))
        else:
            fields = {"preset": None, "token": None, "image": None}
            if mode in {str(i) for i in range(12)} and not uploads:
                fields["preset"] = int(mode)
            elif mode == "upload" and len(uploads) == 1:
                image = _uploaded_image(uploads[0].body).convert("RGBA")
                image.thumbnail((1600, 1200), Image.Resampling.LANCZOS)
                image.info.clear()
                output = BytesIO()
                image.save(output, "WEBP", quality=88)
                fields.update(token=secrets.token_hex(16), image=output.getvalue())
            else:
                raise AccountError(400, "Seleziona un banner o carica un’immagine.")
            statement = insert(table).values({owner: owner_id, **fields})
            self.sql_session.execute(statement.on_conflict_do_update(
                index_elements=[owner], set_=fields))
        self.sql_session.commit()
        self.write({"saved": True})


class ProfileBannerHandler(BannerHandler):
    def post(self):
        self.save_banner(user_banners, user_banners.c.user_id, self.require_user().id)


class BannerImageHandler(BaseHandler):
    table = contest_banners

    def get(self, token: str):
        data = (self.sql_session.query(self.table.c.image)
                .filter(self.table.c.token == token).scalar())
        if data is None:
            raise HTTPError(404)
        self.set_header("Content-Type", "image/webp")
        self.set_header("X-Content-Type-Options", "nosniff")
        self.set_header("Cache-Control", "public, max-age=3600")
        self.finish(data)


class ProfileBannerImageHandler(BannerImageHandler):
    table = user_banners


class AvatarImageHandler(AccountHandler):
    def get(self, token: str):
        data = (self.sql_session.query(user_avatars.c.image)
                .filter(user_avatars.c.token == token).scalar())
        if data is None:
            raise HTTPError(404)
        self.set_header("Content-Type", "image/png")
        self.set_header("X-Content-Type-Options", "nosniff")
        self.set_header("Cache-Control", "private, max-age=300")
        self.finish(data)


class EnrollmentHandler(AccountHandler):
    def enroll(self, contest: Contest, user: User):
        team = None
        if self.sql_session.query(Team.id).first() is not None:
            code = self.get_body_argument("team", "")
            team = self.sql_session.query(Team).filter_by(code=code).one_or_none()
            if team is None:
                raise AccountError(400, "Scegli una squadra valida.")
        self.sql_session.add(Participation(
            user=user, contest=contest, group=contest.main_group, team=team))
        try:
            self.sql_session.commit()
        except IntegrityError:
            self.sql_session.rollback()
            raise AccountError(409, "Utente già iscritto a questa gara.") from None
        self.write({"joined": True})


class EnrollHandler(EnrollmentHandler):
    """Assign an existing CMS user, even when self-registration is closed."""

    def post(self):
        from .portal_events import available, lock_event, team_size

        if not is_portal_admin(self.require_user()):
            raise AccountError(403, "Solo i responsabili possono iscrivere altri utenti.")
        contest = self.selected_contest()
        lock_event(self.sql_session, contest)
        if team_size(self.sql_session, contest) > 1:
            raise AccountError(403, "Accetta la squadra dalla lista delle iscrizioni.")
        if self.timestamp > contest.main_group.stop:
            raise AccountError(403, "Il gruppo principale della gara ha terminato la prova.")
        username = self.get_body_argument("username", "")
        if not username:
            raise AccountError(400, "Inserisci il nome utente.")
        user = self.sql_session.query(User).filter_by(username=username).one_or_none()
        if user is None:
            raise AccountError(404, "Nome utente non trovato.")
        available(self.sql_session, contest, user)
        self.enroll(contest, user)


class EnterHandler(AccountHandler):
    def enter_contest(self, user: User, contest: Contest) -> bool:
        name = contest.name + "_login"
        # Treat the portal session only as proof of the global password.
        # The same CWS checks still enforce IP policy, hidden participants,
        # authentication methods and contest-specific credentials.
        try:
            address = ipaddress.ip_address(self.request.remote_ip)
        except ValueError:
            raise AccountError(403, "Indirizzo IP non valido.") from None
        participation, cookie, _ = authenticate_request(
            self.sql_session, contest, self.timestamp,
            login_cookie(user, user.password, self.timestamp), None, address)
        entered = participation is not None and participation.user_id == user.id
        if entered and cookie is not None and participation.password is not None:
            entered = False
        if entered and cookie is not None:
            set_login_cookie(self, name, cookie)
        else:
            self.clear_cookie(name)
        return entered

    def post(self):
        user = self.require_user()
        self.write({"entered": self.enter_contest(user, self.selected_contest())})


PORTAL_ACCOUNT_HANDLERS = [
    (r"/magicp/portal/login", AccountLoginHandler),
    (r"/magicp/portal/register", AccountRegisterHandler),
    (r"/magicp/portal/logout", AccountLogoutHandler),
    (r"/magicp/portal/profile", ProfileHandler),
    (r"/magicp/portal/profile/([A-Za-z0-9_-]+)", PublicProfileHandler),
    (r"/magicp/portal/username", UsernameHandler),
    (r"/magicp/portal/password", PasswordHandler),
    (r"/magicp/portal/banner", BannerHandler),
    (r"/magicp/portal/profile-banner", ProfileBannerHandler),
    (r"/magicp/portal/profile-banner/([a-f0-9]{32})", ProfileBannerImageHandler),
    (r"/magicp/portal/banner/([a-f0-9]{32})", BannerImageHandler),
    (r"/magicp/portal/avatar", AvatarHandler),
    (r"/" + AVATAR_PATH + r"([a-f0-9]{32})", AvatarImageHandler),
    (r"/magicp/portal/enroll", EnrollHandler),
    (r"/magicp/portal/enter", EnterHandler),
]
