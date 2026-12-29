#!/usr/bin/env python3

# Contest Management System - http://cms-dev.github.io/
# Copyright © 2010-2014 Giovanni Mascellani <mascellani@poisson.phc.unipi.it>
# Copyright © 2010-2015 Stefano Maggiolo <s.maggiolo@gmail.com>
# Copyright © 2010-2012 Matteo Boscariol <boscarim@hotmail.com>
# Copyright © 2012-2015 Luca Wehrstedt <luca.wehrstedt@gmail.com>
# Copyright © 2013 Bernard Blackham <bernard@largestprime.net>
# Copyright © 2014 Artem Iglikov <artem.iglikov@gmail.com>
# Copyright © 2014 Fabian Gundlach <320pointsguy@gmail.com>
# Copyright © 2015-2016 William Di Luigi <williamdiluigi@gmail.com>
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

"""ContestWebServer serves the webpage that contestants are using to:

- view information about the contest (times, ...);
- view tasks;
- view documentation (STL, ...);
- submit questions;
- view announcements and answer to questions;
- submit solutions;
- view the state and maybe the score of their submissions;
- release submissions to see their full score;
- query the test interface.

"""

from datetime import datetime
import logging

from sqlalchemy import func, inspect
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.shared_data import SharedDataMiddleware

from cms import ConfigError, ServiceCoord, config
from cms.db import SessionGen
from cms.db.user import (
    PORTAL_EVENT_TABLES,
    contest_banners, portal_names, training_problems, training_tags, user_avatars, user_banners,
    user_profiles,
)
from cms.io import WebService
from cms.locale import get_translations
from cms.server.contest.jinja2_toolbox import CWS_ENVIRONMENT
from cmscommon.binary import hex_to_bin
from .standings import StandingsCache
from .handlers import HANDLERS
from .handlers.base import ContestListHandler
from .handlers.main import MainHandler
from .handlers.portal_account import PORTAL_ACCOUNT_HANDLERS
from .handlers.portal_archive import PORTAL_ARCHIVE_HANDLERS
from .handlers.portal_events import PORTAL_EVENT_HANDLERS
from .handlers.training import TRAINING_HANDLERS
from .handlers.training_contest import TRAINING_CONTEST_HANDLERS, enroll_training_users


logger = logging.getLogger(__name__)


SECONDS_IN_A_YEAR = 365 * 24 * 60 * 60


def sync_portal_accounts(*, names_only=False):
    """Upgrade shared username reservations and reconcile multi-contest imports."""
    try:
        with SessionGen() as session:
            # Serialize schema checks across CWS shards and first publication.
            session.query(func.pg_advisory_xact_lock(func.hashtext("cms.magicp_training"))).scalar()
            connection = session.connection()
            tables = set(inspect(connection).get_table_names())
            if not {"users", "tasks", "contests", "participations"} <= tables:
                # The service can start before cmsInitDB finishes.
                return
            if portal_names.name not in tables:
                portal_names.create(bind=connection, checkfirst=True)
            for table in PORTAL_EVENT_TABLES:
                if table.name not in tables:
                    table.create(bind=connection, checkfirst=True)
            if names_only:
                session.commit()
                return
            for table in (user_avatars, user_banners, user_profiles, training_problems, training_tags,
                          contest_banners):
                if table.name not in tables:
                    table.create(bind=connection, checkfirst=True)
            enroll_training_users(session)
            session.commit()
    except SQLAlchemyError:
        logger.exception("Could not synchronize MagiCP accounts. Will retry on shard 0.")


class ContestWebServer(WebService):
    """Service that runs the web server serving the contestants.

    """
    def __init__(self, shard: int, contest_id: int | None = None):
        parameters = {
            "static_files": [("cms.server", "static"),
                             ("cms.server.contest", "static")],
            "cookie_secret": hex_to_bin(config.web_server.secret_key),
            "debug": config.web_server.tornado_debug,
            "is_proxy_used": None,
            "num_proxies_used": config.contest_web_server.num_proxies_used,
            "xsrf_cookies": True,
        }

        try:
            listen_address = config.contest_web_server.listen_address[shard]
            listen_port = config.contest_web_server.listen_port[shard]
        except IndexError:
            raise ConfigError("Wrong shard number for %s, or missing "
                              "address/port configuration. Please check "
                              "listen_address and listen_port "
                              "in cms.toml." % __name__)

        self.contest_id = contest_id
        self.standings_cache = StandingsCache()

        if self.contest_id is None:
            handlers = [
                (r'/', ContestListHandler),
                *PORTAL_ACCOUNT_HANDLERS,
                *PORTAL_ARCHIVE_HANDLERS,
                *PORTAL_EVENT_HANDLERS,
                *TRAINING_CONTEST_HANDLERS,
                *TRAINING_HANDLERS,
                (r'/([^/]+)', MainHandler),
            ]
            for h in HANDLERS:
                handlers.append((r'/([^/]+)' + h[0],) + h[1:])
        else:
            handlers = [*HANDLERS, (r"/", MainHandler)]

        super().__init__(
            listen_port,
            handlers,
            parameters,
            shard=shard,
            listen_address=listen_address)

        self.wsgi_app = SharedDataMiddleware(
            self.wsgi_app, {"/docs": config.contest_web_server.docs_path
                            or config.contest_web_server.stl_path},
            cache=True, cache_timeout=SECONDS_IN_A_YEAR,
            fallback_mimetype="application/octet-stream")

        self.jinja2_environment = CWS_ENVIRONMENT

        sync_portal_accounts(names_only=self.contest_id is not None)
        if self.contest_id is None and shard == 0:
            # Portal signups are enrolled in their creation transaction.
            # The recurring pass covers accounts added by admin tools.
            self.add_timeout(sync_portal_accounts, None, 300)

        # This is a dictionary (indexed by user ID) of pending
        # notification. Things like "Yay, your submission went
        # through.", not things like "Your question has been replied",
        # that are handled by the db. Each user ID points to a list
        # of tuples (timestamp, subject, text, level).
        self.notifications: dict[int, list[tuple[datetime, str, str, str]]] = {}

        # Retrieve the available translations.
        self.translations = get_translations()

        self.evaluation_service = self.connect_to(
            ServiceCoord("EvaluationService", 0))
        self.scoring_service = self.connect_to(
            ServiceCoord("ScoringService", 0))

        ranking_enabled = len(config.proxy_service.rankings) > 0
        self.proxy_service = self.connect_to(
            ServiceCoord("ProxyService", 0),
            must_be_present=ranking_enabled)

    def add_notification(
        self, user_id: int, timestamp: datetime, subject: str, text: str, level: str
    ):
        """Store a new notification to send to a user at the first
        opportunity (i.e., at the first request fot db notifications).

        user_id: the user to notify.
        timestamp: the time of the notification.
        subject: subject of the notification.
        text: body of the notification.
        level: one of NOTIFICATION_* (defined above)

        """
        self.notifications.setdefault(user_id, []).append((timestamp, subject, text, level))
