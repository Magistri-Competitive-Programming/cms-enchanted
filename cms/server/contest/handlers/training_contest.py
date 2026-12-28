# SPDX-License-Identifier: AGPL-3.0-or-later

"""Publish independent copies of completed problems to the training CWS."""

import re
from datetime import datetime

from sqlalchemy import and_, func, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import contains_eager

from cms import TOKEN_MODE_DISABLED, config
from cms.db import Contest, Group, Participation, Session, Task, User
from cms.db.user import training_problems
from cmscommon.constants import SCORE_MODE_MAX
from .portal_account import AccountError, AccountHandler, EnterHandler


TRAINING_CONTEST = "magicp_training"


def training_roster(session: Session):
    """Include new accounts even before an external import is reconciled.

    Only the dedicated training contest opts in. A single-contest install
    or an empty portal must not publish the CMS user directory.
    """
    return (session.query(User.username)
            .select_from(Contest)
            .join(User, true())
            .outerjoin(Participation, and_(Participation.contest_id == Contest.id,
                                           Participation.user_id == User.id))
            .filter(Contest.name == TRAINING_CONTEST, Contest.main_group_id.isnot(None)))


def enroll_training_users(session: Session, user_id: int | None = None):
    """Fill missing memberships without overwriting hidden flags, groups or restrictions."""
    if user_id is not None:
        # A concurrent first publication must see this registration or vice versa.
        session.query(func.pg_advisory_xact_lock_shared(func.hashtext("cms.magicp_training"))).scalar()
    missing = (training_roster(session)
               .with_entities(User.id, Contest.id, Contest.main_group_id)
               .filter(Participation.id.is_(None)))
    if user_id is not None:
        missing = missing.filter(User.id == user_id)
    session.execute(insert(Participation.__table__).from_select(
        ["user_id", "contest_id", "group_id"], missing.statement
    ).on_conflict_do_nothing(index_elements=["contest_id", "user_id"]))


def visible_training(session: Session, now: datetime, task_name: str | None = None) -> Contest | None:
    """Keep the native CWS task list in sync with the training catalog.

    An organizer may extend a source event after a problem was published.
    Filter here even for existing sessions and direct statement URLs.
    """
    from .training import published_task_ids

    query = (session.query(Contest)
             .filter(Contest.name == TRAINING_CONTEST)
             .outerjoin(Task, and_(Task.contest_id == Contest.id,
                                   Task.id.in_(published_task_ids(session, now))))
             .options(contains_eager(Contest.tasks))
             .order_by(Task.num))
    if task_name is not None:
        query = query.filter(Task.name == task_name)
    return query.one_or_none()


def _training_contest(session: Session) -> Contest:
    contest = session.query(Contest).filter_by(name=TRAINING_CONTEST).one_or_none()
    if contest is None:
        group = Group(name="Allenamento")
        contest = Contest(
            name=TRAINING_CONTEST, description="Allenamento MagiCP",
            timezone="Europe/Rome", allow_registration=False, allow_questions=False,
            token_mode=TOKEN_MODE_DISABLED, languages=[], groups=[group], main_group=group)
        session.add(contest)
    elif contest.main_group is None:
        raise AccountError(409, "Configura il gruppo principale dell’allenamento.")
    return contest


def _training_name(session: Session, source: Task) -> str:
    # CMS task names are globally unique, including unattached tasks.
    base = source.name + "_training"
    name = base
    suffix = 1
    while session.query(Task.id).filter_by(name=name).first() is not None:
        suffix += 1
        name = f"{base}_{suffix}"
    return name


def _clone_task(session: Session, source: Task, contest: Contest) -> Task:
    """Clone CMS metadata and reference the same immutable file digests.

    Submissions, user tests, scores and tokens belong to the original event.
    Training has unlimited attempts and shows the best full submission score.
    """
    task = source.clone()
    task.name = _training_name(session, source)
    task.num = None  # The contest's ordering_list assigns the new position.
    task.allowed_languages = list(source.get_allowed_languages() or [])
    contest.languages = list(dict.fromkeys([*contest.languages, *task.allowed_languages]))
    task.token_mode = TOKEN_MODE_DISABLED
    task.score_mode = SCORE_MODE_MAX
    task.max_submission_number = None
    task.max_user_test_number = None
    task.statements = {key: value.clone() for key, value in source.statements.items()}
    task.attachments = {key: value.clone() for key, value in source.attachments.items()}
    contest.tasks.append(task)
    for original in source.datasets:
        dataset = original.clone()
        task.datasets.append(dataset)
        dataset.clone_from(original, clone_results=False)
        # Public marks affect score visibility in CMS. Only the cloned data
        # changes, and evaluation input/output files stay on the grader.
        for testcase in dataset.testcases.values():
            testcase.public = True
        if original is source.active_dataset:
            task.active_dataset = dataset
    session.flush()
    session.execute(training_problems.insert().values(
        task_id=task.id, source_task_id=source.id))
    return task


def publish_problem(session: Session, source_id: int, now: datetime) -> tuple[str, bool]:
    """Publish at most once, even across concurrent CWS shards."""
    from .portal_archive import contest_ended

    # Serialize first-time contest creation and allocation of task numbers.
    # PostgreSQL releases this lock automatically at commit or rollback.
    session.query(func.pg_advisory_xact_lock(func.hashtext("cms.magicp_training"))).scalar()
    source = Task.get_from_id(source_id, session)
    if source is None or source.contest is None or source.contest.name == TRAINING_CONTEST:
        raise AccountError(404, "Problema non disponibile.")
    if not contest_ended(source.contest, now):
        raise AccountError(409, "La gara è ancora aperta per alcuni partecipanti.")
    if source.active_dataset is None:
        raise AccountError(409, "Il problema non ha un dataset attivo.")
    existing = (session.query(Task.name)
                .join(training_problems, training_problems.c.task_id == Task.id)
                .filter(training_problems.c.source_task_id == source_id).scalar())
    if existing is not None:
        return existing, False
    task = _clone_task(session, source, _training_contest(session))
    enroll_training_users(session)
    return task.name, True


class PublishHandler(AccountHandler):
    def post(self):
        user = self.require_user()
        if user.username not in config.contest_web_server.portal_admins:
            raise AccountError(403, "Solo gli amministratori possono pubblicare problemi.")
        raw_id = self.get_body_argument("taskId", "")
        if not re.fullmatch(r"[1-9][0-9]{0,9}", raw_id) or int(raw_id) > 2_147_483_647:
            raise AccountError(400, "Identificativo del problema non valido.")
        name, created = publish_problem(self.sql_session, int(raw_id), self.timestamp)
        self.sql_session.commit()
        self.write({"published": created, "task": name})


class TrainHandler(EnterHandler):
    def post(self):
        user = self.require_user()
        name = self.get_body_argument("task", "")
        contest = visible_training(self.sql_session, self.timestamp, name)
        if contest is None or contest.main_group is None:
            raise AccountError(404, "Problema non disponibile per l’allenamento.")
        # Concurrent tabs can safely join once. Existing per-user restrictions
        # remain intact and are checked by CMS on entry and every later request.
        enroll_training_users(self.sql_session, user.id)
        if not self.enter_contest(user, contest):
            raise AccountError(403, "Accesso all’allenamento non consentito.")
        self.sql_session.commit()
        self.write({"entered": True, "contest": TRAINING_CONTEST, "task": name})


TRAINING_CONTEST_HANDLERS = [
    (r"/magicp/portal/publish", PublishHandler),
    (r"/magicp/portal/train", TrainHandler),
]
