from .conf import shared_alias, shared_apps
from .registry import owner_id


class TenantRouter:
    def allow_migrate(self, db, app_label, **hints):
        if db == shared_alias():
            return app_label in shared_apps()
        if owner_id(db):
            return app_label not in shared_apps()
        return None
