#!/usr/bin/env python3

# Contest Management System - http://cms-dev.github.io/
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Live standings shared by the contest overview, ranking and position indicator."""

from dataclasses import dataclass, replace
from itertools import groupby
from time import monotonic

from gevent.lock import Semaphore
from sqlalchemy import and_, case

from cms.db import Contest, Participation, Submission, SubmissionResult, Task, Token, User
from cms.db.user import applications, contest_medals, roster
from cms.grading.scoring import aggregate_task_score
from cmscommon.constants import SCORE_MODE_MAX_SUBTASK


MEDALS = ("gold", "silver", "bronze", "mention")


@dataclass
class Standing:
    username: str
    scores: list[float]
    total: float
    rank: int = 0
    team: str | None = None
    members: tuple[str, ...] = ()
    medal: str | None = None

    @property
    def names(self):
        return self.members or (self.username,)


@dataclass
class Standings:
    tasks: list[str]
    rows: list[Standing]
    positions: dict[str, int]

    def for_user(self, username):
        return next((row for row in self.rows if username in row.names), None)


def final_standings(contest: Contest, board: Standings) -> Standings:
    awards = dict(contest.sa_session.query(User.username, contest_medals.c.medal)
                  .select_from(Participation).join(Participation.user)
                  .join(contest_medals, contest_medals.c.participation_id == Participation.id)
                  .filter(Participation.contest_id == contest.id, ~Participation.hidden).all())
    return rank_by_medals(board, awards)


def rank_by_medals(board: Standings, awards: dict[str, str]) -> Standings:
    """Apply published tie-breaks without mutating the cached scoring result."""
    if not awards:
        return board

    ranked = []
    for _, tied in groupby(board.rows, key=lambda row: row.total):
        # Preserve the first place of each score group. Every distinct award
        # inside it advances one place, regardless of how many share it.
        rank = len(ranked) + 1
        groups = {medal: [] for medal in (*MEDALS, None)}
        for row in tied:
            groups[awards.get(row.username)].append(row)
        for medal, peers in groups.items():
            if peers:
                ranked.extend(replace(row, medal=medal, rank=rank) for row in peers)
                rank += 1
    return Standings(board.tasks, ranked, {name: row.rank for row in ranked for name in row.names})


def _entrants(contest: Contest):
    return (contest.sa_session.query(Participation.id, User.username)
            .join(Participation.user)
            .filter(Participation.contest_id == contest.id, ~Participation.hidden)
            .all())


def compute_standings(contest: Contest, public: bool) -> Standings:
    session = contest.sa_session
    tasks = contest.tasks
    entrants = _entrants(contest)

    score = SubmissionResult.public_score if public else SubmissionResult.score
    details = SubmissionResult.public_score_details if public else SubmissionResult.score_details
    # Only per-subtask maxima need the potentially large score details. Keep
    # unscored submissions in the sequence for the last-submission score mode.
    results = (session.query(Submission.participation_id, Submission.task_id, score,
                             case([(Task.score_mode == SCORE_MODE_MAX_SUBTASK, details)]),
                             Token.id.isnot(None))
               .select_from(Submission)
               .join(Submission.participation).join(Submission.task)
               .outerjoin(SubmissionResult, and_(
                   SubmissionResult.submission_id == Submission.id,
                   SubmissionResult.dataset_id == Task.active_dataset_id,
                   SubmissionResult.filter_scored()))
               .outerjoin(Submission.token)
               .filter(Participation.contest_id == contest.id, ~Participation.hidden,
                       Task.contest_id == contest.id, Submission.official)
               .order_by(Submission.participation_id, Submission.task_id,
                         Submission.timestamp, Submission.id)
               .yield_per(256))
    tasks_by_id = {task.id: task for task in tasks}
    points_by_task = {}
    for key, attempts in groupby(results, key=lambda row: (row[0], row[1])):
        task = tasks_by_id.get(key[1])
        if task is not None:
            points_by_task[key] = aggregate_task_score(task, [row[2:] for row in attempts])

    teams = dict(session.query(Participation.id, applications.c.team_name)
                 .select_from(Participation)
                 .join(roster, roster.c.user_id == Participation.user_id)
                 .join(applications, applications.c.id == roster.c.application_id)
                 .filter(Participation.contest_id == contest.id, applications.c.contest_id == contest.id,
                         applications.c.approved, applications.c.team_name.isnot(None),
                         roster.c.confirmed).all())
    rows = []
    squads = {}
    for entrant_id, username in entrants:
        scores = [points_by_task.get((entrant_id, task.id), 0.0) for task in tasks]
        team = teams.get(entrant_id)
        if team:
            squads.setdefault(team, []).append((username, scores))
        else:
            rows.append(Standing(username, scores, round(sum(scores), contest.score_precision)))
    for team, players in squads.items():
        names = tuple(sorted(name for name, _ in players))
        scores = [max(column) for column in zip(*(values for _, values in players))]
        rows.append(Standing(names[0], scores, round(sum(scores), contest.score_precision),
                             team=team, members=names))
    rows.sort(key=lambda row: (-row.total, row.username))
    for index, row in enumerate(rows):
        if index and row.total == rows[index - 1].total:
            row.rank = rows[index - 1].rank
        else:
            row.rank = index + 1
    return Standings([task.name for task in tasks], rows,
                     {name: row.rank for row in rows for name in row.names})


class StandingsCache:
    """Keep plain values between requests, never a database session or ORM row."""

    # Match the portal's live poll interval across all concurrent viewers.
    REFRESH_SECONDS = 5

    def __init__(self):
        self.refresh_lock = Semaphore()
        self.entries: dict[tuple[int, bool], tuple[float, Standings]] = {}

    def get_for_archive(self, contest: Contest, public: bool) -> Standings:
        """Do not publish cached names after a visibility or roster change."""
        key = (contest.id, public)
        cached = self.entries.get(key)
        if cached is not None and cached[0] > monotonic():
            visible = {username for _, username in _entrants(contest)}
            if visible != cached[1].positions.keys():
                self.entries.pop(key, None)
        return self.get(contest, public)

    def get(self, contest: Contest, public: bool) -> Standings:
        now = monotonic()
        key = (contest.id, public)
        cached = self.entries.get(key)
        if cached is not None and cached[0] > now:
            return cached[1]

        # Multiple contestants may refresh together at a scoring update.
        with self.refresh_lock:
            now = monotonic()
            cached = self.entries.get(key)
            if cached is not None and cached[0] > now:
                return cached[1]
            self.entries = {k: v for k, v in self.entries.items() if v[0] > now}
            standings = compute_standings(contest, public)
            self.entries[key] = (monotonic() + self.REFRESH_SECONDS, standings)
            return standings
