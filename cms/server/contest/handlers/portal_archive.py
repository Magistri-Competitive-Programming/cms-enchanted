# Contest Management System - http://cms-dev.github.io/
# SPDX-License-Identifier: AGPL-3.0-or-later

"""MagiCP's multi-contest catalog, live standings and published archive."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from sqlalchemy import case, func
from sqlalchemy.orm import aliased, contains_eager, joinedload, selectinload

from cms import config
from cms.db import Contest, Group, Participation, Session, Task, Team, User
from cms.db.user import contest_banners, contest_medals, training_problems
from cms.server.contest.authentication import registration_open
from cms.server.contest.phase_management import compute_actual_phase
from cms.server.contest.standings import Standing, StandingsCache, final_standings, rank_by_medals
from .base import BaseHandler
from .portal_account import account_data, avatar_urls, is_portal_admin, portal_admin_names, portal_user
from .portal_events import event_catalog, inbox_count
from .training_contest import TRAINING_CONTEST


EXPERT = 1500
TIERS = (
    ("Novizio", 0), ("Apprendista", 400), ("Esperto", EXPERT),
    ("Maestro", 3500), ("Arcimago", 7000), ("Leggenda", 12000),
)


def account_tier(contest_points: float) -> str:
    """A single account tier follows the sum of published contest results."""
    return next((name for name, threshold in reversed(TIERS)
                 if contest_points >= threshold), TIERS[0][0])


def contest_totals(session: Session, contest_id: int | None = None):
    """Fetch visible entrant count and last possible official deadline.

    As in compute_actual_phase, clip personal time windows to the group's
    bounds before adding delays and extensions. An unstarted personal timer
    never extends the group deadline. PostgreSQL's greatest ignores nulls, so
    even a group with no participants holds publication until its stop time.
    """
    intended_stop = case([
        (Group.per_user_time.is_(None), Group.stop),
        (Participation.starting_time.isnot(None),
         func.least(Group.stop, func.greatest(
             Group.start, Participation.starting_time + Group.per_user_time))),
    ])
    personal_stop = intended_stop + Participation.delay_time + Participation.extra_time
    groups = (
        session.query(
            Group.contest_id,
            func.count(Participation.id).filter(~Participation.hidden).label("entrants"),
            func.max(func.greatest(Group.stop, personal_stop)).label("deadline"),
        )
        .select_from(Group)
        .outerjoin(Group.participations)
        .group_by(Group.contest_id)
    )
    if contest_id is not None:
        groups = groups.filter(Group.contest_id == contest_id)
    return groups.subquery()


def _contests(session: Session, contest_id: int | None = None):
    totals = contest_totals(session, contest_id)
    return (
        session.query(Contest, totals.c.entrants, totals.c.deadline)
        .join(totals, totals.c.contest_id == Contest.id)
        .filter(Contest.name != TRAINING_CONTEST)
        .options(joinedload(Contest.main_group, innerjoin=True))
    )


def contest_ended(contest: Contest, now: datetime) -> bool:
    """All groups have stopped, regardless of the archive visibility policy."""
    if (contest.name == TRAINING_CONTEST or contest.main_group is None
            or now <= contest.main_group.stop):
        return False
    totals = contest_totals(contest.sa_session, contest.id)
    deadline = contest.sa_session.query(totals.c.deadline).scalar()
    return deadline is not None and now > deadline


def eligible_sources(session: Session, now: datetime) -> list[Task]:
    """Admin-only training candidates, excluding previously copied tasks."""
    totals = contest_totals(session)
    return (session.query(Task)
            .join(Task.contest)
            .join(totals, totals.c.contest_id == Contest.id)
            .outerjoin(training_problems, training_problems.c.source_task_id == Task.id)
            .filter(Contest.name != TRAINING_CONTEST, Contest.main_group_id.isnot(None),
                    Task.active_dataset_id.isnot(None),
                    totals.c.deadline < now, training_problems.c.task_id.is_(None))
            .options(contains_eager(Task.contest).joinedload(Contest.main_group))
            .order_by(totals.c.deadline.desc(), Contest.id, Task.num, Task.id)
            .all())


def _problems(session: Session, published_ids: list[int]) -> dict[int, list[dict]]:
    """Keep the original task title and score column after copying to training."""
    by_contest = defaultdict(list)
    if published_ids:
        copy = aliased(Task)
        records = (
            session.query(Task.contest_id, Task.id, Task.name, Task.title, copy.name)
            .select_from(Task)
            .outerjoin(training_problems, training_problems.c.source_task_id == Task.id)
            .outerjoin(copy, copy.id == training_problems.c.task_id)
            .filter(Task.contest_id.in_(published_ids))
            .order_by(Task.contest_id, Task.num, Task.id)
        )
        for contest_id, task_id, name, title, training_name in records:
            by_contest[contest_id].append({
                "id": task_id, "name": name, "title": title, "trainingName": training_name,
            })
    return by_contest


def archive_mode() -> str:
    """Keep live scoring policy independent from publication after the event."""
    settings = config.contest_web_server
    if not settings.public_archive or settings.ranking_mode == "disabled":
        return "disabled"
    return "official" if settings.archive_official_scores else settings.ranking_mode


def _ranking_mode(contest: Contest, now: datetime, deadline: datetime) -> str:
    """Never use the archive override before the last personal deadline."""
    if now < contest.main_group.start:
        return "disabled"
    if now <= deadline:
        return config.contest_web_server.ranking_mode
    return archive_mode()


def published_mode(contest: Contest, now: datetime) -> str | None:
    """Keep archived results consistent inside the participant workspace."""
    mode = archive_mode()
    return mode if mode != "disabled" and contest_ended(contest, now) else None


def _window(contest: Contest, participation: Participation | None, now: datetime):
    """Only show a personal schedule to the user it belongs to."""
    group = participation.group if participation else contest.main_group
    start, stop = group.start, group.stop
    if participation:
        _, _, _, actual_start, actual_stop = compute_actual_phase(
            now, start, stop, None, None, group.per_user_time,
            participation.starting_time, participation.delay_time,
            participation.extra_time)
        if actual_start is not None:
            return actual_start, actual_stop, actual_stop - actual_start
    duration = stop - start
    if group.per_user_time is not None:
        duration = min(duration, group.per_user_time)
    return start, stop, duration


def catalog(session: Session, user: User | None, now: datetime) -> list[dict]:
    """Read the whole catalog in a fixed number of queries, without scoring."""
    cols = contest_banners.c
    banners = {cid: {"preset": preset, "token": token}
               for cid, preset, token in session.query(cols.contest_id, cols.preset, cols.token)}
    task_counts = dict(session.query(Task.contest_id, func.count(Task.id))
                       .group_by(Task.contest_id).all())
    admin = is_portal_admin(user)
    sizes, pending, mine = event_catalog(session, user, admin)
    registrations = {}
    medals = {}
    if user is not None:
        entries = (session.query(Participation).filter(Participation.user_id == user.id)
                   .options(joinedload(Participation.group)))
        registrations = {p.contest_id: p for p in entries}
        medals = dict(session.query(Participation.contest_id, contest_medals.c.medal)
                      .join(contest_medals, contest_medals.c.participation_id == Participation.id)
                      .filter(Participation.user_id == user.id, ~Participation.hidden).all())

    contests = []
    records = _contests(session).all()
    published_ids = [contest.id for contest, _, deadline in records
                     if config.contest_web_server.public_archive and now > deadline]
    problems = _problems(session, published_ids)
    for contest, entrants, deadline in records:
        registration = registrations.get(contest.id)
        start, stop, duration = _window(contest, registration, now)
        mode = _ranking_mode(contest, now, deadline)
        contests.append({
            "id": contest.id,
            "name": contest.name,
            "title": contest.description or contest.name,
            "start": start.isoformat() + "Z",
            "end": stop.isoformat() + "Z",
            "duration": int(duration.total_seconds()),
            "status": "upcoming" if now < start else "live" if now <= stop else "ended",
            "participants": entrants,
            "tasks": task_counts.get(contest.id, 0),
            "problems": problems.get(contest.id, []),
            "registered": registration is not None,
            "teamSize": sizes.get(contest.id, 1),
            "application": mine.get(contest.id),
            "pendingCount": pending.get(contest.id, 0),
            "medal": medals.get(contest.id) if mode != "disabled" and now > deadline else None,
            "registrationOpen": registration_open(contest, now),
            "banner": banners.get(contest.id),
            "canEnroll": admin and now <= contest.main_group.stop,
            "rankingMode": mode,
            "standingsAvailable": mode != "disabled",
            "standingsLive": mode != "disabled" and now <= deadline,
        })
    return sorted(contests, key=lambda c: (c["start"], c["id"]), reverse=True)


class PortalCatalogHandler(BaseHandler):
    def get(self):
        self.set_header("Cache-Control", "private, no-store")
        user = portal_user(self)
        contests = catalog(self.sql_session, user, self.timestamp)
        account = account_data(self, user)
        if user is not None and account is not None:
            # Only load boards that can contribute to this account's tier.
            published = [c["id"] for c in contests if c["registered"]
                         and c["standingsAvailable"] and not c["standingsLive"]]
            scores = {}
            if published:
                scores, _, _, _ = competition_results(
                    self.sql_session, self.timestamp, self.service.standings_cache,
                    contest_ids=published)
            account["tier"] = account_tier(scores.get(user.username, 0))
        teams = []
        if is_portal_admin(user) or any(c["registrationOpen"] for c in contests):
            teams = [{"code": t.code, "name": t.name}
                     for t in self.sql_session.query(Team).order_by(Team.name)]
        self.write({
            "now": self.timestamp.isoformat() + "Z",
            "user": account,
            "registrationEnabled": config.contest_web_server.portal_registration,
            "rankingMode": archive_mode(),
            "contests": contests,
            "teams": teams,
            "notifications": inbox_count(self.sql_session, user, self.timestamp),
        })


def _column(index: int) -> str:
    """Anonymous problem labels A, B, ..., Z, AA, AB, ..."""
    prefix = _column(index // 26 - 1) if index >= 26 else ""
    return prefix + chr(ord("A") + index % 26)


def medal_counts(session: Session, now: datetime, usernames) -> dict[str, dict[str, int]]:
    """Only count awards from a user's visible, published contest history."""
    names = set(usernames)
    if not names or archive_mode() == "disabled":
        return {}
    totals = contest_totals(session)
    medal = contest_medals.c.medal
    counts = defaultdict(dict)
    records = (session.query(User.username, medal, func.count())
               .select_from(Participation)
               .join(Participation.user).join(Participation.contest)
               .join(contest_medals, contest_medals.c.participation_id == Participation.id)
               .join(totals, totals.c.contest_id == Contest.id)
               .filter(User.username.in_(names), ~Participation.hidden, Contest.name != TRAINING_CONTEST,
                       Contest.main_group_id.isnot(None), totals.c.deadline < now)
               .group_by(User.username, medal))
    for name, kind, count in records:
        counts[name][kind] = count
    return counts


def _write_board(handler: BaseHandler, board_id: int | str, mode: str, live: bool,
                 precision: int, columns: list[str], rows: list[Standing],
                 problems: list[dict], events: dict[str, int] | None = None):
    """Keep the same response and five-person preview for both scoreboards."""
    count = len(rows)
    best = [max(values) for values in zip(*(row.scores for row in rows))]
    page = 1
    if handler.get_query_argument("view", "") == "preview":
        raw_page = handler.get_query_argument("page", "1")
        if not (raw_page.isdecimal() and len(raw_page) <= 9 and int(raw_page) > 0):
            handler.set_status(400)
            handler.write({"error": "Numero di pagina non valido."})
            return
        page = min(int(raw_page), max(1, (count + 4) // 5))
        rows = rows[(page - 1) * 5:page * 5]
    avatars = avatar_urls(handler, (row.username for row in rows))
    admins = portal_admin_names(handler.sql_session)
    counts = medal_counts(handler.sql_session, handler.timestamp,
                          (name for row in rows for name in row.names))
    entries = []
    for row in rows:
        entry = {
            "rank": row.rank,
            "username": row.username,
            "admin": row.username in admins,
            "avatar": avatars.get(row.username),
            "scores": row.scores,
            "total": row.total,
        }
        if row.team:
            entry.update(team=row.team, members=list(row.names), admin=False, avatar=None)
            entry["memberMedals"] = [counts.get(name, {}) for name in row.names]
        elif row.username in counts:
            entry["medalCounts"] = counts[row.username]
        if row.medal:
            entry["medal"] = row.medal
        if events is not None:
            entry["events"] = events[row.username]
            entry["tier"] = account_tier(row.total)
        entries.append(entry)
    handler.write({
        "id": board_id,
        "live": live,
        "rankingMode": mode,
        "count": count,
        "page": page,
        "precision": precision,
        "tasks": columns,
        "problems": problems,
        "best": best,
        "rows": entries,
    })


def _write_display(handler: BaseHandler, contest: Contest, mode: str, live: bool,
                   rows: list[Standing]):
    """Use the public schedule even if the viewer has a personal time window."""
    handler.write({
        "id": contest.id,
        "name": contest.name,
        "title": contest.description or contest.name,
        "start": contest.main_group.start.isoformat() + "Z",
        "end": contest.main_group.stop.isoformat() + "Z",
        "now": handler.timestamp.isoformat() + "Z",
        "live": live,
        "rankingMode": mode,
        "rows": [{"rank": row.rank, "name": row.team or row.username, "total": row.total}
                 for row in rows[:5]],
    })


class PortalStandingsHandler(BaseHandler):
    def get(self, contest_id: str):
        self.set_header("Cache-Control", "no-store")
        display = self.get_query_argument("view", "") == "display"
        record = _contests(self.sql_session, int(contest_id)).one_or_none()
        mode = (_ranking_mode(record[0], self.timestamp, record.deadline)
                if record is not None else "disabled")
        if mode == "disabled":
            if display and record is not None:
                _write_display(self, record[0], mode, False, [])
                return
            self.set_status(404)
            self.write({"error": "Classifica non disponibile."})
            return

        contest = record[0]
        live = self.timestamp <= record.deadline
        standings = self.service.standings_cache.get_for_archive(
            contest, public=mode == "public")
        if not live:
            standings = final_standings(contest, standings)
        if display:
            _write_display(self, contest, mode, live, standings.rows)
            return
        columns = [_column(i) for i in range(len(standings.tasks))] if live else standings.tasks
        problems = [] if live else _problems(self.sql_session, [contest.id]).get(contest.id, [])
        _write_board(self, contest.id, mode, live, contest.score_precision,
                     columns, standings.rows, problems)


def competition_totals(session: Session, now: datetime, cache: StandingsCache
                       ) -> tuple[dict[str, float], dict[str, int], int]:
    """Share one definition of contest points across rankings and privileges."""
    points, events, precision, _ = competition_results(session, now, cache)
    return points, events, precision


def competition_results(session: Session, now: datetime, cache: StandingsCache,
                        username: str | None = None, *, contest_ids: list[int] | None = None
                        ) -> tuple[dict[str, float], dict[str, int], int, list[dict]]:
    """Optionally collect one user's public history in the same ranking pass."""
    mode = archive_mode()
    if mode == "disabled":
        return {}, {}, 0, []

    totals = contest_totals(session)
    query = (session.query(Contest)
             .join(Contest.main_group)
             .join(totals, totals.c.contest_id == Contest.id)
             .filter(Contest.name != TRAINING_CONTEST, totals.c.deadline < now))
    if contest_ids is not None:
        query = query.filter(Contest.id.in_(contest_ids))
    contests = query.options(
        contains_eager(Contest.main_group),
        selectinload(Contest.tasks).load_only(Task.name, Task.score_mode, Task.score_precision),
    ).all()
    if not contests:
        return {}, {}, 0, []

    # Check all rosters in one query so hidden participants immediately
    # lose their contribution even if the corresponding board is cached.
    visible = defaultdict(set)
    awards = defaultdict(dict)
    participants = (session.query(Participation.contest_id, User.username, contest_medals.c.medal)
                    .select_from(Participation).join(Participation.user)
                    .outerjoin(contest_medals, contest_medals.c.participation_id == Participation.id)
                    .filter(Participation.contest_id.in_([c.id for c in contests]),
                            ~Participation.hidden))
    for contest_id, name, medal in participants:
        visible[contest_id].add(name)
        if medal:
            awards[contest_id][name] = medal

    # Sum each rounded CMS score exactly. Keeping only the running totals
    # avoids building a dense user-by-contest matrix for sparse attendance.
    scores = defaultdict(Decimal)
    events = defaultdict(int)
    history = []
    for contest in contests:
        board = cache.get(contest, public=mode == "public")
        if board.positions.keys() != visible[contest.id]:
            board = cache.get_for_archive(contest, public=mode == "public")
        if username in board.positions:
            board = rank_by_medals(board, awards[contest.id])
        for row in board.rows:
            for name in row.names:
                scores[name] += Decimal(str(row.total))
                events[name] += 1
            if username in row.names:
                history.append({
                    "id": contest.id, "title": contest.description or contest.name,
                    "date": contest.main_group.start.isoformat() + "Z",
                    "participants": len(board.rows), "rank": row.rank, "points": row.total,
                    "team": row.team,
                    "medal": row.medal,
                })

    precision = max(contest.score_precision for contest in contests)
    history.sort(key=lambda result: (result["date"], result["id"]), reverse=True)
    return {name: float(score) for name, score in scores.items()}, events, precision, history


class PortalCompetitionsHandler(BaseHandler):
    """Only cumulative results. The separate contest archive retains task details."""

    def get(self):
        self.set_header("Cache-Control", "no-store")
        scores, events, precision = competition_totals(
            self.sql_session, self.timestamp, self.service.standings_cache)
        rows = [Standing(name, [], score) for name, score in scores.items()]
        rows.sort(key=lambda row: (-row.total, row.username))
        for i, row in enumerate(rows):
            row.rank = rows[i - 1].rank if i and rows[i - 1].total == row.total else i + 1

        _write_board(self, "competitions", archive_mode(), False, precision, [], rows, [], events)


PORTAL_ARCHIVE_HANDLERS = [
    (r"/magicp/portal/catalog", PortalCatalogHandler),
    (r"/magicp/portal/competitions", PortalCompetitionsHandler),
    (r"/magicp/portal/standings/([1-9][0-9]{0,9})", PortalStandingsHandler),
]
