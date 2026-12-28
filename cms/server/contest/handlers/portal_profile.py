# SPDX-License-Identifier: AGPL-3.0-or-later

"""Public MagiCP profiles derive their statistics from the visible leaderboards."""

from datetime import datetime, timedelta

from sqlalchemy import func

from cms import config
from cms.db import Contest, Group, Participation, Session, Submission, Task, User
from cms.db.user import contest_medals
from cms.server.contest.standings import StandingsCache
from .portal_archive import account_tier, competition_results, contest_totals
from .training import training_data
from .training_contest import TRAINING_CONTEST


def on_live_board(session: Session, user: User, now: datetime) -> bool:
    """Keep live standings links usable even before the first published event."""
    if config.contest_web_server.ranking_mode == "disabled":
        return False
    totals = contest_totals(session)
    return (session.query(Contest.id)
            .join(Contest.main_group)
            .join(totals, totals.c.contest_id == Contest.id)
            .join(Participation, Participation.contest_id == Contest.id)
            .filter(Contest.name != TRAINING_CONTEST, Group.start <= now,
                    totals.c.deadline >= now, Participation.user_id == user.id,
                    ~Participation.hidden).first() is not None)


def _activity(session: Session, user: User, now: datetime,
              contest_ids: list[int], training_ids: list[int]) -> list[dict]:
    """Count official submissions by UTC day, without exposing tasks or solutions."""
    if not contest_ids and not training_ids:
        return []
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=364)
    day = func.date(Submission.timestamp)
    rows = (session.query(day, func.count(Submission.id))
            .select_from(Submission)
            .join(Submission.participation)
            .join(Submission.task)
            .filter(Participation.user_id == user.id, ~Participation.hidden, Submission.official,
                    Participation.contest_id == Task.contest_id,
                    Submission.timestamp >= start, Submission.timestamp <= now,
                    Task.contest_id.in_(contest_ids) | Task.id.in_(training_ids))
            .group_by(day).order_by(day))
    return [{"date": date.isoformat(), "count": count} for date, count in rows]


def profile_statistics(session: Session, user: User, now: datetime, cache: StandingsCache) -> dict:
    points, _, _, history = competition_results(session, now, cache, user.username)
    medals = dict(session.query(Participation.contest_id, contest_medals.c.medal)
                  .join(contest_medals, contest_medals.c.participation_id == Participation.id)
                  .filter(Participation.user_id == user.id, ~Participation.hidden).all())
    for race in history:
        if race["id"] in medals:
            race["medal"] = medals[race["id"]]
    score = points.get(user.username, 0)
    rank = None
    if user.username in points:
        rank = 1 + sum(other > score for other in points.values())
    data = training_data(session, user, now, cache, contest_points=points)
    me = data["me"]
    levels = [{"difficulty": number, "solved": 0, "total": 0} for number in range(1, 11)]
    for problem in data["problems"]:
        level = levels[problem["difficulty"] - 1]
        level["total"] += 1
        level["solved"] += int(problem["solved"])

    return {
        "today": now.date().isoformat(),
        "tier": account_tier(score),
        "tiers": data["tiers"],
        "competitions": {
            "points": score, "rank": rank, "count": len(history), "participants": len(points),
        },
        "training": {
            "points": me["points"], "rank": me["rank"], "participants": len(data["ranking"]),
            "solved": me["solved"], "attempted": me["attempted"], "total": len(data["problems"]),
            "badges": me["badges"], "byDifficulty": levels,
        },
        "history": history,
        "activity": _activity(session, user, now, [item["id"] for item in history],
                              [problem["id"] for problem in data["problems"]]),
    }
