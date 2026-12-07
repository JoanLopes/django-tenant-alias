from django.apps import apps
from django.conf import settings
from django.core.checks import Error, register
from django.utils.module_loading import import_string

from .conf import shared_apps, synchronous_callback
from .registry import owner_id


@register()
def tenant_configuration(app_configs, **kwargs):
    errors = []
    callback = getattr(settings, "TENANT_ALIAS_ACCESS_CHECK", None)
    try:
        callback = import_string(callback) if isinstance(callback, str) else callback
    except ImportError:
        callback = None
    if not synchronous_callback(callback):
        errors.append(
            Error(
                "Configure a synchronous TENANT_ALIAS_ACCESS_CHECK callable.",
                id="tenant_alias.E001",
            )
        )
    for alias in settings.DATABASES:
        if alias.startswith("dta_") and not owner_id(alias):
            errors.append(
                Error(
                    f"Alias {alias} uses the reserved dta_ prefix.",
                    id="tenant_alias.E002",
                )
            )
    shared = shared_apps()
    for model in apps.get_models():
        for field in (*model._meta.local_fields, *model._meta.local_many_to_many):
            relation = field.remote_field
            if relation and hasattr(relation.model, "_meta"):
                if (model._meta.app_label in shared) != (
                    relation.model._meta.app_label in shared
                ):
                    errors.append(
                        Error(
                            f"{field} crosses the shared database boundary.",
                            id="tenant_alias.E003",
                        )
                    )
    return errors
