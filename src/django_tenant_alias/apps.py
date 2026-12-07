from django.apps import AppConfig


class TenantAliasConfig(AppConfig):
    name = "django_tenant_alias"

    def ready(self):
        from . import checks  # noqa: F401
