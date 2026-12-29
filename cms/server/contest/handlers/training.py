# SPDX-License-Identifier: AGPL-3.0-or-later

"""MagiCP practice statistics, leaderboard and collaborative problem tags."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from math import isfinite
import re
import unicodedata

from sqlalchemy import func
from sqlalchemy.orm import aliased, joinedload

from cms.db import (
    Contest, Dataset, Participation, Session, Submission, SubmissionResult,
    Task, Testcase, User,
)
from cms.db.user import training_problems, training_tags
from cms.server.contest.standings import StandingsCache
from .base import BaseHandler
from .portal_account import (
    AccountError, AccountHandler, avatar_urls, is_portal_admin, portal_admin_filter, portal_user,
)
from .portal_archive import (
    EXPERT, TIERS, account_tier, competition_totals, contest_totals, eligible_sources, medal_counts,
)
from .training_contest import TRAINING_CONTEST, training_roster


def difficulty(participants: int, solved: int) -> int:
    """Use every visible trainee, with two virtual solves and two non-solves."""
    return 1 + (10 * (participants - solved + 2)) // (participants + 4)


def _published_tasks(session: Session, now: datetime):
    """Only serve copies, including those whose original task was deleted.

    Check the original contest deadline again in case it was extended
    after publication.
    """
    source = aliased(Task)
    event = aliased(Contest)
    totals = contest_totals(session)
    return (
        session.query(Task, event.description)
        .join(Task.contest)
        .join(training_problems, training_problems.c.task_id == Task.id)
        .outerjoin(source, source.id == training_problems.c.source_task_id)
        .outerjoin(event, event.id == source.contest_id)
        .outerjoin(totals, totals.c.contest_id == event.id)
        .filter(Contest.name == TRAINING_CONTEST, Task.active_dataset_id.isnot(None),
                source.contest_id.is_(None) | (totals.c.deadline < now))
    )


def published_task_ids(session: Session, now: datetime):
    """Subquery used to apply the same visibility rules in the native CWS."""
    return _published_tasks(session, now).with_entities(Task.id)


def _scores(session: Session, task_ids: list[int]) -> dict[int, dict[str, float]]:
    """One best scored submission per visible trainee per active dataset."""
    best = defaultdict(dict)
    if not task_ids:
        return best
    results = (
        session.query(Submission.task_id, User.username, func.max(SubmissionResult.score))
        .select_from(Submission)
        .join(Submission.participation)
        .join(Participation.user)
        .join(Submission.task)
        .join(Submission.results)
        .filter(Submission.task_id.in_(task_ids), Submission.official,
                Participation.contest_id == Task.contest_id, ~Participation.hidden,
                SubmissionResult.dataset_id == Task.active_dataset_id,
                SubmissionResult.filter_scored())
        .group_by(Submission.task_id, User.username)
    )
    for task_id, username, score in results:
        if isfinite(score):
            best[task_id][username] = max(score, 0.0)
    return best


def _maximum(task: Task) -> float | None:
    """Use the actual CMS score plugin, never assume a task is out of 100."""
    try:
        maximum = round(task.active_dataset.score_type_object.max_score, task.score_precision)
    except (ValueError, KeyError, TypeError, ArithmeticError):
        # A misconfigured score type cannot invalidate unrelated rankings.
        return None
    return maximum if isfinite(maximum) and maximum > 0 else None


def _points(score: float, maximum: float, value: int) -> int:
    if score >= maximum:
        return value
    # Avoid rounding down a whole point due to binary representation.
    return int(Decimal(str(score)) * value / Decimal(str(maximum)))


def _entrant(name: str, contest_points: float, admin: bool) -> dict:
    return {
        "username": name, "rank": None, "points": 0, "solved": 0, "attempted": 0,
        "admin": admin,
        "tier": account_tier(contest_points), "contestPoints": contest_points, "badges": [],
    }


def training_data(session: Session, user: User | None, now: datetime,
                  cache: StandingsCache | None = None, *,
                  contest_points: dict[str, float] | None = None) -> dict:
    """Recalculate credit as problem difficulty changes, without storing totals."""
    # Score plugins require the task precision and public testcase flags.
    # Eager-load just these fields, never input or expected output files.
    tasks = (_published_tasks(session, now)
             .options(joinedload(Task.active_dataset)
                      .load_only(Dataset.task_id, Dataset.score_type,
                                 Dataset.score_type_parameters)
                      .selectinload(Dataset.testcases)
                      .load_only(Testcase.codename, Testcase.public))
             .order_by(Task.id.desc()).all())
    ids = [task.id for task, _ in tasks]
    best = _scores(session, ids)
    roster = (training_roster(session).add_columns(portal_admin_filter(session))
              .filter(Participation.hidden.isnot(True)).all())
    if contest_points is None:
        contest_points = {}
        if user or roster:
            contest_points, _, _ = competition_totals(session, now, cache or StandingsCache())
    tags = defaultdict(list)
    if ids:
        for task_id, tag in (session.query(training_tags.c.task_id, training_tags.c.tag)
                             .filter(training_tags.c.task_id.in_(ids))
                             .order_by(training_tags.c.tag)):
            tags[task_id].append(tag)

    problems = []
    entrants = {name: _entrant(name, contest_points.get(name, 0), admin) for name, admin in roster}
    hard_solves = set()
    for task, source in tasks:
        maximum = _maximum(task)
        scores = {name: round(score, task.score_precision)
                  for name, score in best[task.id].items() if name in entrants} if maximum else {}
        solved = {name for name, score in scores.items() if score >= maximum}
        level = difficulty(len(entrants), len(solved))
        value = 100 * level
        earned = 0
        for name, score in scores.items():
            entry = entrants[name]
            points = _points(score, maximum, value)
            entry["attempted"] += 1
            entry["points"] += points
            if name in solved:
                entry["solved"] += 1
                if level >= 8:
                    hard_solves.add(name)
            if user and name == user.username:
                earned = points
        problems.append({
            "id": task.id, "name": task.name, "title": task.title,
            "source": source, "difficulty": level, "tags": tags[task.id],
            "participantCount": len(entrants), "attemptedCount": len(scores),
            "solvedCount": len(solved),
            "points": value, "earned": earned, "maxScore": maximum,
            "score": scores.get(user.username) if user else None,
            "solved": user is not None and user.username in solved,
        })

    ranking = sorted(entrants.values(), key=lambda row: (-row["points"], row["username"]))
    previous = None
    for index, row in enumerate(ranking, 1):
        points = row["points"]
        if points != previous:
            rank = index
            previous = points
        row["rank"] = rank
        row["badges"] = [badge for threshold, badge in (
            (1, "Primo AC"), (5, "Cinquina"), (25, "Maratoneta"), (100, "Centenario"),
        ) if row["solved"] >= threshold]
        if row["username"] in hard_solves:
            row["badges"].append("Fuoriclasse")

    me = None
    if user:
        me = entrants.get(user.username) or _entrant(
            user.username, contest_points.get(user.username, 0), is_portal_admin(user))
    admin = bool(me and me["admin"])
    return {
        "problems": problems, "ranking": ranking, "participantCount": len(entrants),
        "me": me, "admin": admin,
        "canTag": admin or bool(me and me["contestPoints"] >= EXPERT),
        "tiers": [{"name": name, "points": points} for name, points in TIERS],
    }


class TrainingHandler(BaseHandler):
    def get(self):
        self.set_header("Cache-Control", "private, no-store")
        user = portal_user(self)
        data = training_data(self.sql_session, user, self.timestamp, self.service.standings_cache)
        entries = data["ranking"]
        if data["me"] and data["me"]["rank"] is None:
            entries = [*entries, data["me"]]
        avatars = avatar_urls(self, (entry["username"] for entry in entries))
        counts = medal_counts(self.sql_session, self.timestamp, (entry["username"] for entry in entries))
        for entry in entries:
            entry["avatar"] = avatars.get(entry["username"])
            if entry["username"] in counts:
                entry["medalCounts"] = counts[entry["username"]]
        data["sources"] = []
        if data["admin"]:
            data["sources"] = [{
                "id": task.id, "name": task.name, "title": task.title,
                "source": task.contest.description,
            } for task in eligible_sources(self.sql_session, self.timestamp)]
        self.write(data)


class TagHandler(AccountHandler):
    def post(self):
        user = self.require_user()
        raw_id = self.get_body_argument("taskId", "")
        action = self.get_body_argument("action", "")
        raw = unicodedata.normalize("NFC", self.get_body_argument("tag", ""))
        tag = " ".join(raw.casefold().split())
        if not re.fullmatch(r"[1-9][0-9]{0,9}", raw_id) or action not in ("add", "remove"):
            raise AccountError(400, "Richiesta non valida.")
        if not re.fullmatch(r"[^\W_][\w +.#'-]{0,31}", tag):
            raise AccountError(400, "Il tag deve iniziare con una lettera o un numero e avere al massimo 32 caratteri.")
        # Never rely on the client to report its rank. Recheck it against
        # current CMS scores on each edit, including removal.
        session = self.sql_session
        if not is_portal_admin(user):
            scores, _, _ = competition_totals(session, self.timestamp, self.service.standings_cache)
            if scores.get(user.username, 0) < EXPERT:
                raise AccountError(403, "Per modificare i tag servono 1.500 punti gara (Esperto).")
        task_id = int(raw_id)
        if (task_id > 2_147_483_647 or
                published_task_ids(session, self.timestamp).filter(Task.id == task_id).first() is None):
            raise AccountError(404, "Problema non disponibile.")
        # Serialize concurrent edits before checking the per-task limit.
        key = training_problems.c.task_id
        if session.query(key).filter(key == task_id).with_for_update().scalar() is None:
            raise AccountError(404, "Problema non disponibile.")
        column = training_tags.c.tag
        match = training_tags.c.task_id == task_id
        tags = {name for name, in session.query(column).filter(match)}
        if action == "add" and tag not in tags:
            if len(tags) >= 12:
                raise AccountError(409, "Il problema ha già 12 tag.")
            session.execute(training_tags.insert().values(task_id=task_id, tag=tag))
            tags.add(tag)
        elif action == "remove" and tag in tags:
            session.execute(training_tags.delete().where(match & (column == tag)))
            tags.remove(tag)
        session.commit()
        self.write({"tags": sorted(tags)})


TRAINING_HANDLERS = [
    (r"/magicp/portal/training", TrainingHandler),
    (r"/magicp/portal/tags", TagHandler),
]
