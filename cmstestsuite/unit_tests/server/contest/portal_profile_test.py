# SPDX-License-Identifier: AGPL-3.0-or-later

"""Public profiles must follow the same visibility and scoring rules as standings."""

import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tornado.wsgi import WSGIApplication
from werkzeug.test import Client

from cms import config
from cms.db.user import training_problems, user_profiles
from cms.locale import DEFAULT_TRANSLATION
from cms.server.contest.handlers.portal_account import PORTAL_ACCOUNT_HANDLERS
from cms.server.contest.handlers.portal_profile import on_live_board, profile_statistics
from cms.server.contest.handlers.training_contest import TRAINING_CONTEST
from cms.server.contest.standings import StandingsCache
from cmscommon.crypto import build_password
from cmstestsuite.unit_tests.databasemixin import DatabaseMixin
from cmstestsuite.unit_tests.server.contest.portal_account_test import TokenHandler


class TestPortalProfile(DatabaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.multiple(
            config.contest_web_server, public_archive=True, archive_official_scores=True,
            ranking_mode="public", portal_admins=("ada",)))
        self.user = self.add_user(username="ada", password=build_password("Test-123"),
                                  first_name="Private", last_name="Name", email="me@example.org")
        self.now = datetime(2026, 12, 31, 12)
        self.cache = StandingsCache()

    def tearDown(self):
        self.session.rollback()
        self.delete_data()
        super().tearDown()

    def test_rename_keeps_cached_scores_and_public_history(self):
        self.add_participation(contest=self.add_contest(name=TRAINING_CONTEST), user=self.user)
        self.closed(80, 2)
        self.session.commit()
        before = profile_statistics(self.session, self.user, self.now, self.cache)
        self.assertEqual(before["competitions"]["points"], 80)
        app = WSGIApplication([("/", TokenHandler), *PORTAL_ACCOUNT_HANDLERS],
                              xsrf_cookies=True, cookie_secret=b"profile-test-only")
        app.service = SimpleNamespace(
            contest_id=None, translations={"en": DEFAULT_TRANSLATION},
            static_file_hasher=Mock(), standings_cache=self.cache)
        client = Client(app)
        token = client.get("/").data.decode()
        client.post("/magicp/portal/login", data={
            "_xsrf": token, "username": "ada", "password": "Test-123"})
        response = client.post("/magicp/portal/username", data={
            "_xsrf": token, "username": "Ada-2", "currentPassword": "Test-123"})
        self.assertEqual(response.status_code, 200, response.data)
        self.session.refresh(self.user)
        after = profile_statistics(self.session, self.user, self.now, self.cache)
        self.assertEqual(self.user.username, "Ada-2")
        self.assertEqual(before, after)
        self.assertEqual(client.get("/magicp/portal/profile/ada").status_code, 404)
        self.assertEqual(client.get("/magicp/portal/profile/Ada-2").json["username"], "Ada-2")

    def test_profile_http_and_optional_fields(self):
        self.session.commit()
        app = WSGIApplication([("/", TokenHandler), *PORTAL_ACCOUNT_HANDLERS],
                              xsrf_cookies=True, cookie_secret=b"profile-test-only")
        app.service = SimpleNamespace(
            contest_id=None, translations={"en": DEFAULT_TRANSLATION},
            static_file_hasher=Mock(), standings_cache=self.cache)
        client = Client(app)
        token = client.get("/").data.decode()
        path = "/magicp/portal/profile/ada"

        def post(status=200, **changes):
            fields = dict(firstName="Private", lastName="Name", email="me@example.org")
            response = client.post("/magicp/portal/profile", data={"_xsrf": token, **fields, **changes})
            self.assertEqual(response.status_code, status, response.data)
            return response.json

        self.assertEqual(client.get(path).status_code, 404)
        post(401, github="unavailable")
        login = client.post("/magicp/portal/login", data={
            "_xsrf": token, "username": "ada", "password": "Test-123"})
        self.assertEqual(login.json["user"]["socials"], {})
        self.assertEqual(client.get(path).json["bio"], "")
        post(400, bio="x" * 501)
        for invalid in ("@", "..", "a#1", "x" * 51, "https://example.org", "A B", "<script>"):
            post(400, instagram=invalid)
        me = post(bio="Ciao\r\nMagiCP!", github="@ada-dev", instagram="a.d_a",
                  olinfo="ada", discord="ada", youtube="ada", codeforces="ada")["user"]
        self.assertEqual(me["socials"]["github"], "ada-dev")
        self.assertEqual(len(me["socials"]), 6)
        self.assertEqual(me["bio"], "Ciao\nMagiCP!")
        self.assertEqual(post()["user"]["socials"], me["socials"])
        profile = Client(app).get(path).json
        self.assertTrue(profile["admin"])
        self.assertEqual(profile["bio"], me["bio"])
        self.assertEqual(profile["socials"], me["socials"])
        self.assertTrue({"id", "firstName", "lastName", "email", "password"}.isdisjoint(profile))
        me = post(github="", bio="")["user"]
        self.assertNotIn("github", me["socials"])
        self.assertEqual(me["socials"]["olinfo"], "ada")
        self.assertEqual(me["bio"], "")
        self.session.delete(self.user)
        self.session.commit()
        self.assertEqual(self.session.query(user_profiles).count(), 0)
        self.assertEqual(client.get(path).status_code, 404)

    def submit(self, participant, task, points, days=1, **options):
        submission = self.add_submission(
            task, participant, timestamp=self.now - timedelta(days=days), **options)
        self.add_submission_result(
            submission, task.active_dataset, score=float(points), public_score=1.,
            score_details=[], public_score_details=[], ranking_score_details=[])

    def closed(self, points, days, **options):
        start = self.now - timedelta(days=days, hours=1)
        contest = self.add_contest(groups=[self.get_group(start=start, stop=start + timedelta(hours=2))])
        task = self.add_task(contest=contest)
        task.active_dataset = self.add_dataset(task=task)
        participant = self.add_participation(user=self.user, contest=contest, **options)
        self.submit(participant, task, points, days)
        return participant

    def profile(self):
        self.session.flush()
        return profile_statistics(self.session, self.user, self.now, self.cache)

    def test_contest_history_ties_public_scores_and_privacy(self):
        first = self.closed(750, 365)
        last = self.closed(750, 1)
        self.closed(5000, 3, hidden=True)
        self.closed(6000, 2, extra_time=timedelta(days=3))
        for points in (1700, 1500):
            other = self.add_participation(contest=last.contest)
            self.submit(other, last.contest.tasks[0], points)
        result = self.profile()
        self.assertEqual(result["tier"], "Esperto")
        self.assertEqual(result["competitions"],
                         {"rank": 2, "participants": 3, "points": 1500, "count": 2})
        self.assertEqual([r["id"] for r in result["history"]], [last.contest.id, first.contest.id])
        self.assertEqual(result["history"][0]["rank"], 3)
        self.assertEqual(result["activity"], [{"date": "2026-12-30", "count": 1}])
        with patch.object(config.contest_web_server, "archive_official_scores", False):
            self.assertEqual(self.profile()["competitions"]["points"], 2)
        last.hidden = True
        self.assertEqual(self.profile()["competitions"]["points"], 750)
        self.assertEqual(self.profile()["activity"], [])
        with patch.object(config.contest_web_server, "public_archive", False):
            self.assertEqual(self.profile()["history"], [])

    def test_training_activity_and_difficulty(self):
        training = self.add_contest(name=TRAINING_CONTEST)
        who = self.add_participation(contest=training, user=self.user)
        task = self.add_task(contest=training)
        task.active_dataset = self.add_dataset(task=task, score_type="Sum", score_type_parameters=50)
        self.add_testcase(dataset=task.active_dataset)
        self.session.flush()
        self.session.execute(training_problems.insert().values(task_id=task.id))
        self.submit(who, task, 30)
        self.submit(who, task, 50)
        self.submit(who, task, 45, official=False)
        data = self.profile()
        self.assertEqual(data["activity"], [{"date": "2026-12-30", "count": 2}])
        self.assertEqual(data["training"]["solved"], 1)
        self.assertEqual(data["training"]["rank"], 1)
        self.assertEqual(data["training"]["badges"], ["Primo AC"])
        self.assertEqual(sum(r["solved"] for r in data["training"]["byDifficulty"]), 1)
        self.assertEqual(data["tier"], "Novizio")
        who.hidden = True
        self.assertEqual(self.profile()["activity"], [])
        self.assertEqual(self.profile()["training"]["solved"], 0)

    def test_live_roster_excludes_unreleased_results(self):
        participant = self.closed(5000, 1, extra_time=timedelta(days=2))
        self.assertEqual(self.profile()["activity"], [])
        self.assertEqual(self.profile()["history"], [])
        self.assertTrue(on_live_board(self.session, self.user, self.now))
        with patch.object(config.contest_web_server, "ranking_mode", "disabled"):
            self.assertFalse(on_live_board(self.session, self.user, self.now))
        participant.hidden = True
        self.session.flush()
        self.assertFalse(on_live_board(self.session, self.user, self.now))
