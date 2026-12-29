# SPDX-License-Identifier: AGPL-3.0-or-later

"""MagiCP tournaments, applications, social inbox and contest awards."""

from datetime import datetime, timezone
import json
import re

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from cms.db import Contest, Group, Participation, Team, User
from cms.db.user import applications, contest_medals, friendships, roster, tournaments
from cms.server.contest.authentication import registration_open
from cms.server.contest.standings import MEDALS, compute_standings, final_standings
from .portal_account import AccountError, AccountHandler, avatar_urls, is_portal_admin
from .training_contest import TRAINING_CONTEST


a = applications.c
r = roster.c
f = friendships.c


def team_size(session, contest):
    return session.query(tournaments.c.team_size).filter(tournaments.c.contest_id == contest.id).scalar() or 1


def lock_event(session, contest):
    # Serialize roster changes, including two competing invitation acceptances.
    session.query(Contest.id).filter_by(id=contest.id).with_for_update().one()


def member_of(session, contest_id, user_id):
    return (session.query(a.id).join(roster, r.application_id == a.id)
            .filter(a.contest_id == contest_id, r.user_id == user_id, r.confirmed)
            .scalar())


def available(session, contest, user):
    if (member_of(session, contest.id, user.id) is not None or
            session.query(Participation.id).filter_by(contest_id=contest.id, user_id=user.id).first()):
        raise AccountError(409, f"{user.username} ha già un’iscrizione per questa gara.")


def clear_invites(session, contest_id, user_id):
    session.execute(roster.delete().where(
        (r.user_id == user_id) & ~r.confirmed &
        r.application_id.in_(session.query(a.id).filter(a.contest_id == contest_id))))


def requests_for(session, *, contest_id=None, user_id=None):
    query = (session.query(a.id, a.contest_id, a.captain_id, a.team_name, a.approved,
                           r.user_id, r.confirmed, r.seen, User.username)
             .select_from(applications).join(roster, r.application_id == a.id)
             .join(User, User.id == r.user_id))
    if contest_id is not None:
        query = query.filter(a.contest_id == contest_id, ~a.approved)
    if user_id is not None:
        query = query.filter(a.id.in_(session.query(r.application_id).filter(r.user_id == user_id)))
    items = {}
    for row in query.order_by(a.id.desc(), (r.user_id == a.captain_id).desc(), User.username):
        item = items.setdefault(row.id, {
            "id": row.id, "contestId": row.contest_id, "team": row.team_name,
            "approved": row.approved, "members": [], "ready": True,
        })
        if row.user_id == row.captain_id:
            item["captain"] = row.username
        if row.user_id == user_id:
            item.update(confirmed=row.confirmed, seen=row.seen)
        item["members"].append({"username": row.username, "confirmed": row.confirmed})
        item["ready"] &= row.confirmed
    for item in items.values():
        if item["team"] and len(item["members"]) < 2:
            item["ready"] = False
    return list(items.values())


def relationships(session, user):
    pairs = session.query(friendships).filter(or_(f.first_id == user.id, f.second_id == user.id))
    return {(pair.second_id if pair.first_id == user.id else pair.first_id):
            "friends" if pair.accepted else "sent" if pair.sender_id == user.id else "received"
            for pair in pairs}


def event_catalog(session, user, admin):
    sizes = dict(session.query(tournaments.c.contest_id, tournaments.c.team_size).all())
    pending = dict(session.query(a.contest_id, func.count()).filter(~a.approved)
                   .group_by(a.contest_id).all()) if admin else {}
    mine = {}
    if user:
        for item in requests_for(session, user_id=user.id):
            if item["confirmed"]:
                mine[item["contestId"]] = item
    return sizes, pending, mine


def inbox_count(session, user, now):
    if user is None:
        return 0
    friends = session.query(friendships).filter(~f.accepted, f.sender_id != user.id,
                                               or_(f.first_id == user.id, f.second_id == user.id)).count()
    invitations = (session.query(r.application_id).select_from(roster)
                   .join(applications, a.id == r.application_id)
                   .join(Contest, Contest.id == a.contest_id).join(Contest.main_group)
                   .filter(r.user_id == user.id, or_(
                       a.approved & ~r.seen,
                       ~r.confirmed & Contest.allow_registration & (Group.stop >= now))))
    return friends + invitations.count()


class EventHandler(AccountHandler):
    def admin(self):
        if not is_portal_admin(self.require_user()):
            raise AccountError(403, "Operazione riservata agli amministratori.")

    def event(self):
        contest = self.selected_contest()
        lock_event(self.sql_session, contest)
        if self.timestamp > contest.main_group.stop:
            raise AccountError(403, "Questa gara è terminata.")
        return contest

    def save(self, **data):
        try:
            self.sql_session.commit()
        except IntegrityError:
            self.sql_session.rollback()
            raise AccountError(409, "Dati già presenti. Ricarica e riprova.") from None
        self.write(data or {"saved": True})

    def number(self, key):
        value = self.get_body_argument(key, "")
        if not re.fullmatch(r"[1-9][0-9]{0,8}", value):
            raise AccountError(400, "Valore numerico non valido.")
        return int(value)


class TournamentHandler(EventHandler):
    def post(self):
        self.admin()
        session = self.sql_session
        size = self.number("size")
        if size > 100:
            raise AccountError(400, "Scegli un massimo di 100 partecipanti per squadra.")
        enabled = self.get_body_argument("registration", "") == "open"
        if self.get_body_argument("contest", ""):
            contest = self.event()
            if size != team_size(session, contest):
                if (session.query(a.id).filter(a.contest_id == contest.id).first()
                        or session.query(Participation.id).filter_by(contest_id=contest.id).first()):
                    raise AccountError(409, "Il formato è bloccato perché ci sono già iscrizioni.")
                session.execute(tournaments.delete().where(tournaments.c.contest_id == contest.id))
            else:
                size = 1  # The existing setting is unchanged.
            contest.allow_registration = enabled
        else:
            title = self.get_body_argument("title", "")
            code = self.get_body_argument("code", "")
            if (not 1 <= len(title) <= 120 or not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", code)
                    or code.lower() in {TRAINING_CONTEST.lower(), "static", "magicp", "docs"}):
                raise AccountError(400, "Controlla il titolo e il codice della gara.")
            try:
                start, stop = [datetime.fromisoformat(self.get_body_argument(field))
                               .astimezone(timezone.utc).replace(tzinfo=None)
                               for field in ("start", "stop")]
            except (ValueError, OverflowError):
                raise AccountError(400, "Controlla le date della gara.") from None
            if stop <= max(start, self.timestamp):
                raise AccountError(400, "La fine deve essere futura e successiva all’inizio.")
            group = Group(name="Magistri", start=start, stop=stop)
            contest = Contest(name=code, description=title, groups=[group], main_group=group,
                              timezone="Europe/Rome", allow_registration=enabled,
                              languages=["C++20 / g++", "Python 3 / CPython", "Java / JDK"])
            session.add(contest)
            try:
                session.flush()
            except IntegrityError:
                session.rollback()
                raise AccountError(409, "Codice gara già utilizzato.") from None
        if size > 1:
            session.execute(tournaments.insert().values(contest_id=contest.id, team_size=size))
        self.save(contestId=contest.id)


def invite(session, contest, application_id, names):
    names = [name.strip() for name in names.split(",") if name.strip()]
    existing = session.query(roster).filter(r.application_id == application_id).count()
    if not names or existing + len(names) > team_size(session, contest):
        raise AccountError(400, "Controlla il numero di compagni da invitare.")
    users = session.query(User).filter(User.username.in_(names)).all()
    if len(users) != len(names):
        raise AccountError(400, "Controlla gli username. Uno è ripetuto o inesistente.")
    for user in users:
        available(session, contest, user)
        if session.query(r.user_id).filter(r.application_id == application_id, r.user_id == user.id).first():
            raise AccountError(409, "Invito già inviato.")
        session.execute(roster.insert().values(application_id=application_id, user_id=user.id,
                                               confirmed=False))


class JoinHandler(EventHandler):
    def post(self):
        user = self.require_user()
        contest = self.event()
        session = self.sql_session
        if not registration_open(contest, self.timestamp):
            raise AccountError(403, "Le iscrizioni alla gara sono chiuse.")
        available(session, contest, user)
        team = None
        affiliation = None
        if team_size(session, contest) > 1:
            team = self.get_body_argument("teamName", "")
            if not 1 <= len(team) <= 48:
                raise AccountError(400, "Inserisci il nome della squadra.")
            if session.query(a.id).filter(a.contest_id == contest.id,
                                          func.lower(a.team_name) == team.lower()).first():
                raise AccountError(409, "Nome squadra già utilizzato in questa gara.")
        elif session.query(Team.id).first():
            affiliation = session.query(Team.id).filter_by(code=self.get_body_argument("team", "")).scalar()
            if not affiliation:
                raise AccountError(400, "Scegli una squadra valida.")
        clear_invites(session, contest.id, user.id)
        app_id = session.execute(applications.insert().values(
            contest_id=contest.id, captain_id=user.id, team_name=team,
            affiliation_id=affiliation)).inserted_primary_key[0]
        session.execute(roster.insert().values(application_id=app_id, user_id=user.id, confirmed=True))
        if team:
            invite(session, contest, app_id, self.get_body_argument("invitees", ""))
        self.save(pending=True, application=app_id)


class ApplicationHandler(EventHandler):
    def get(self, contest_id):
        self.admin()
        self.write({"requests": requests_for(self.sql_session, contest_id=int(contest_id))})

    def post(self, contest_id=None):
        user = self.require_user()
        contest = self.event()
        session = self.sql_session
        action = self.get_body_argument("action", "")
        app_id = self.number("application")
        app = session.query(applications).filter(a.id == app_id, a.contest_id == contest.id,
                                                 ~a.approved).one_or_none()
        if app is None:
            raise AccountError(409, "Richiesta non più in attesa.")
        members = session.query(roster).filter(r.application_id == app_id).all()
        own = next((member for member in members if member.user_id == user.id), None)
        captain = app.captain_id == user.id
        if action == "approve":
            self.admin()
            if (not all(m.confirmed for m in members)
                    or (app.team_name and len(members) < 2)):
                raise AccountError(409, "La squadra deve essere completa e confermata.")
            for member in members:
                session.add(Participation(user=User.get_from_id(member.user_id, session),
                                          contest=contest, group=contest.main_group,
                                          team=Team.get_from_id(app.affiliation_id, session)
                                          if app.affiliation_id else None))
            session.execute(applications.update().where(a.id == app_id).values(approved=True))
        elif action == "cancel" and captain:
            session.execute(applications.delete().where(a.id == app_id))
        elif action == "leave" and own and not captain:
            session.execute(roster.delete().where((r.application_id == app_id) & (r.user_id == user.id)))
        elif action == "revoke" and captain:
            target = session.query(User.id).filter_by(username=self.get_body_argument("username")).scalar()
            session.execute(roster.delete().where((r.application_id == app_id) &
                                                  (r.user_id == target) & ~r.confirmed))
        elif action in ("invite", "accept") and app.team_name:
            if not registration_open(contest, self.timestamp):
                raise AccountError(403, "Le iscrizioni sono chiuse.")
            if action == "invite" and captain:
                invite(session, contest, app_id, self.get_body_argument("invitees", ""))
            elif action == "accept" and own and not own.confirmed:
                available(session, contest, user)
                session.execute(roster.update().where((r.application_id == app_id) &
                                                      (r.user_id == user.id)).values(confirmed=True))
                clear_invites(session, contest.id, user.id)
            else:
                raise AccountError(403, "Invito non disponibile.")
        else:
            raise AccountError(403, "Azione non consentita.")
        self.save()


class InboxHandler(EventHandler):
    def get(self):
        user = self.require_user()
        session = self.sql_session
        states = relationships(session, user)
        people = (session.query(User.id, User.username).filter(User.id.in_(states))
                  .order_by(User.username).all())
        avatars = avatar_urls(self, (p.username for p in people))
        self.write({
            "people": [{"username": name, "avatar": avatars.get(name), "state": states[uid]}
                       for uid, name in people],
            "requests": requests_for(session, user_id=user.id),
        })

    def post(self):
        user = self.require_user()
        session = self.sql_session
        approved = session.query(a.id).filter(a.approved, a.id <= self.number("through"))
        session.execute(roster.update().where((r.user_id == user.id) &
                                              r.application_id.in_(approved)).values(seen=True))
        self.save()


class FriendshipHandler(EventHandler):
    def post(self):
        user = self.require_user()
        session = self.sql_session
        username = self.get_body_argument("username", "")
        other = session.query(User).filter_by(username=username).one_or_none()
        if not other or other == user:
            raise AccountError(400, "Inserisci il nome di un altro utente.")
        first, second = sorted((user.id, other.id))
        pair = (f.first_id == first) & (f.second_id == second)
        link = session.query(friendships).filter(pair).with_for_update().one_or_none()
        action = self.get_body_argument("action", "")
        if action == "send" and not link:
            try:
                session.execute(friendships.insert().values(
                    first_id=first, second_id=second, sender_id=user.id))
            except IntegrityError:
                session.rollback()
                raise AccountError(409, "Richiesta già inviata.") from None
        elif action == "accept" and link and link.sender_id == other.id and not link.accepted:
            session.execute(friendships.update().where(pair).values(accepted=True))
        elif action == "remove" and link:
            session.execute(friendships.delete().where(pair))
        else:
            raise AccountError(409, "Controlla le richieste nella pagina Amici.")
        self.save()


class MedalHandler(EventHandler):
    def post(self):
        from .portal_archive import published_mode

        self.admin()
        contest = self.selected_contest()
        session = self.sql_session
        lock_event(session, contest)
        mode = published_mode(contest, self.timestamp)
        if not mode:
            raise AccountError(403, "Le medaglie si assegnano sulla classifica finale pubblicata.")
        try:
            awards = json.loads(self.get_body_argument("awards", ""))
        except ValueError:
            raise AccountError(400, "Elenco medaglie non valido.") from None
        board = final_standings(contest, compute_standings(contest, public=mode == "public"))
        if not isinstance(awards, list) or len(awards) != len(board.rows):
            raise AccountError(409, "Classifica cambiata. Ricarica la pagina.")
        ids = dict(session.query(User.username, Participation.id).select_from(Participation)
                   .join(Participation.user).filter(Participation.contest_id == contest.id,
                                                     ~Participation.hidden).all())
        records = []
        for award, row in zip(awards, board.rows):
            if (not isinstance(award, dict) or award.get("names") != list(row.names)
                    or award.get("rank") != row.rank):
                raise AccountError(409, "Classifica cambiata. Ricarica la pagina.")
            medal = award.get("medal")
            if medal not in (*MEDALS, ""):
                raise AccountError(400, "Medaglia non valida.")
            if medal:
                records.extend({"participation_id": ids[name], "medal": medal} for name in row.names)
        session.execute(contest_medals.delete().where(contest_medals.c.participation_id.in_(list(ids.values()))))
        if records:
            session.execute(contest_medals.insert(), records)
        self.save()


PORTAL_EVENT_HANDLERS = [
    (r"/magicp/portal/tournament", TournamentHandler),
    (r"/magicp/portal/join", JoinHandler),
    (r"/magicp/portal/applications/([1-9][0-9]{0,9})", ApplicationHandler),
    (r"/magicp/portal/applications", ApplicationHandler),
    (r"/magicp/portal/inbox", InboxHandler),
    (r"/magicp/portal/friendship", FriendshipHandler),
    (r"/magicp/portal/medals", MedalHandler),
]
