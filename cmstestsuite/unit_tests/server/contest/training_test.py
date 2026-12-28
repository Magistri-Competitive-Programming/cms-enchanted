# SPDX-License-Identifier: AGPL-3.0-or-later

"""MagiCP leaderboard, problem visibility and expert tag permissions."""

import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import event
from werkzeug.test import Client

from cms import config
from cms.db import Participation, engine
from cms.db.user import training_problems, training_tags
from cms.locale import DEFAULT_TRANSLATION
from cms.server.contest.handlers.portal_account import PORTAL_ACCOUNT_HANDLERS
from cms.server.contest.handlers.training import TRAINING_HANDLERS, difficulty, training_data
from cms.server.contest.handlers.training_contest import TRAINING_CONTEST
from cms.server.contest.server import sync_portal_accounts
from cms.server.contest.standings import StandingsCache
from cmscommon.crypto import build_password
from cmstestsuite.unit_tests.databasemixin import DatabaseMixin
from cmstestsuite.unit_tests.server.contest.portal_account_test import TokenHandler
from tornado.wsgi import WSGIApplication


class TestTraining(DatabaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.multiple(
            config.contest_web_server, portal_admins=("staff",), public_archive=True,
            archive_official_scores=True, ranking_mode="public"))
        self.contest = self.add_contest(name=TRAINING_CONTEST)
        self.now = datetime(2026, 12, 24)

    def tearDown(self):
        self.session.rollback()
        self.delete_data()
        super().tearDown()

    def problem(self, source=None):
        task = self.add_task(contest=self.contest)
        task.active_dataset = self.add_dataset(task=task, score_type="Sum",
                                                score_type_parameters=25)
        for _ in range(2):
            self.add_testcase(dataset=task.active_dataset)
        self.session.flush()
        self.session.execute(training_problems.insert().values(
            task_id=task.id, source_task_id=source.id if source else None))
        return task

    def participant(self, name, **kwargs):
        user = self.add_user(username=name, password=build_password("Test-123"))
        return self.add_participation(user=user, contest=self.contest, **kwargs)

    def submit(self, who, task, score, dataset=None, **options):
        submission = self.add_submission(task, who, **options)
        self.add_submission_result(
            submission, dataset or task.active_dataset, score=float(score),
            public_score=0.0, score_details=[], public_score_details=[],
            ranking_score_details=[])

    def contest_result(self, user, score):
        closed = self.add_contest(groups=[
            self.get_group(start=datetime(2024, 1, 1), stop=datetime(2024, 1, 2))])
        task = self.add_task(contest=closed)
        task.active_dataset = self.add_dataset(task=task)
        self.submit(self.add_participation(user=user, contest=closed), task, score)
        return task

    def test_scoring_rules(self):
        task = self.problem()
        ada, bea, cam = (self.participant(name) for name in ("ada", "bea", "cam"))
        self.submit(ada, task, 50)
        self.submit(ada, task, 10)
        self.submit(bea, task, 25)
        self.submit(cam, task, 50)
        self.submit(bea, task, 50, official=False)
        self.submit(bea, task, 50, dataset=self.add_dataset(task=task))
        self.submit(self.participant("ghost", hidden=True), task, 50)
        self.add_submission(task, self.participant("pending"))
        self.session.flush()
        data = training_data(self.session, bea.user, self.now)
        problem, = data["problems"]
        self.assertEqual(problem["participantCount"], 4)
        self.assertEqual(problem["solvedCount"], 2)
        self.assertEqual(problem["attemptedCount"], 3)
        self.assertEqual(problem["maxScore"], 50)
        self.assertEqual(problem["score"], 25)
        self.assertFalse(problem["solved"])
        self.assertEqual(problem["difficulty"], 6)
        self.assertEqual(problem["points"], 600)
        self.assertEqual(problem["earned"], 300)
        self.assertEqual([(row["rank"], row["username"], row["points"])
                          for row in data["ranking"]],
                         [(1, "ada", 600), (1, "cam", 600), (3, "bea", 300),
                          (4, "pending", 0)])
        self.assertEqual(data["ranking"][0]["badges"], ["Primo AC"])
        self.assertEqual(data["me"]["tier"], "Novizio")
        self.assertFalse(data["canTag"])
        # Additional solvers lower the difficulty, even when resubmissions
        # by a previous solver did not affect it.
        self.submit(bea, task, 50)
        self.session.flush()
        updated = training_data(self.session, bea.user, self.now)
        self.assertEqual(updated["problems"][0]["difficulty"], 4)
        self.assertEqual(updated["me"]["points"], 400)
        self.assertTrue(updated["problems"][0]["solved"])

    def test_imported_accounts_and_repeated_backfill(self):
        task = self.problem()
        self.submit(self.participant("solver"), task, 50)
        hidden = self.participant("ghost", hidden=True, unrestricted=True)
        self.submit(hidden, task, 50)
        ada = self.add_user(username="ada")
        self.add_user(username="bea")
        self.session.commit()
        # Imports are counted even before the next background reconciliation.
        data = training_data(self.session, ada, self.now)
        self.assertEqual(data["participantCount"], 3)
        problem, = data["problems"]
        self.assertEqual(problem["attemptedCount"], 1)
        self.assertEqual(problem["solvedCount"], 1)
        self.assertEqual(problem["difficulty"], difficulty(3, 1))
        self.assertEqual([(r["username"], r["rank"]) for r in data["ranking"]],
                         [("solver", 1), ("ada", 2), ("bea", 2)])
        self.assertEqual(data["me"]["attempted"], 0)
        self.assertIsNone(problem["score"])
        sync_portal_accounts()
        sync_portal_accounts()
        self.session.expire_all()
        self.assertEqual(self.session.query(Participation).count(), 4)
        self.assertTrue(hidden.hidden)
        self.assertTrue(hidden.unrestricted)
        self.assertEqual(ada.participations[0].group, self.contest.main_group)
        self.assertEqual(training_data(self.session, ada, self.now), data)

    def test_no_training_contest_no_roster(self):
        self.contest.name = "competition"
        self.add_user(username="local")
        self.session.commit()
        sync_portal_accounts()
        self.assertEqual(self.session.query(Participation).count(), 0)
        self.assertEqual(training_data(self.session, None, self.now)["ranking"], [])

    def test_limits_and_database_queries(self):
        self.assertEqual(difficulty(0, 0), 6)
        self.assertEqual(difficulty(100, 100), 1)
        self.assertEqual(difficulty(100, 0), 10)
        user = self.participant("ada")
        for _ in range(10):
            self.submit(user, self.problem(), 50)
        self.session.commit()
        self.session.expire_all()
        queries = []
        def capture(conn, cursor, statement, params, context, many):
            queries.append(statement)
        event.listen(engine, "before_cursor_execute", capture)
        try:
            data = training_data(self.session, None, self.now)
        finally:
            event.remove(engine, "before_cursor_execute", capture)
        self.assertLessEqual(len(queries), 6)  # Includes one roster query.
        self.assertIsNone(data["me"])
        self.assertEqual(data["ranking"][0]["points"], 5000)
        self.assertEqual(data["ranking"][0]["contestPoints"], 0)
        self.assertEqual(data["ranking"][0]["tier"], "Novizio")
        self.assertEqual(data["ranking"][0]["badges"], ["Primo AC", "Cinquina"])

    def test_rank_uses_only_published_contest_points(self):
        ada = self.participant("ada")
        self.submit(ada, self.problem(), 50)
        self.contest_result(ada.user, 700)
        second = self.contest_result(ada.user, 800)
        self.session.flush()
        cache = StandingsCache()
        data = training_data(self.session, ada.user, self.now, cache)
        row, = data["ranking"]
        self.assertEqual(row, data["me"])
        self.assertEqual(row["points"], 500)
        self.assertEqual(row["contestPoints"], 1500)
        self.assertEqual(row["tier"], "Esperto")
        self.assertTrue(data["canTag"])
        second.contest.main_group.stop = datetime(2027, 1, 1)
        self.session.flush()
        updated = training_data(self.session, ada.user, self.now, cache)
        self.assertEqual(updated["me"]["contestPoints"], 700)
        self.assertEqual(updated["me"]["tier"], "Apprendista")
        self.assertFalse(updated["canTag"])

    def test_copies_and_deletions(self):
        event = self.add_contest(description="Finale")
        original = self.add_task(contest=event, title="Problema segreto")
        task = self.problem(original)
        self.session.execute(training_tags.insert().values(task_id=task.id, tag="dp"))
        self.assertFalse(training_data(self.session, None, self.now)["problems"])
        event.main_group.stop = datetime(2025, 1, 1)
        self.session.flush()
        data = training_data(self.session, None, self.now)
        self.assertEqual(data["problems"][0]["source"], "Finale")
        self.session.delete(original)
        self.session.flush()
        problem, = training_data(self.session, None, self.now)["problems"]
        self.assertIsNone(problem["source"])
        self.assertEqual(problem["tags"], ["dp"])
        self.session.delete(task)
        self.session.flush()
        self.assertFalse(self.session.query(training_tags.c.tag).count())

    def test_http_permissions(self):
        app = WSGIApplication(
            [("/", TokenHandler), *PORTAL_ACCOUNT_HANDLERS, *TRAINING_HANDLERS],
            xsrf_cookies=True, cookie_secret=b"training-test-key")
        app.service = SimpleNamespace(
            contest_id=None, translations={"en": DEFAULT_TRANSLATION},
            static_file_hasher=Mock(), standings_cache=StandingsCache())
        client = Client(app)
        token = client.get("/").data.decode()
        prefix = "/magicp/portal/"

        def post(path, status=200, **fields):
            response = client.post(prefix + path, data={"_xsrf": token, **fields})
            self.assertEqual(response.status_code, status, response.data)
            return response.json

        expert = self.participant("ada")
        trainee = self.participant("bea")
        self.participant("staff")
        for _ in range(3):
            task = self.problem()
            self.submit(trainee, task, 50)
        source = self.contest_result(expert.user, 700)
        other = self.contest_result(expert.user, 800)
        future = self.add_task(contest=self.add_contest(), title="Secret")
        future.active_dataset = self.add_dataset(task=future)
        self.session.commit()
        fields = {"taskId": task.id, "tag": "  Ricerca   Binaria ", "action": "add"}
        self.assertEqual(client.get(prefix + "training").json["sources"], [])
        post("tags", 401, **fields)
        post("login", username="bea", password="Test-123")
        data = client.get(prefix + "training").json
        self.assertFalse(data["canTag"])
        self.assertEqual(data["me"]["tier"], "Novizio")
        self.assertEqual(data["me"]["contestPoints"], 0)
        self.assertEqual(data["me"]["points"], 1800)
        post("tags", 403, **fields, points="99999", contestPoints="99999", admin="true")
        post("login", username="ada", password="Test-123")
        data = client.get(prefix + "training").json
        self.assertTrue(data["canTag"])
        self.assertEqual(data["me"]["tier"], "Esperto")
        self.assertEqual(data["me"]["contestPoints"], 1500)
        self.assertEqual(data["me"]["points"], 0)
        self.assertEqual(data["me"]["rank"], 2)
        self.assertEqual(data["sources"], [])
        for _ in range(2):
            self.assertEqual(post("tags", **fields)["tags"], ["ricerca binaria"])
        for invalid in ("<script>", "", "A" * 33):
            post("tags", 400, taskId=task.id, action="add", tag=invalid)
        post("tags", 404, taskId=source.id, action="add", tag="dp")
        post("login", username="staff", password="Test-123")
        data = client.get(prefix + "training").json
        self.assertTrue(data["admin"])
        self.assertTrue(data["canTag"])
        self.assertEqual(data["me"]["rank"], 2)
        self.assertEqual({item["id"] for item in data["sources"]}, {source.id, other.id})
        fields["action"] = "remove"
        self.assertEqual(post("tags", **fields)["tags"], [])
