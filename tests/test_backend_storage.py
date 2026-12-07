from pathlib import Path
from uuid import uuid4

from django.db import connections

from django_tenant_alias.registry import register_database


def test_register_sqlite_destination_does_not_create_file(tmp_path):
    from django.conf import settings

    identity = uuid4()
    catalog = tmp_path / "catalog.sqlite3"
    settings.DATABASES["backend_sqlite_test"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(catalog),
    }
    connections.settings = {**connections.settings, "backend_sqlite_test": settings.DATABASES["backend_sqlite_test"]}
    alias = register_database(identity, f"dta_{identity.hex}", source="backend_sqlite_test")
    configured = connections.settings[alias]
    assert configured["NAME"] == f"file:{tmp_path / f'dta_{identity.hex}.sqlite3'}?mode=rw"
    assert configured["OPTIONS"]["uri"] is True
    assert not Path(tmp_path / f"dta_{identity.hex}.sqlite3").exists()


def test_postgresql_alias_search_path_is_single_tenant_schema():
    from django.conf import settings

    identity = uuid4()
    settings.DATABASES["backend_postgres_test"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "catalog",
    }
    connections.settings = {**connections.settings, "backend_postgres_test": settings.DATABASES["backend_postgres_test"]}
    alias = register_database(identity, f"dta_{identity.hex}", source="backend_postgres_test")
    configured = connections.settings[alias]
    assert configured["NAME"] == "catalog"
    assert configured["OPTIONS"]["options"] == f"-c search_path=dta_{identity.hex}"
