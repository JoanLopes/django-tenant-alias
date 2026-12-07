from .conf import shared_alias, shared_apps
from .context import TenantAccessError, require_alias
from .registry import owner_id


class TenantRouter:
    def db_for_read(self, model, **hints):
        if model._meta.app_label in shared_apps():
            return shared_alias()
        alias = require_alias()
        instance = hints.get("instance")
        if instance is not None and instance._state.db not in (None, alias):
            raise TenantAccessError("The instance belongs to a different database")
        return alias

    db_for_write = db_for_read

    def allow_relation(self, obj1, obj2, **hints):
        shared = shared_apps()
        first = obj1._meta.app_label in shared
        second = obj2._meta.app_label in shared
        if first or second:
            return first and second
        alias = require_alias()
        return all(obj._state.db in (None, alias) for obj in (obj1, obj2))

    def allow_migrate(self, db, app_label, **hints):
        if db == shared_alias():
            return app_label in shared_apps()
        if owner_id(db):
            return app_label not in shared_apps()
        return None
