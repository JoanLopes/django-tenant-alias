import re
from copy import deepcopy
from threading import Lock
from uuid import UUID

from django.core.exceptions import ImproperlyConfigured
from django.db import connections

from .adapters import get_adapter

_lock = Lock()
_owners = {}


def register_database(
    identity: UUID, storage: str, *, source="default", administrative=False
) -> str:
    """Publish a complete connection configuration before Django opens its wrapper."""
    prefix = "dta_admin_" if administrative else "dta_"
    alias = prefix + identity.hex
    with _lock:
        snapshot = connections.settings
        owner = (identity, storage, source)
        if alias in snapshot:
            if _owners.get(alias) != owner:
                raise ImproperlyConfigured(f"Database alias {alias} is already in use")
            return alias
        config = deepcopy(snapshot[source])
        config.setdefault("OPTIONS", {})
        backend = connections[source]
        adapter = get_adapter(backend)
        vendor = backend.vendor
        conflicting = set(config["OPTIONS"]) & {
            "database",
            "dbname",
            "db",
            "service",
            "servicefile",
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
        if vendor in {"sqlite", "postgresql"} and not re.fullmatch(
            r"dta_[0-9a-f]{32}", storage
        ):
            raise ImproperlyConfigured(f"Invalid {vendor} tenant storage identifier")
        config = adapter.connection_settings(config, storage)
        config.update(ATOMIC_REQUESTS=False, CONN_MAX_AGE=0)
        # Keep Django's normalized connection settings complete for the handler.
        config.setdefault("AUTOCOMMIT", True)
        config.setdefault("ATOMIC_REQUESTS", False)
        config.setdefault("CONN_MAX_AGE", 0)
        config.setdefault("CONN_HEALTH_CHECKS", False)
        config.setdefault("OPTIONS", {})
        config.setdefault("TIME_ZONE", None)
        config.setdefault("USER", "")
        config.setdefault("PASSWORD", "")
        config.setdefault("HOST", "")
        config.setdefault("PORT", "")
        config.setdefault("TEST", {})
        # Keep existing iterators (e.g. Django request cleanup) on their snapshot.
        _owners[alias] = owner
        connections.settings = {**snapshot, alias: config}
    return alias


def owner_id(alias):
    entry = _owners.get(alias)
    return entry[0] if entry else None
