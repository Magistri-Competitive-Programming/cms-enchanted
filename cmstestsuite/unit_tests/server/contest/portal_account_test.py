# SPDX-License-Identifier: AGPL-3.0-or-later

"""MagiCP account HTTP tests against the isolated CMS test database."""

import ipaddress
import json
import unittest
from datetime import datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image
from werkzeug.test import Client

from cms import config
from cms.db import Attachment, Contest, Participation, Submission, Task, User
from cms.db.user import training_problems
from cms.locale import DEFAULT_TRANSLATION
from cms.server.contest.handlers.api import (
    ApiSubmissionListHandler, ApiSubmitHandler, ApiTaskListHandler,
)
from cms.server.contest.handlers.base import BaseHandler
from cms.server.contest.handlers.communication import CommunicationHandler
from cms.server.contest.handlers.main import LoginHandler, RegistrationHandler, RankingStatusHandler
from cms.server.contest.handlers.portal_account import PORTAL_ACCOUNT_HANDLERS, PORTAL_COOKIE
from cms.server.contest.handlers.portal_archive import PORTAL_ARCHIVE_HANDLERS
from cms.server.contest.handlers.portal_events import PORTAL_EVENT_HANDLERS
from cms.server.contest.handlers.training_contest import TRAINING_CONTEST, TRAINING_CONTEST_HANDLERS
from cms.server.contest.standings import Standing, Standings, StandingsCache
from cmscommon.constants import SCORE_MODE_MAX
from cmscommon.crypto import build_password, validate_password
from cmstestsuite.unit_tests.databasemixin import DatabaseMixin
from tornado.web import decode_signed_value
from tornado.wsgi import WSGIApplication


class TokenHandler(BaseHandler):
    def get(self):
        self.write(self.xsrf_token)


class TestPortalAccounts(DatabaseMixin, unittest.TestCase):
    secret = b"account-test-key"
    prefix = "/magicp/portal/"

    def setUp(self):
        super().setUp()
        self.enterContext(patch("cmscommon.crypto.BCRYPT_ROUNDS", 4))
        self.enterContext(patch.object(config.contest_web_server, "portal_registration", True))
        self.enterContext(patch.object(config.contest_web_server, "portal_admins", ("staff",)))
        app = WSGIApplication(
            [("/", TokenHandler), (r"/([^/]+)/api/task_list", ApiTaskListHandler),
             (r"/([^/]+)/api/([^/]+)/submission_list", ApiSubmissionListHandler),
             (r"/([^/]+)/api/([^/]+)/submit", ApiSubmitHandler),
             (r"/([^/]+)/register", RegistrationHandler),
             (r"/([^/]+)/login", LoginHandler),
             (r"/([^/]+)/communication", CommunicationHandler),
             (r"/([^/]+)/ranking/status", RankingStatusHandler),
             *PORTAL_ACCOUNT_HANDLERS, *PORTAL_ARCHIVE_HANDLERS, *PORTAL_EVENT_HANDLERS,
             *TRAINING_CONTEST_HANDLERS],
            xsrf_cookies=True, cookie_secret=self.secret)
        app.service = SimpleNamespace(
            contest_id=None, translations={"en": DEFAULT_TRANSLATION},
            jinja2_environment=Mock(), static_file_hasher=Mock(), file_cacher=Mock(),
            evaluation_service=Mock(), standings_cache=StandingsCache())
        app.service.file_cacher.put_file_content.return_value = "b" * 40
        self.evaluation = app.service.evaluation_service
        app.service.jinja2_environment.get_template.return_value.generate.return_value = []
        self.client = Client(app)
        self.xsrf = self.client.get("/").data.decode()
        self.credentials = {"username": "alice", "password": "My-pw-123"}
        self.fields = {"firstName": "Alice", "lastName": "Rossi", "email": "alice@example.org"}

    def tearDown(self):
        self.delete_data()
        super().tearDown()

    def post(self, path, status=200, **fields):
        response = self.client.post(
            self.prefix + path, base_url="https://localhost/",
            environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
            data={"_xsrf": self.xsrf, **fields})
        self.assertEqual(response.status_code, status, response.data)
        if status != 200:
            self.assertTrue(response.json["error"])
        return response.json

    def register(self, status=200):
        return self.post("register", status, **self.credentials, **self.fields)

    def assert_no_contest_session(self):
        # Some Werkzeug versions keep Tornado's expired, empty cookie.
        cookie = self.client.get_cookie("winter_login")
        self.assertFalse(cookie and cookie.decoded_value)

    def native_get(self, path):
        return self.client.get(path, base_url="https://localhost/",
                               environ_overrides={"REMOTE_ADDR": "127.0.0.1"})

    def test_reserved_names_and_legacy_signup(self):
        self.post("register", 409, username="staff", password="not-staff", **self.fields)
        contest = self.add_contest(name="round", allow_registration=True)
        self.session.commit()
        self.assertEqual(self.native_get("/round/register").status_code, 404)
        response = self.client.post(
            "/round/register", data={"_xsrf": self.xsrf, "new_user": "true"},
            environ_overrides={"REMOTE_ADDR": "127.0.0.1"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(contest.participations, [])
        self.assertFalse(self.register()["user"]["admin"])

    def test_native_login_still_requires_assigned_participation(self):
        contest = self.add_contest(name="round", allow_registration=True)
        user = self.add_user(username="alice", password=build_password("My-pw-123"))
        self.session.commit()

        def direct_login():
            return self.client.post(
                "/round/login", base_url="https://localhost/",
                environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
                data={"_xsrf": self.xsrf, **self.credentials})

        direct_login()
        self.assertEqual(self.native_get("/round/api/task_list").status_code, 403)
        self.add_participation(contest=contest, user=user)
        self.session.commit()
        direct_login()
        self.assertEqual(self.native_get("/round/api/task_list").status_code, 200)

    def test_overview_points_follow_username_when_positions_tie(self):
        contest = self.add_contest(name="round")
        alice = self.add_user(username="alice", password=build_password("My-pw-123"))
        self.add_participation(contest=contest, user=alice)
        self.session.commit()
        self.post("login", **self.credentials)
        self.assertTrue(self.post("enter", contest="round")["entered"])
        board = Standings(["one", "two"], [
            Standing("ada", [40, 60], 100, 1),
            Standing("alice", [75, 25], 100, 1),
        ], {"ada": 1, "alice": 1})
        service = self.client.application.service
        service.standings_cache = Mock()
        service.standings_cache.get.return_value = board
        service.jinja2_environment.get_template.return_value.render.return_value = "<table></table>"
        with patch.object(config.contest_web_server, "ranking_mode", "public"):
            result = self.native_get("/round/ranking/status?view=preview").json
            self.assertEqual(result["rank"], 1)
            self.assertEqual(result["total"], "100")
            self.assertEqual(result["points"]["two"], {"value": 25, "label": "25"})
            self.assertNotIn("points", self.native_get("/round/ranking/status").json)

    def staff_login(self):
        self.add_user(username="staff", password=build_password("StaffPass"))
        self.session.commit()
        result = self.post("login", username="staff", password="StaffPass")
        self.assertTrue(result["user"]["admin"])

    def test_publication_requires_completed_contest(self):
        contest = self.add_contest(name="competition")
        task = self.add_task(contest=contest)
        self.session.commit()
        self.post("publish", 401, taskId=task.id)
        self.register()
        self.post("publish", 403, taskId=task.id)
        self.staff_login()
        self.post("publish", 400, taskId="invalid")
        self.post("publish", 409, taskId=task.id)
        contest.main_group.stop = datetime(2019, 1, 1)
        self.session.commit()
        self.post("publish", 409, taskId=task.id)  # No active dataset.
        task.active_dataset = self.add_dataset(task=task)
        self.add_participation(contest=contest, extra_time=timedelta(days=36500))
        self.session.commit()
        self.post("publish", 409, taskId=task.id)
        self.assertIsNone(self.session.query(Contest).filter_by(name=TRAINING_CONTEST).first())

    def publish_sample(self):
        self.staff_login()
        contest = self.add_contest(name="competition", languages=["Python 3 / CPython"])
        contest.main_group.stop = datetime(2019, 1, 1)
        source = self.add_task(contest=contest, name="solve", submission_format=["solve.%l"],
                               max_submission_number=3, primary_statements=["it"])
        self.add_task(name="solve_training")  # Globally unique name already taken.
        self.add_statement(task=source, language="it")
        source.attachments["sample.in"] = Attachment("sample.in", "a" * 40)
        self.add_dataset(task=source, description="backup")
        dataset = self.add_dataset(task=source, description="active", score_type="Sum",
                                   score_type_parameters=100.0)
        source.active_dataset = dataset
        self.add_manager(dataset=dataset, filename="grader.cpp")
        self.add_testcase(dataset=dataset, codename="t1", public=False)
        self.add_submission(task=source)
        self.session.commit()
        result = self.post("publish", taskId=source.id)
        self.assertTrue(result["published"])
        return source, self.session.query(Task).filter_by(name=result["task"]).one()

    def test_training_clone(self):
        source, clone = self.publish_sample()
        name, dataset = clone.name, source.active_dataset
        self.assertNotEqual(name, "solve_training")
        self.assertEqual(self.post("publish", taskId=source.id),
                         {"published": False, "task": name})
        self.assertEqual(clone.contest.name, TRAINING_CONTEST)
        self.assertEqual(clone.score_mode, SCORE_MODE_MAX)
        self.assertIsNone(clone.max_submission_number)
        self.assertEqual(clone.get_allowed_languages(), source.contest.languages)
        self.assertEqual(clone.submission_format, source.submission_format)
        self.assertEqual(clone.statements["it"].digest, source.statements["it"].digest)
        self.assertEqual(clone.attachments["sample.in"].digest, source.attachments["sample.in"].digest)
        self.assertEqual(len(clone.datasets), 2)
        self.assertNotEqual(clone.active_dataset_id, dataset.id)
        self.assertEqual(clone.active_dataset.managers["grader.cpp"].digest,
                         dataset.managers["grader.cpp"].digest)
        self.assertEqual(clone.active_dataset.testcases["t1"].input, dataset.testcases["t1"].input)
        self.assertFalse(dataset.testcases["t1"].public)
        self.assertTrue(clone.active_dataset.testcases["t1"].public)
        self.assertEqual(clone.submissions, [])
        self.assertEqual(len(source.submissions), 1)
        self.assertEqual(self.session.query(training_problems.c.task_id).scalar(), clone.id)
        self.post("publish", 404, taskId=clone.id)

    def test_training_permissions_and_submission(self):
        source, clone = self.publish_sample()
        name = clone.name
        # First publication enrolls all existing accounts, including staff.
        original_accounts = {user.id for user in self.session.query(User)}
        self.assertEqual({p.user_id for p in clone.contest.participations}, original_accounts)
        self.post("logout")
        self.post("train", 401, task=name)
        path = "/" + TRAINING_CONTEST
        self.assertEqual(self.native_get(path + "/api/task_list").status_code, 403)
        account = self.register()["user"]
        self.session.expire_all()
        self.assertEqual({p.user_id for p in clone.contest.participations},
                         original_accounts | {account["id"]})
        self.post("train", 404, task=source.name)
        self.post("join", 404, contest=TRAINING_CONTEST)
        for _ in range(2):
            self.assertTrue(self.post("train", task=name)["entered"])
        self.session.expire_all()
        self.assertEqual(len(clone.contest.participations), len(original_accounts) + 1)
        tasks = self.native_get(path + "/api/task_list").json["tasks"]
        self.assertEqual([task["name"] for task in tasks], [name])
        self.assertEqual(tasks[0]["max_public_score"], 100)
        self.assertEqual(self.native_get(path + "/ranking/status").status_code, 404)
        self.assertEqual(self.native_get(path + "/communication").status_code, 404)
        # Exercise the normal CWS submission pipeline, mocking only file
        # storage and the RPC to the asynchronous evaluation service.
        with patch.object(config.contest_web_server, "submit_local_copy", False):
            submitted = self.client.post(
                path + "/api/" + name + "/submit", base_url="https://localhost/",
                environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
                data={"_xsrf": self.xsrf, "language": "Python 3 / CPython",
                      "solve.%l": (BytesIO(b"print(42)"), "solve.py")})
        self.assertEqual(submitted.status_code, 200, submitted.data)
        mine = self.session.query(Submission).filter_by(task=clone).one()
        self.assertTrue(mine.official)
        self.assertEqual(mine.participation.user.username, "alice")
        self.assertEqual(mine.participation.contest, clone.contest)
        self.assertEqual(len(source.submissions), 1)
        self.evaluation.new_submission.assert_called_once_with(submission_id=mine.id)
        # A trainee cannot inspect anyone else's submissions or the original task.
        self.add_submission(task=clone)
        self.session.commit()
        submissions = path + "/api/" + name + "/submission_list"
        self.assertEqual(self.native_get(submissions).json, {"list": [{"id": str(mine.opaque_id)}]})
        self.assertEqual(self.native_get(path + "/api/solve/submission_list").status_code, 404)
        # Extending the original event also hides the copy in existing sessions.
        source.contest.main_group.stop = datetime(2099, 1, 1)
        self.session.commit()
        self.assertEqual(self.native_get(path + "/api/task_list").json["tasks"], [])
        self.assertEqual(self.native_get(submissions).status_code, 404)
        self.post("train", 404, task=name)

    def test_registration_and_session(self):
        self.post("register", 403, _xsrf="invalid", **self.credentials, **self.fields)
        with patch.object(config.contest_web_server, "portal_registration", False):
            self.register(403)
        self.post("register", 400, username="../", password="abcdefgh", **self.fields)
        self.post("register", 400, username="alice", password="à" * 40, **self.fields)
        self.assertEqual(self.register()["user"]["email"], self.fields["email"])
        self.register(409)
        cookie = self.client.get_cookie(PORTAL_COOKIE)
        self.assertTrue(cookie.secure)
        self.assertTrue(cookie.http_only)
        self.assertEqual(cookie.max_age, config.contest_web_server.portal_cookie_duration)
        account = self.session.query(User).one()
        self.assertTrue(account.password.startswith("bcrypt:"))
        self.assertTrue(validate_password(account.password, self.credentials["password"]))
        updated = self.post("profile", firstName="Alì", lastName="Rossi")["user"]
        self.assertEqual(updated["firstName"], "Alì")
        self.assertEqual(updated["email"], "")
        self.post("password", 403, currentPassword="bad", password="Other-pw")
        self.post("password", currentPassword=self.credentials["password"], password="Other-pw")
        self.client.set_cookie(PORTAL_COOKIE, cookie.decoded_value)
        self.post("profile", 401, **self.fields)
        self.post("login", 401, **self.credentials)
        self.post("login", username="alice", password="Other-pw")
        self.post("logout")
        self.post("profile", 401, **self.fields)

    def test_change_username(self):
        self.add_contest(name="winter", allow_registration=True)
        self.add_user(username="taken")
        self.session.commit()
        fields = {"username": "Alice_24", "currentPassword": self.credentials["password"]}
        self.post("username", 401, **fields)
        original = self.register()["user"]
        self.post("profile", bio="Ciao", **self.fields)
        avatar = self.post("avatar", preset="2")["user"]["avatar"]
        application = self.post("join", contest="winter")["application"]
        self.staff_login()
        self.post("applications", action="approve", application=application, contest="winter")
        self.post("login", **self.credentials)
        cookie = self.client.get_cookie(PORTAL_COOKIE).decoded_value
        self.assertTrue(self.post("enter", contest="winter")["entered"])
        self.post("username", 403, _xsrf="invalid", **fields)
        self.post("username", 403, username="new", currentPassword="bad")
        for invalid in ("", "alice", "../x", "a b", "a" * 51, " Alex"):
            self.post("username", 400, **{**fields, "username": invalid})
        for reserved in ("staff", "STAFF", "taken", "Taken"):
            self.post("username", 409, **{**fields, "username": reserved})
        renamed = self.post("username", **fields)["user"]
        self.assertEqual(renamed["id"], original["id"])
        self.assertEqual(renamed["username"], "Alice_24")
        self.assertEqual(renamed["avatar"], avatar)
        self.assertEqual(renamed["bio"], "Ciao")
        self.assertFalse(renamed["admin"])
        self.assert_no_contest_session()
        self.assertTrue(self.post("enter", contest="winter")["entered"])
        self.assertEqual(self.session.query(Participation).one().user_id, original["id"])
        self.client.set_cookie(PORTAL_COOKIE, cookie)
        self.post("profile", 401, **self.fields)
        self.post("login", 401, **self.credentials)
        self.register(409)
        self.post("login", username="Alice_24", password=self.credentials["password"])
        self.post("username", username="alice", currentPassword=self.credentials["password"])
        self.client.set_cookie(PORTAL_COOKIE, cookie)
        self.post("profile", 401, **self.fields)
        self.assertEqual(self.post("login", **self.credentials)["user"]["id"], original["id"])

    def test_admin_rename_follows_identity_until_config_revocation(self):
        self.add_contest(name="winter")
        self.session.commit()
        self.staff_login()
        for name in ("coach", "Coach24"):
            account = self.post("username", username=name, currentPassword="StaffPass")["user"]
            self.assertTrue(account["admin"])
            self.post("banner", contest="winter", mode="0")
        with patch.object(config.contest_web_server, "portal_admins", ()):
            self.post("banner", 403, contest="winter", mode="0")
        self.register()
        for name in ("staff", "coach", "Coach24"):
            self.post("username", 409, username=name, currentPassword=self.credentials["password"])

    def test_profile_banner(self):
        self.post("profile-banner", 401, mode="0")
        self.register()
        self.post("profile-banner", 400, mode="12")
        self.post("profile-banner", mode="0")
        profile = self.prefix + "profile/alice"
        self.assertEqual(self.native_get(profile).json["banner"]["preset"], 0)
        data = BytesIO()
        Image.new("RGB", (480, 120)).save(data, "PNG")
        data.seek(0)
        self.post("profile-banner", mode="upload", banner=(data, "panorama.png"))
        url = self.prefix + "profile-banner/" + self.native_get(profile).json["banner"]["token"]
        self.assertEqual(self.native_get(url).content_type, "image/webp")
        self.post("profile-banner", mode="auto")
        self.assertIsNone(self.native_get(profile).json["banner"])
        self.assertEqual(self.native_get(url).status_code, 404)

    def test_contest_banners(self):
        self.add_contest(name="winter")
        self.session.commit()
        fields = {"contest": "winter", "mode": "0"}
        self.post("banner", 401, **fields)
        self.register()
        self.post("banner", 403, **fields)
        self.staff_login()
        self.post("banner", 403, _xsrf="invalid", **fields)
        self.post("banner", contest="winter", mode="6")
        self.post("banner", 400, contest="winter", mode="12")
        self.post("banner", 400, contest="winter", mode="upload",
                  banner=(BytesIO(b"<svg/>"), "bad.png"))

        def banner():
            return self.native_get(self.prefix + "catalog").json["contests"][0]["banner"]

        self.post("banner", **fields)
        self.assertEqual(banner()["preset"], 0)
        data = BytesIO()
        Image.new("RGB", (2400, 1200)).save(data, "JPEG")
        data.seek(0)
        self.post("banner", contest="winter", mode="upload", banner=(data, "wide.jpg"))
        url = self.prefix + "banner/" + banner()["token"]
        response = self.native_get(url)
        self.assertEqual(response.content_type, "image/webp")
        self.assertEqual(Image.open(BytesIO(response.data)).size, (1600, 800))
        self.post("banner", contest="winter", mode="auto")
        self.assertIsNone(banner())
        self.assertEqual(self.native_get(url).status_code, 404)

    def test_avatar_round_trip(self):
        self.register()
        self.post("avatar", 400, avatar=(BytesIO(b"<svg/>"), "bad.png"))
        self.post("avatar", 413, avatar=(BytesIO(b"x" * (2 * 1024**2 + 1)), "big.png"))
        data = BytesIO()
        Image.new("RGB", (410, 200), "#649").save(data, format="JPEG")
        data.seek(0)
        url = self.post("avatar", avatar=(data, "photo.jpg"))["user"]["avatar"]
        response = self.client.get("/" + url)
        self.assertEqual(response.content_type, "image/png")
        with Image.open(BytesIO(response.data)) as image:
            self.assertEqual(image.size, (256, 256))
        self.assertIsNone(self.post("avatar", remove="1")["user"]["avatar"])
        self.assertEqual(self.client.get("/" + url).status_code, 404)

    def test_preset_avatars(self):
        self.post("avatar", 401, preset="1")
        self.register()
        first = self.post("avatar", preset="0")["user"]["avatar"]
        for invalid in ("", "12", "-1", "3.5", "name"):
            self.post("avatar", 400, preset=invalid)
        original = self.client.get("/" + first)
        self.assertEqual(original.content_type, "image/png")
        last = self.post("avatar", preset="11")["user"]["avatar"]
        self.assertNotEqual(first, last)
        self.assertEqual(self.client.get("/" + first).status_code, 404)
        result = self.client.get("/" + last)
        self.assertNotEqual(original.data, result.data)
        with Image.open(BytesIO(result.data)) as image:
            self.assertEqual(image.size, (256, 256))
            self.assertEqual(image.format, "PNG")

    def test_enrollment_and_contest_cookie(self):
        contest = self.add_contest(name="winter", allow_registration=True)
        self.add_contest(name="private", allow_registration=False)
        past = self.add_contest(name="past", allow_registration=True)
        past.main_group.stop = datetime(2010, 1, 1)
        self.session.add(self.get_team(code="IT"))
        self.session.commit()
        self.post("join", 401, contest="winter")
        self.register()
        self.post("join", 403, contest="private", team="IT")
        self.post("join", 403, contest="past", team="IT")
        self.post("join", 400, contest="winter")
        self.post("join", 400, contest="winter", team="XX")
        application = self.post("join", contest="winter", team="IT")["application"]
        self.post("join", 409, contest="winter", team="IT")
        self.assertFalse(self.post("enter", contest="winter")["entered"])
        self.post("applications", 403, action="approve", application=application, contest="winter")
        self.staff_login()
        self.post("applications", action="approve", application=application, contest="winter")
        self.post("login", **self.credentials)
        self.assertTrue(self.native_get(self.prefix + "inbox").json["requests"][0]["approved"])
        participation = self.session.query(Participation).one()
        self.assertEqual(participation.group, contest.main_group)
        self.assertEqual(participation.team.code, "IT")
        self.assertTrue(self.post("enter", contest="winter")["entered"])
        cookie = self.client.get_cookie("winter_login")
        payload = decode_signed_value(self.secret, "winter_login", cookie.decoded_value)
        self.assertIsNotNone(payload)
        self.assertNotIn(participation.user.password.encode(), payload)
        task_list = self.client.get(
            "/winter/api/task_list", base_url="https://localhost/",
            environ_overrides={"REMOTE_ADDR": "127.0.0.1"})
        self.assertEqual(task_list.json, {"tasks": []})
        self.post("logout")
        self.assert_no_contest_session()

    def test_team_invite_approval_and_medal(self):
        self.client.application.service.standings_cache = StandingsCache()
        self.enterContext(patch.multiple(config.contest_web_server,
                                         public_archive=True, ranking_mode="public"))
        self.staff_login()
        self.post("tournament", title="Coppa", code="cup", size=2, registration="open",
                  start="2025-01-01T10:00:00Z", stop="2099-01-01T12:00:00Z")
        self.register()
        self.post("friendship", username="staff", action="send")
        app = self.post("join", contest="cup", teamName="Pixel", invitees="staff")["application"]
        self.post("login", username="staff", password="StaffPass")
        self.assertEqual(self.native_get(self.prefix + "catalog").json["notifications"], 2)
        self.post("friendship", username="alice", action="accept")
        self.post("applications", 409, contest="cup", action="approve", application=app)
        self.post("applications", contest="cup", action="accept", application=app)
        self.post("applications", contest="cup", action="approve", application=app)
        contest = self.session.query(Contest).filter_by(name="cup").one()
        contest.main_group.stop = datetime(2025, 1, 1, 11)
        self.session.commit()
        self.post("medals", contest="cup", awards=json.dumps([
            {"names": ["alice", "staff"], "rank": 1, "medal": "gold"}]))
        for username in ("staff", "alice"):
            result = self.native_get(self.prefix + "profile/" + username).json
            self.assertEqual(result["history"][0]["medal"], "gold")
            self.assertEqual(result["history"][0]["team"], "Pixel")

    def test_medals_split_ties_and_can_be_reassigned(self):
        self.client.application.service.standings_cache = StandingsCache()
        self.enterContext(patch.multiple(config.contest_web_server,
                                         public_archive=True, ranking_mode="public"))
        contest = self.add_contest(name="playoff", groups=[self.get_group(
            start=datetime(2020, 1, 1, 10), stop=datetime(2020, 1, 1, 12))])
        task = self.add_task(contest=contest)
        task.active_dataset = self.add_dataset(task=task)
        for name, points in zip(("ada", "bea", "carlo", "dario", "eva"), (100., 90., 80., 80., 80.)):
            p = self.add_participation(contest=contest, user=self.add_user(username=name))
            submission = self.add_submission(task, p)
            self.add_submission_result(submission, task.active_dataset, score=points, public_score=points,
                                       score_details=[], public_score_details=[], ranking_score_details=[])
        self.staff_login()
        url = self.prefix + "standings/" + str(contest.id)

        def publish(medals):
            rows = self.native_get(url).json["rows"]
            awards = [{"names": [row["username"]], "rank": row["rank"],
                       "medal": medals.get(row["username"], "")} for row in rows]
            self.post("medals", contest="playoff", awards=json.dumps(awards))
            return self.native_get(url).json["rows"]

        rows = publish({"eva": "silver", "carlo": "bronze", "dario": "bronze"})
        self.assertEqual([(r["username"], r["rank"]) for r in rows],
                         [("ada", 1), ("bea", 2), ("eva", 3), ("carlo", 4), ("dario", 4)])
        self.assertEqual(rows[2]["medalCounts"], {"silver": 1})
        self.assertNotIn("medalCounts", rows[0])
        self.assertEqual(self.native_get(self.prefix + "profile/carlo").json["history"][0]["rank"], 4)
        rows = publish({"eva": "silver", "carlo": "silver", "dario": "bronze"})
        self.assertEqual([r["rank"] for r in rows], [1, 2, 3, 3, 4])
        self.assertEqual([r["rank"] for r in publish({})], [1, 2, 3, 3, 3])

    def test_staff_enrollment_permissions(self):
        contest = self.add_contest(name="private", allow_registration=False)
        self.session.add(self.get_team(code="IT", name="Italia"))
        self.session.commit()
        fields = {"contest": "private", "username": "alice", "team": "IT"}
        self.post("enroll", 401, **fields)
        self.register()
        self.post("enroll", 403, **fields)
        self.post("enroll", 403, contest="missing", username="unknown")
        catalog = self.native_get(self.prefix + "catalog").json
        self.assertFalse(catalog["contests"][0]["canEnroll"])
        self.assertEqual(catalog["teams"], [])
        self.staff_login()
        catalog = self.native_get(self.prefix + "catalog").json
        self.assertFalse(catalog["contests"][0]["registrationOpen"])
        self.assertTrue(catalog["contests"][0]["canEnroll"])
        self.assertEqual(catalog["teams"], [{"code": "IT", "name": "Italia"}])
        self.post("enroll", 403, _xsrf="invalid", **fields)
        self.post("enroll", 400, contest="private", team="IT")
        self.post("enroll", 404, contest="private", username="unknown", team="IT")
        self.post("enroll", 400, contest="private", username="alice")
        self.post("enroll", 400, contest="private", username="alice", team="XX")
        self.assertEqual(self.session.query(Participation).count(), 0)
        self.assertEqual(self.session.query(User).count(), 2)
        with patch.object(config.contest_web_server, "portal_registration", False):
            self.assertEqual(self.post("enroll", **fields), {"joined": True})
        self.post("enroll", 409, **fields)
        participation = self.session.query(Participation).one()
        self.assertEqual(participation.user.username, "alice")
        self.assertEqual(participation.group, contest.main_group)
        self.assertEqual(participation.team.code, "IT")
        self.assertEqual(self.native_get(self.prefix + "catalog").json["user"]["username"], "staff")

    def test_staff_enrollment_main_group_deadline(self):
        self.add_user(username="alice")
        self.add_contest(name=TRAINING_CONTEST)
        self.add_contest(name="past", groups=[self.get_group(stop=datetime(2020, 1, 1)),
                                             self.get_group(stop=datetime(2099, 1, 1))])
        upcoming = self.add_contest(name="next", allow_registration=False)
        upcoming.main_group.start = datetime(2098, 1, 1)
        upcoming.main_group.stop = datetime(2099, 1, 1)
        self.staff_login()
        catalog = self.native_get(self.prefix + "catalog").json
        self.assertEqual({c["name"]: c["canEnroll"] for c in catalog["contests"]},
                         {"next": True, "past": False})
        self.post("enroll", 404, contest=TRAINING_CONTEST, username="alice")
        self.post("enroll", 403, contest="past", username="alice")
        self.post("enroll", contest="next", username="alice")
        participation = self.session.query(Participation).one()
        self.assertEqual(participation.group, upcoming.main_group)
        self.assertIsNone(participation.team)

    def test_restricted_contest(self):
        user = self.add_user(username="alice", password=build_password("My-pw-123"))
        contest = self.add_contest(name="winter", allow_password_authentication=False)
        entry = self.add_participation(user=user, contest=contest)
        self.session.commit()
        self.post("login", **self.credentials)

        def verify_denied():
            self.session.commit()
            self.assertFalse(self.post("enter", contest="winter")["entered"])
            self.assert_no_contest_session()

        verify_denied()
        contest.allow_password_authentication = True
        entry.password = user.password
        verify_denied()
        entry.password = None
        entry.hidden = True
        contest.block_hidden_participations = True
        verify_denied()
        entry.hidden = False
        entry.ip = [ipaddress.ip_network("192.0.2.0/24")]
        verify_denied()

    def test_switching_accounts(self):
        user = self.add_user(username="alice", password=build_password("My-pw-123"))
        self.add_user(username="bob", password=build_password("other-pw"))
        self.add_participation(user=user, contest=self.add_contest(name="winter"))
        self.session.commit()
        self.post("login", **self.credentials)
        self.post("enter", contest="winter")
        # Reopening an expired portal session preserves the ongoing contest.
        self.post("login", **self.credentials)
        self.assertTrue(self.client.get_cookie("winter_login").decoded_value)
        self.post("login", username="bob", password="other-pw")
        self.assert_no_contest_session()
