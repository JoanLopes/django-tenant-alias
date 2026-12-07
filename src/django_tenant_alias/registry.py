import re
import shlex
from copy import deepcopy
from pathlib import Path
from threading import Lock
from uuid import UUID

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
        destination = storage
        if vendor == "sqlite":
            if not re.fullmatch(r"dta_[0-9a-f]{32}", storage):
                raise ImproperlyConfigured(
                    "SQLite tenant storage identifier is invalid"
                )
            catalog_path = config["NAME"]
            if catalog_path == ":memory:" or not Path(catalog_path).is_absolute():
                raise ImproperlyConfigured(
                    "SQLite tenant catalogs must use an absolute file path"
                )
            file_path = Path(catalog_path).resolve().parent / f"{storage}.sqlite3"
            destination = f"{file_path.as_uri()}?mode=rw"
            config["OPTIONS"] = dict(config.get("OPTIONS", {}), uri=True)
        if vendor == "postgresql":
            destination = config["NAME"]
            if not re.fullmatch(r"dta_[0-9a-f]{32}", storage):
                raise ImproperlyConfigured(
                    "PostgreSQL tenant schema identifier is invalid"
                )
            options = config["OPTIONS"].get("options", "")
            tokens = shlex.split(options)
            safe_tokens = []
            index = 0
            while index < len(tokens):
                token = tokens[index]
                if token == "-c" and index + 1 < len(tokens):
                    directive = tokens[index + 1]
                    if directive.split("=", 1)[0].strip() == "search_path":
                        index += 2
                        continue
                    safe_tokens.extend(tokens[index : index + 2])
                    index += 2
                    continue
                if (
                    token.startswith("-c")
                    and token[2:].split("=", 1)[0] == "search_path"
                ):
                    index += 1
                    continue
                safe_tokens.append(token)
                index += 1
            config["OPTIONS"]["options"] = shlex.join(
                [*safe_tokens, "-c", f"search_path={storage}"]
            )
        config.update(NAME=destination, ATOMIC_REQUESTS=False, CONN_MAX_AGE=0)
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
