# Contest Management System - http://cms-dev.github.io/
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Public MagiCP catalog and archive, using CMS's PostgreSQL score data."""

from datetime import datetime, timedelta
import unittest
from unittest.mock import Mock, patch

from cms import config
from cms.db.user import training_problems, user_avatars
from cms.server.contest.handlers import portal_archive as archive
from cms.server.contest.standings import StandingsCache
from cmstestsuite.unit_tests.databasemixin import DatabaseMixin


class TestPortalArchive(DatabaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.settings = config.contest_web_server
        overrides = patch.multiple(self.settings, public_archive=True, portal_admins=("ada",),
                                   archive_official_scores=False, ranking_mode="public")
        overrides.start()
        self.addCleanup(overrides.stop)
        self.start = datetime(2026, 12, 12, 12)
        self.stop = self.start + timedelta(hours=2)
        self.group = self.get_group(start=self.start, stop=self.stop)
        self.contest = self.add_contest(groups=[self.group], allow_registration=True)
        self.cache = StandingsCache()

    def standings(self, now, status=200, view="", page="1", contest=None):
        self.session.flush()
        handler = Mock(timestamp=now, sql_session=self.session)
        handler.get_query_argument.side_effect = {"view": view, "page": page}.get
        handler.service.standings_cache = self.cache
        archive.PortalStandingsHandler.get(handler, str((contest or self.contest).id))
        if status == 200:
            handler.set_status.assert_not_called()
        else:
            handler.set_status.assert_called_once_with(status)
        return handler.write.call_args.args[0]

    def competitions(self, now, view="", page="1"):
        self.session.flush()
        handler = Mock(timestamp=now, sql_session=self.session)
        handler.get_query_argument.side_effect = {"view": view, "page": page}.get
        handler.service.standings_cache = self.cache
        archive.PortalCompetitionsHandler.get(handler)
        handler.set_status.assert_not_called()
        return handler.write.call_args.args[0]

    def test_competitions_sums_published_scores_without_exposing_columns(self):
        self.contest.description = "Dicembre"
        self.contest.score_precision = 1
        previous = self.add_contest(description="Novembre", score_precision=2, groups=[
            self.get_group(start=self.start - timedelta(days=30),
                           stop=self.stop - timedelta(days=30))])
        users = {name: self.add_user(username=name)
                 for name in ("ada", "bea", "carlo", "staff", "dario", "eva", "franco")}
        scores = {
            self.contest: {"ada": 700.04, "bea": 1500., "carlo": 0.13, "staff": 5000.},
            previous: {"ada": 800., "carlo": 0.201, "dario": 0.30, "eva": 0., "franco": 420.},
        }
        for contest, results in scores.items():
            task = self.add_task(contest=contest, score_precision=3)
            task.active_dataset = self.add_dataset(task=task)
            for name, score in results.items():
                person = self.add_participation(
                    contest=contest, user=users[name], hidden=name == "staff")
                submission = self.add_submission(task, person)
                self.add_submission_result(
                    submission, task.active_dataset, score=score + 1., public_score=score,
                    score_details=[], public_score_details=[], ranking_score_details=[])

        self.session.flush()
        self.session.execute(user_avatars.insert().values(
            user_id=users["ada"].id, token="d" * 32, image=b""))
        now = self.stop + timedelta(seconds=1)
        board = self.competitions(now)
        self.assertEqual(board["id"], "competitions")
        self.assertEqual(board["precision"], 2)
        self.assertEqual(board["count"], 6)
        self.assertFalse(board["live"])
        self.assertEqual(board["tasks"], [])
        self.assertEqual(board["best"], [])
        rows = board["rows"]
        self.assertTrue(all(row["scores"] == [] for row in rows))
        self.assertEqual([r["username"] for r in rows],
                         ["ada", "bea", "franco", "carlo", "dario", "eva"])
        self.assertEqual([r["rank"] for r in rows], [1, 1, 3, 4, 4, 6])
        self.assertEqual([r["tier"] for r in rows],
                         ["Esperto", "Esperto", "Apprendista", "Novizio", "Novizio", "Novizio"])
        self.assertEqual([r["events"] for r in rows], [2, 1, 1, 2, 1, 1])
        self.assertEqual(rows[0]["total"], 1500.)
        self.assertTrue(rows[0]["admin"])
        self.assertEqual(rows[0]["avatar"], "magicp/portal/avatar/" + "d" * 32)
        self.assertEqual(rows[1]["total"], 1500.)
        self.assertEqual(rows[3]["total"], 0.30)
        preview = self.competitions(now, "preview", "2")
        self.assertEqual(preview["best"], board["best"])
        self.assertEqual(preview["count"], 6)
        self.assertEqual(preview["rows"], rows[5:])
        users["ada"].participations[0].hidden = True
        self.assertEqual(self.competitions(now)["rows"][1]["events"], 1)
        self.settings.archive_official_scores = True
        self.assertEqual(self.competitions(now)["rows"][0]["total"], 1501.)

    def test_competitions_excludes_live_private_training_and_reopened_events(self):
        self.add_task(contest=self.contest)
        p = self.add_participation(contest=self.contest, extra_time=timedelta(minutes=10))
        practice = self.add_contest(name=archive.TRAINING_CONTEST, groups=[
            self.get_group(start=self.start, stop=self.stop)])
        self.add_participation(contest=practice)
        deadline = self.stop + timedelta(minutes=10)
        for now in (self.start - timedelta(seconds=1), self.start, self.stop, deadline):
            board = self.competitions(now)
            self.assertEqual(board["tasks"], [])
            self.assertEqual(board["rows"], [])
        self.assertFalse(self.cache.entries)
        now = deadline + timedelta(seconds=1)
        board = self.competitions(now)
        self.assertEqual(board["tasks"], [])
        self.assertEqual(board["rows"][0]["events"], 1)
        self.assertEqual(board["count"], 1)
        self.assertEqual(board["rows"][0]["total"], 0.)
        p.extra_time = timedelta(minutes=11)
        self.assertEqual(self.competitions(now)["rows"], [])
        p.extra_time = timedelta()
        self.settings.public_archive = False
        self.assertEqual(self.competitions(now)["rows"], [])
        self.settings.public_archive = True
        self.settings.ranking_mode = "disabled"
        self.assertEqual(self.competitions(now)["rankingMode"], "disabled")
        self.assertEqual(self.competitions(now)["rows"], [])

    def test_anonymous_catalog_and_boundaries(self):
        self.add_team(name="Magistri", code="MAG")
        self.add_participation(contest=self.contest, hidden=True)
        self.add_participation(contest=self.contest)
        self.add_task(contest=self.contest, name="secret", title="Classified")
        handler = Mock(timestamp=self.start - timedelta(days=1), sql_session=self.session)
        with patch.object(archive, "portal_user", return_value=None):
            archive.PortalCatalogHandler.get(handler)
        result = handler.write.call_args.args[0]
        self.assertIsNone(result["user"])
        self.assertEqual(result["teams"], [{"code": "MAG", "name": "Magistri"}])
        contest, = result["contests"]
        self.assertEqual(contest["status"], "upcoming")
        self.assertEqual(contest["tasks"], 1)
        self.assertNotIn("secret", str(contest))
        self.assertEqual(contest["participants"], 1)
        self.assertEqual(contest["duration"], 7200)
        self.assertEqual(contest["start"], "2026-12-12T12:00:00Z")
        self.assertFalse(contest["registered"])
        self.assertTrue(contest["registrationOpen"])
        self.assertFalse(contest["standingsAvailable"])
        self.assertNotIn("tasks", self.standings(handler.timestamp, 404))
        display = self.standings(handler.timestamp, view="display")
        self.assertEqual(display["start"], contest["start"])
        self.assertEqual(display["end"], contest["end"])
        self.assertEqual(display["now"], result["now"])
        self.assertFalse(display["live"])
        self.assertEqual(display["rankingMode"], "disabled")
        self.assertEqual(display["rows"], [])
        self.assertFalse(self.cache.entries)
        for now in (self.start, self.stop):
            board = self.standings(now)
            self.assertTrue(board["live"])
            self.assertEqual(board["tasks"], ["A"])
            self.assertEqual(board["problems"], [])
            self.assertNotIn("secret", str(board))
            self.assertNotIn("Classified", str(board))
            self.assertEqual(board["count"], 1)
            entry, = archive.catalog(self.session, None, now)
            self.assertEqual(entry["status"], "live")
            self.assertTrue(entry["standingsAvailable"])
            self.assertTrue(entry["standingsLive"])
            self.assertEqual(entry["problems"], [])
        self.settings.ranking_mode = "disabled"
        self.standings(self.start, 404)
        self.assertEqual(self.standings(self.start, view="display")["rows"], [])
        self.assertFalse(archive.catalog(self.session, None, self.start)[0]["standingsAvailable"])

    def test_all_groups_and_personal_deadlines(self):
        later = self.get_group(start=self.stop, stop=self.stop + timedelta(hours=1))
        self.contest.groups.append(later)
        self.assertTrue(self.standings(later.stop)["live"])  # Even an empty group counts.
        delay, extra = timedelta(minutes=5), timedelta(minutes=30)
        p = self.add_participation(contest=self.contest, group=later,
                                   delay_time=delay, extra_time=extra)
        deadline = later.stop + delay + extra
        guest, = archive.catalog(self.session, None, deadline)
        own, = archive.catalog(self.session, p.user, deadline)
        self.assertEqual(guest["end"], self.stop.isoformat() + "Z")
        self.assertEqual(guest["status"], "ended")
        self.assertTrue(guest["standingsAvailable"])
        self.assertTrue(guest["standingsLive"])
        self.assertIsNone(archive.published_mode(self.contest, deadline))
        self.assertEqual(archive.published_mode(self.contest, deadline + timedelta(seconds=1)),
                         "public")
        self.assertFalse(guest["registrationOpen"])
        self.assertEqual(own["status"], "live")
        self.assertEqual(own["end"], deadline.isoformat() + "Z")
        self.assertTrue(own["registered"])
        self.assertTrue(self.standings(deadline)["live"])
        self.assertFalse(self.standings(deadline + timedelta(microseconds=1))["live"])

    def test_personal_timer_clipped_before_adding_extra_time(self):
        self.group.per_user_time = timedelta(minutes=45)
        p = self.add_participation(contest=self.contest, extra_time=timedelta(minutes=10))
        now = self.stop + timedelta(minutes=10)
        self.assertFalse(self.standings(now)["live"])
        p.starting_time = self.stop - timedelta(minutes=1)
        self.assertTrue(self.standings(now)["live"])
        self.assertFalse(self.standings(now + timedelta(seconds=1))["live"])
        p.starting_time = self.start
        self.assertFalse(self.standings(self.stop + timedelta(seconds=1))["live"])

    def test_preview_uses_all_visible_participants_for_best_scores(self):
        tasks = [self.add_task(contest=self.contest, name=name) for name in ("a", "b")]
        for task in tasks:
            task.active_dataset = self.add_dataset(task=task)
        for i in range(6):
            user = self.add_user(username=f"user{i}")
            participant = self.add_participation(contest=self.contest, user=user)
            for task, score in zip(tasks, [100 - 10 * i, i]):
                submission = self.add_submission(task, participant)
                self.add_submission_result(
                    submission, task.active_dataset, score=float(score), public_score=float(score),
                    score_details=[], public_score_details=[], ranking_score_details=[])
        now = self.stop + timedelta(hours=2)
        preview = self.standings(now, view="preview")
        self.assertEqual(preview["best"], [100, 5])
        self.assertEqual(preview["count"], 6)
        self.assertEqual(preview["rows"], self.standings(now)["rows"][:5])
        self.assertEqual(len(preview["rows"]), 5)
        display = self.standings(self.start, view="display")
        self.assertTrue(display["live"])
        self.assertEqual(display["rows"], [
            {"rank": i + 1, "name": f"user{i}", "total": 100 - 9 * i} for i in range(5)])
        last = self.standings(now, view="preview", page="2")
        self.assertEqual(last["page"], 2)
        self.assertEqual(last["count"], 6)
        self.assertEqual(last["rows"], self.standings(now)["rows"][5:])
        self.assertEqual(last["best"], preview["best"])
        self.assertEqual(self.standings(now, view="preview", page="3"), last)
        for invalid in ("0", "-1", "x", "1.5"):
            self.standings(now, status=400, view="preview", page=invalid)

    def test_training_copy_keeps_original_problem_and_results(self):
        source = self.add_task(contest=self.contest, name="regali", title="I regali")
        source.active_dataset = self.add_dataset(task=source)
        submission = self.add_submission(task=source)
        self.add_submission_result(
            submission, source.active_dataset, score=75., public_score=40.,
            score_details=[], public_score_details=[], ranking_score_details=[])
        submission.participation.extra_time = timedelta(minutes=5)
        training = self.add_contest(name=archive.TRAINING_CONTEST)
        clone = self.add_task(contest=training, name="easy_regali", title="Pacchi")
        deadline = self.stop + timedelta(minutes=5)
        now = deadline + timedelta(seconds=1)
        self.settings.public_archive = False
        self.assertEqual(archive.eligible_sources(self.session, deadline), [])
        self.assertFalse(archive.contest_ended(self.contest, deadline))
        self.assertTrue(archive.contest_ended(self.contest, now))
        self.assertEqual(archive.eligible_sources(self.session, now), [source])
        entry, = archive.catalog(self.session, None, now)
        self.assertEqual(entry["problems"], [])
        self.session.execute(training_problems.insert().values(
            task_id=clone.id, source_task_id=source.id))
        self.assertEqual(archive.eligible_sources(self.session, now), [])
        self.settings.public_archive = True
        self.standings(now, status=404, contest=training)
        entry, = archive.catalog(self.session, None, now)
        self.assertEqual(entry["id"], self.contest.id)
        self.assertEqual(entry["problems"], [{
            "id": source.id, "name": "regali", "title": "I regali",
            "trainingName": "easy_regali",
        }])
        board = self.standings(now)
        self.assertEqual(board["problems"], entry["problems"])
        self.assertEqual(board["tasks"], ["regali"])
        self.assertEqual(board["rows"][0]["scores"], [40])

    def test_live_refresh_during_extension_and_switch_to_final_score(self):
        self.settings.archive_official_scores = True
        task = self.add_task(contest=self.contest, name="auguri")
        task.active_dataset = self.add_dataset(task=task)
        submission = self.add_submission(task=task)
        submission.participation.extra_time = timedelta(seconds=5)
        result = self.add_submission_result(
            submission, task.active_dataset, score=95., public_score=10.,
            score_details=[], public_score_details=[], ranking_score_details=[])
        with patch("cms.server.contest.standings.monotonic", return_value=100) as clock:
            self.assertEqual(self.standings(self.stop)["rows"][0]["total"], 10)
            result.public_score = 20.
            clock.return_value += 5
            live = self.standings(self.stop + timedelta(seconds=5))
            self.assertEqual(live["rows"][0]["total"], 20)
            self.assertEqual(live["tasks"], ["A"])
            final = self.standings(self.stop + timedelta(seconds=6))
            self.assertEqual(final["rows"][0]["total"], 95)
            self.assertEqual(final["tasks"], ["auguri"])

    def test_score_policy_visibility_and_ties(self):
        now = self.stop + timedelta(days=1)
        task = self.add_task(contest=self.contest, name="regali")
        task.active_dataset = self.add_dataset(task=task)
        participants = {}
        for name in ("ada", "bea", "carlo", "staff"):
            p = self.add_participation(contest=self.contest,
                                       user=self.add_user(username=name),
                                       hidden=name == "staff")
            participants[name] = p
            submission = self.add_submission(task, p, official=name != "carlo")
            self.add_submission_result(
                submission, task.active_dataset, score=90.0, public_score=40.0,
                score_details=[], public_score_details=[], ranking_score_details=[])

        self.session.flush()
        token = "a" * 32
        self.session.execute(user_avatars.insert().values(
            user_id=participants["ada"].user_id, token=token, image=b""))
        result = self.standings(now)
        self.assertEqual(result["tasks"], ["regali"])
        self.assertEqual(result["rows"], [
            {"username": "ada", "avatar": "magicp/portal/avatar/" + token,
             "admin": True, "rank": 1, "scores": [40], "total": 40},
            {"username": "bea", "avatar": None, "admin": False,
             "rank": 1, "scores": [40], "total": 40},
            {"username": "carlo", "avatar": None, "admin": False,
             "rank": 3, "scores": [0], "total": 0},
        ])
        participants["bea"].hidden = True
        rows = self.standings(now)["rows"]
        self.assertEqual([row["username"] for row in rows], ["ada", "carlo"])
        self.assertEqual(rows[1]["rank"], 2)

        self.settings.archive_official_scores = True
        self.assertTrue(self.standings(self.stop)["rows"][0]["admin"])
        self.assertEqual(self.standings(self.stop)["rankingMode"], "public")
        self.assertEqual(self.standings(self.stop)["rows"][0]["total"], 40)
        self.assertEqual(archive.published_mode(self.contest, now), "official")
        self.assertEqual(self.standings(now)["rows"][0]["total"], 90)
        self.settings.ranking_mode = "disabled"
        self.standings(now, 404)
        self.settings.ranking_mode = "official"
        self.settings.archive_official_scores = False
        self.assertEqual(self.standings(now)["rows"][0]["total"], 90)
        self.settings.public_archive = False
        self.standings(now, 404)
        self.assertEqual(self.standings(self.start)["rankingMode"], "official")
        self.assertFalse(archive.catalog(self.session, None, now)[0]["standingsAvailable"])
