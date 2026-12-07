from copy import deepcopy
import re
from threading import Lock
from uuid import UUID
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.db import connections

_lock = Lock()
_owners = {}


def register_database(
    identity: UUID, storage: str, *, source="default", administrative=False
) -> str:
    """Publish a complete connection configuration before Django opens its wrapper."""
    prefix = "dta_admin_" if administrative else "dta_"
    alias = prefix + identity.hex
    if storage != f"dta_{identity.hex}" or not re.fullmatch(r"dta_[0-9a-f]{32}", storage):
        raise ImproperlyConfigured("Tenant storage identifier is invalid")
    with _lock:
        snapshot = connections.settings
        owner = (identity, storage, source)
        if alias in snapshot:
            if _owners.get(alias) != owner:
                raise ImproperlyConfigured(f"Database alias {alias} is already in use")
            return alias
        config = deepcopy(snapshot[source])
        vendor = config["ENGINE"].rsplit(".", 1)[-1]
        if vendor in {"mysql", "connector"}:
            config["ENGINE"] = "django.db.backends.mysql"
        elif vendor == "postgresql":
            config["ENGINE"] = "django.db.backends.postgresql"
        elif vendor == "sqlite3":
            config["ENGINE"] = "django.db.backends.sqlite3"
        conflicting = set(config["OPTIONS"]) & {
            "database",
            "db",
            "pool_name",
            "option_files",
            "read_default_file",
            "failover",
            "dns_srv",
        }
        if conflicting:
            raise ImproperlyConfigured(
                f"Tenant connection options can override the destination: {sorted(conflicting)}"
            )
        destination = storage
        if config["ENGINE"] == "django.db.backends.sqlite3":
            catalog_path = config["NAME"]
            if catalog_path == ":memory:" or not Path(catalog_path).is_absolute():
                raise ImproperlyConfigured("SQLite tenant catalogs must use an absolute file path")
            file_path = Path(catalog_path).resolve().parent / f"{storage}.sqlite3"
            destination = f"file:{file_path}?mode=rw"
            config["OPTIONS"] = dict(config.get("OPTIONS", {}), uri=True)
        config.update(NAME=destination, ATOMIC_REQUESTS=False, CONN_MAX_AGE=0)
        if config["ENGINE"] == "django.db.backends.postgresql":
            config["OPTIONS"] = dict(config.get("OPTIONS", {}))
            config["OPTIONS"]["options"] = f"-c search_path={storage}"
        # Keep existing iterators (e.g. Django request cleanup) on their snapshot.
        _owners[alias] = owner
        connections.settings = {**snapshot, alias: config}
    return alias


def owner_id(alias):
    entry = _owners.get(alias)
    return entry[0] if entry else None
