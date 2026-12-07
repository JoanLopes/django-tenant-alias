import os
import subprocess
import sys
import uuid

import django
import mysql.connector
import pytest


@pytest.fixture(scope="session", autouse=True)
def environment():
    # Allocate a fresh catalog on a disposable MySQL server for each run.
    catalog = "dta_test_" + uuid.uuid4().hex
    with (
        mysql.connector.connect(
            host=os.environ.get("DTA_HOST", "127.0.0.1"),
            port=int(os.environ.get("DTA_PORT", "3306")),
            user=os.environ["DTA_USER"],
            password=os.environ["DTA_PASSWORD"],
        ) as db,
        db.cursor() as cursor,
    ):
        cursor.execute(f"CREATE DATABASE `{catalog}`")
    os.environ.update(
        DJANGO_SETTINGS_MODULE="example_project.settings", DTA_DATABASE=catalog
    )
    os.environ.setdefault("DTA_ADMIN_USER", os.environ["DTA_USER"])
    os.environ.setdefault("DTA_ADMIN_PASSWORD", os.environ["DTA_PASSWORD"])
    django.setup()


@pytest.fixture
def manage():
    def invoke(*args, check=True, env=None):
        result = subprocess.run(
            [sys.executable, "-m", "django", *args],
            check=False,
            text=True,
            capture_output=True,
            env={**os.environ, **(env or {})},
        )

        if check and result.returncode:
            pytest.fail(result.stderr)
        return result

    return invoke
