# SPDX-License-Identifier: AGPL-3.0-or-later

"""Start the MagiCP demo inside its own Compose project."""

import os
from pathlib import Path
import re
import secrets
import subprocess
import sys


ROOT = Path("/workspace")


def configure():
    config = (ROOT / "config/cms.sample.toml").read_text()
    # Keep one private key per demo container across CWS restarts.
    key = Path("/tmp/preview.key")
    if not key.exists():
        key.write_text(secrets.token_hex(16))
    values = {
        "url": '"postgresql+psycopg2://postgres@testdb:5432/previewfortesting"',
        "secret_key": f'"{key.read_text()}"',
        "portal_registration": "true",
        "public_archive": "true",
        "archive_official_scores": "true",
        "portal_admins": '["PixelPanda"]',
        "rankings": "[]",
        "listen_address": '["0.0.0.0"]',
    }
    for field, value in values.items():
        config, count = re.subn(rf"^{field} = .*", f"{field} = {value}", config,
                                count=1, flags=re.MULTILINE)
        if not count:
            raise RuntimeError(f"Missing demo option {field}")
    Path(os.environ["CMS_CONFIG"]).write_text(config)

    # Live sources, with the translations compiled when the image was built.
    package = Path("/tmp/preview/cms")
    package.mkdir(parents=True, exist_ok=True)
    for path in (ROOT / "cms").iterdir():
        link = package / path.name
        if not link.is_symlink():
            target = Path("/tmp/magicp/cms/locale") if path.name == "locale" else path
            link.symlink_to(target)


def main():
    configure()
    from cms.db import engine, init_db
    if engine.url.database != "previewfortesting" or engine.url.host != "testdb":
        raise RuntimeError("Not the isolated preview database")

    if not engine.execute("SELECT to_regclass('public.contests')").scalar():
        init_db()
    if not engine.execute("SELECT EXISTS (SELECT 1 FROM contests)").scalar():
        subprocess.run([sys.executable, ROOT / "docker/magicp/seed.py"], check=True)
    os.execlp("cmsContestWebServer", "cmsContestWebServer", "0", "-c", "ALL")


if __name__ == "__main__":
    main()
