from contextlib import contextmanager

from django.db import connections, transaction

from .context import require_alias


@contextmanager
def tenant_atomic(*, savepoint=True, durable=False):
    with transaction.atomic(
        using=require_alias(), savepoint=savepoint, durable=durable
    ):
        yield


def tenant_connection():
    return connections[require_alias()]


def tenant_on_commit(callback, *, robust=False):
    transaction.on_commit(callback, using=require_alias(), robust=robust)
