import os
import subprocess
import sys
import uuid

import django
import pytest

BACKEND = os.environ.get("DTA_BACKEND", "mysql")


def _create_catalog(name):
    if BACKEND in {"mysql", "mariadb"}:
        import mysql.connector

        with (
            mysql.connector.connect(
                host=os.environ.get("DTA_HOST", "127.0.0.1"),
                port=int(os.environ.get("DTA_PORT", "3306")),
                user=os.environ["DTA_USER"],
                password=os.environ["DTA_PASSWORD"],
            ) as db,
            db.cursor() as cursor,
        ):
            cursor.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
    elif BACKEND == "postgresql":
        import psycopg

        conninfo = {
            "host": os.environ.get("DTA_HOST", "127.0.0.1"),
            "port": int(os.environ.get("DTA_PORT", "5432")),
            "user": os.environ["DTA_USER"],
            "password": os.environ["DTA_PASSWORD"],
            "dbname": "postgres",
            "autocommit": True,
        }
        with psycopg.connect(**conninfo) as db, db.cursor() as cursor:
            cursor.execute(f'CREATE DATABASE "{name}"')
    elif BACKEND == "sqlite":
        import tempfile
        from pathlib import Path

        root_temp = tempfile.TemporaryDirectory(prefix="dta-test-")
        root = Path(root_temp.name)
        os.environ["DTA_SQLITE_ROOT"] = str(root)
        os.environ["DTA_DATABASE"] = str(root / "catalog.sqlite3")
        Path(os.environ["DTA_DATABASE"]).touch()
        return root_temp
    else:
        raise RuntimeError(f"Unknown DTA_BACKEND={BACKEND!r}")
    os.environ["DTA_DATABASE"] = name


@pytest.fixture(scope="session", autouse=True)
def environment():
    # Each run gets a fresh catalog on the explicitly selected disposable server.
    temporary = _create_catalog("dta_test_" + uuid.uuid4().hex)
    os.environ["DJANGO_SETTINGS_MODULE"] = "example_project.settings"
    if BACKEND != "sqlite":
        os.environ.setdefault("DTA_ADMIN_USER", os.environ["DTA_USER"])
        os.environ.setdefault("DTA_ADMIN_PASSWORD", os.environ["DTA_PASSWORD"])
    django.setup()
    yield
    if temporary:
        temporary.cleanup()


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
