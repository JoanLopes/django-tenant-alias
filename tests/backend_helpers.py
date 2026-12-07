import os
from pathlib import Path

from django.db import connections


def backend():
    return os.environ.get("DTA_BACKEND", "mysql")


def create_unowned_storage(storage):
    """Create an empty real destination to exercise uncertain ownership handling."""
    from django.conf import settings

    config = settings.DATABASES["default"]
    kind = backend()
    with connections["default"].cursor() as cursor:
        if kind in {"mysql", "mariadb"}:
            cursor.execute(
                f"CREATE DATABASE {connections['default'].ops.quote_name(storage)}"
            )
        elif kind == "postgresql":
            cursor.execute(
                f"CREATE SCHEMA {connections['default'].ops.quote_name(storage)}"
            )
        else:
            path = Path(config["NAME"]).parent / f"{storage}.sqlite3"
            path.touch(exist_ok=False)


def dbshell_query(storage):
    kind = backend()
    if kind in {"mysql", "mariadb"}:
        return ["-Nse", "SELECT DATABASE()"], storage
    if kind == "postgresql":
        return ["-Atc", "SELECT current_schema()"], storage
    return ["SELECT tenant_id FROM dta_storage_owner;"], storage.removeprefix("dta_")
