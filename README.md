# Django Tenant Alias

Route Django ORM queries to a dedicated MySQL database for each tenant. A shared catalog maps a public tenant name to an immutable UUID. Django aliases and database names derive from that UUID. The catalog, authentication and memberships live in the shared database.

Development version `0.1.0.dev0`. The local integration pilot uses Python 3.12, Django 5.2.16, MySQL 8.0.44, MySQL Connector/Python 8.4.0 and Django REST Framework 3.15.2.

## Try the two-tenant example

From a source checkout, with Python 3.12 and Docker Compose installed, run the following commands. The Compose service uses loopback port 3307 and creates a fresh example catalog on first startup. The credentials below belong to this disposable service.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]' Django==5.2.16 mysql-connector-python==8.4.0 djangorestframework==3.15.2
docker compose up -d --wait
export DTA_HOST=127.0.0.1 DTA_PORT=3307 DTA_DATABASE=pilot_catalog
export DTA_USER=root DTA_PASSWORD=local-test
export DTA_ADMIN_USER=root DTA_ADMIN_PASSWORD=local-test
export DJANGO_SETTINGS_MODULE=example_project.settings
python -m example_project.pilot
```

The pilot creates two tenants and an editor for each. It writes order 42 to each database, requests both orders concurrently, checks a denied request, verifies migrations, then disables one tenant. Run it against a fresh example catalog. The pytest suite creates unique catalogs for repeated runs. It requires a disposable MySQL server, administrative test credentials and the `mysql` CLI for the `dbshell` test.

## Configure an application

1. Add `django_tenant_alias` to `INSTALLED_APPS` and `django_tenant_alias.router.TenantRouter` to `DATABASE_ROUTERS` before routers that would select a database for these apps.
2. Add `django_tenant_alias.middleware.tenant_middleware` before middleware that consumes tenant data. Configure session and authentication middleware for Django views that authenticate with a session.
3. Set `TENANT_ALIAS_SHARED_ALIAS` to the catalog alias (default `default`). Set `TENANT_ALIAS_SHARED_APPS` to every shared app label or dotted app name, including your membership app, user model app and its dependencies. The package always places its own catalog in the shared database. Other app models are tenant-scoped. Keep each FK, M2M and multi-table inheritance chain in one database.
4. Set `TENANT_ALIAS_ACCESS_CHECK` to a synchronous callable or dotted path that accepts `(user, tenant_name)` and returns `True` when the user has access. Store membership information in a shared model.
5. Configure the shared connection with the MySQL host and runtime credentials. Each runtime alias uses that profile with its own database name. In management processes, configure a second connection profile on the same server and set `TENANT_ALIAS_ADMIN_ALIAS` to its alias. Give the management process DDL privileges on the shared catalog for initial setup and migrations, and its administrative profile the privileges to create and migrate tenant databases. Grant the runtime account only the catalog and tenant table access the application needs. Supply administrative credentials only to management processes.

The sample [settings](example_project/settings.py), [membership check](example_project/access.py) and [views](example_project/urls.py) form a working configuration.

## Query from a request or trusted job

Send the tenant name in `X-Tenant`. Decorate Django tenant endpoints with `tenant_access_required`. Add `django_tenant_alias.permissions.TenantAccessPermission` to the permissions on DRF tenant endpoints. Shared-only endpoints can run without a header. A missing or unverified context raises `TenantAccessError` on the first routed tenant operation. Unknown or disabled tenant headers return HTTP 404.

```python
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from example_project.orders.models import Order
from django_tenant_alias.access import tenant_access_required
from django_tenant_alias.context import tenant_context
from django_tenant_alias.db import tenant_atomic, tenant_on_commit


@tenant_access_required
def order_detail(request, pk):
    return JsonResponse({"description": get_object_or_404(Order, pk=pk).description})


# For trusted jobs that already know which tenant to process.
with tenant_context(name), tenant_atomic():
    order = Order.objects.create(description="First order")
    tenant_on_commit(lambda: notify(name, order.pk))
```

Use `tenant_connection()` for tenant SQL. Pass an authorized iterable to `tenant_iterator()` when a streaming response needs ORM access while its body is consumed. These helpers live in `django_tenant_alias.db` and `django_tenant_alias.context` respectively. In async views, put the entire transactional operation in a synchronous function and call it with `sync_to_async`.

Runtime entry checks catalog status. Existing work can finish after a tenant is disabled. Detached work must open its own scope. A shared runtime account can access every database covered by its SQL grants. Treat explicit aliases, raw connections and trusted contexts as privileged application code. Keep model instances, lazy or cached querysets, and bulk input within their originating unit of work. Django supplies instance hints for some operations and resolves a lazy queryset when it is evaluated.

## Operate the catalog

```sh
python -m django migrate_tenants
python -m django create_tenant acme
python -m django showmigrations_tenants
python -m django migrate_tenants --check
python -m django tenant_command acme shell
python -m django tenant_command acme loaddata example_orders.json
python -m django tenant_command acme dbshell
python -m django disable_tenant acme
```

Provisioning reserves the UUID, creates the physical database and ownership marker, migrates it, and optionally calls `TENANT_ALIAS_INITIALIZE(tenant, alias)` in a tenant transaction before marking the tenant ready. Configure the initializer as an idempotent callable or dotted path. Use the supplied alias with historical models in migrations via `schema_editor.connection.alias`.

After a failed or interrupted creation, run `create_tenant NAME --resume`. If the database exists but its origin is uncertain, the command stops for operator reconciliation and preserves the storage. Review partially applied MySQL DDL before retrying a migration that failed mid-operation. Fleet migrations lock the operation on a single MySQL connection, migrate the catalog first, then report results for each ready tenant. A tenant failure results in a nonzero exit code after the remaining tenants are processed. Credential rotation requires restarting workers.

## Verify a build

```sh
python -m pytest
python -m build
```

The workflow is available for manual dispatch; validate changes locally before considering it. The [pilot report](docs/pilot.md) records local results and release guidance.
