from asgiref.sync import iscoroutinefunction
from django.apps import apps
from django.conf import settings
from django.utils.module_loading import import_string


def shared_alias():
    return getattr(settings, "TENANT_ALIAS_SHARED_ALIAS", "default")


def shared_apps():
    configured = set(
        getattr(
            settings,
            "TENANT_ALIAS_SHARED_APPS",
            (
                "django.contrib.auth",
                "django.contrib.contenttypes",
                "django.contrib.sessions",
                "django.contrib.admin",
            ),
        )
    )
    return {"django_tenant_alias"} | {
        app.label
        for app in apps.get_app_configs()
        if app.label in configured or app.name in configured
    }


def hook(setting):
    value = getattr(settings, setting, None)
    return import_string(value) if isinstance(value, str) else value


def synchronous_callback(value):
    return callable(value) and not (
        iscoroutinefunction(value)
        or iscoroutinefunction(getattr(value, "__call__", None))
    )
