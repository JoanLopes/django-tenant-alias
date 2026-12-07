from contextlib import contextmanager
import fcntl
from hashlib import sha256
import os
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections, transaction

from .conf import hook, shared_alias
from .models import Tenant
from .registry import register_database


def catalog():
    return Tenant.objects.using(shared_alias())


def runtime_alias(name):
    tenant = catalog().get(name=name, status=Tenant.Status.READY.value)
    if tenant.name != name:
        raise Tenant.DoesNotExist
    return register_database(tenant.id, tenant.storage_name, source=shared_alias())


def admin_source():
    alias = getattr(settings, "TENANT_ALIAS_ADMIN_ALIAS", None)
    if not alias or alias == shared_alias():
        raise ImproperlyConfigured(
            "Configure a separate TENANT_ALIAS_ADMIN_ALIAS for management commands"
        )
    return alias


def management_alias(tenant):
    return register_database(
        tenant.id, tenant.storage_name, source=admin_source(), administrative=True
    )


@contextmanager
def management_lock():
    source = connections[admin_source()]
    catalog_name = connections[shared_alias()].settings_dict["NAME"]
    lock_name = sha256(("django-tenant-alias:" + catalog_name).encode()).hexdigest()
    if source.vendor == "sqlite":
        lock_path = Path(catalog_name).resolve().parent / f".{lock_name}.lock"
        with lock_path.open("a+") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        return
    if source.vendor == "postgresql":
        lock_id = int(lock_name[:16], 16) - (1 << 63)
        with source.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [lock_id])
            try:
                yield
            finally:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [lock_id])
        return
    if source.vendor != "mysql":
        raise ImproperlyConfigured(f"Unsupported tenant database vendor: {source.vendor}")
    with source.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, 30)", [lock_name])
        if cursor.fetchone()[0] != 1:
            raise CommandError("Timed out waiting for the tenant management lock")
        try:
            yield
        finally:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [lock_name])
            cursor.fetchone()


def prepare_storage(tenant, alias):
    name = tenant.storage_name
    admin = connections[admin_source()]
    if admin.vendor == "sqlite":
        path = (
            Path(connections[shared_alias()].settings_dict["NAME"]).resolve().parent
            / f"{name}.sqlite3"
        )
        exists = path.exists()
        if exists and not tenant.storage_created:
            raise CommandError(f"Verify ownership of existing storage {path} before resuming")
        if not exists and tenant.storage_created:
            raise CommandError(f"Previously provisioned storage {path} is missing")
        if not exists:
            try:
                descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
            except FileExistsError as exc:
                raise CommandError(
                    f"Storage {path} was concurrently reserved; ownership is uncertain"
                ) from exc
        with connections[alias].cursor() as cursor:
            if not exists:
                cursor.execute(
                    "CREATE TABLE dta_storage_owner (tenant_id TEXT PRIMARY KEY)"
                )
                cursor.execute("INSERT INTO dta_storage_owner VALUES (%s)", [tenant.id.hex])
                catalog().filter(pk=tenant.pk).update(storage_created=True)
        verify_owner(tenant, alias)
        return
    with admin.cursor() as cursor:
        if admin.vendor == "postgresql":
            cursor.execute(
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s",
                [name],
            )
        elif admin.vendor == "mysql":
            cursor.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name = %s", [name])
        else:
            raise ImproperlyConfigured(f"Unsupported tenant database vendor: {admin.vendor}")
        exists = cursor.fetchone() is not None
        if exists and not tenant.storage_created:
            raise CommandError(
                f"Verify ownership of existing database {name} before resuming"
            )
        if not exists and tenant.storage_created:
            raise CommandError(f"Previously provisioned database {name} is missing")
        if not exists:
            if admin.vendor == "postgresql":
                cursor.execute(f"CREATE SCHEMA {admin.ops.quote_name(name)}")
            else:
                cursor.execute(
                    f"CREATE DATABASE {admin.ops.quote_name(name)} CHARACTER SET utf8mb4"
                )
    with connections[alias].cursor() as cursor:
        if not exists:
            cursor.execute(
                "CREATE TABLE dta_storage_owner (tenant_id CHAR(32) PRIMARY KEY)"
            )
            cursor.execute("INSERT INTO dta_storage_owner VALUES (%s)", [tenant.id.hex])
            catalog().filter(pk=tenant.pk).update(storage_created=True)
    verify_owner(tenant, alias)


def verify_owner(tenant, alias):
    with connections[alias].cursor() as cursor:
        cursor.execute("SELECT tenant_id FROM dta_storage_owner")
        if cursor.fetchall() != [(tenant.id.hex,)]:
            raise CommandError(
                f"Cannot verify ownership of database {tenant.storage_name}"
            )


def provision(name, *, resume=False):
    with management_lock():
        tenant = catalog().filter(name=name).first()
        if resume:
            if tenant is None or tenant.status not in (
                Tenant.Status.FAILED,
                Tenant.Status.PROVISIONING,
            ):
                raise CommandError(
                    "Only failed or interrupted provisioning can be resumed"
                )
        elif tenant:
            raise CommandError(f"Tenant {name} already exists")
        else:
            tenant = Tenant(name=name)
            try:
                tenant.full_clean(validate_unique=False)
            except ValidationError as exc:
                raise CommandError(str(exc)) from exc
            tenant.save(using=shared_alias(), force_insert=True)
        row = catalog().filter(pk=tenant.pk)
        row.update(status=Tenant.Status.PROVISIONING.value)
        alias = management_alias(tenant)
        try:
            prepare_storage(tenant, alias)
            from .context import _scope

            with _scope(name, alias, authorized=True):
                call_command("migrate", database=alias, interactive=False, verbosity=0)
                initialize = hook("TENANT_ALIAS_INITIALIZE")
                if initialize:
                    with transaction.atomic(using=alias):
                        initialize(tenant, alias)
            row.update(status=Tenant.Status.READY.value)
        except Exception:
            row.update(status=Tenant.Status.FAILED.value)
            raise
        finally:
            connections[alias].close()
