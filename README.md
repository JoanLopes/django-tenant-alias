# Django Tenant Alias

Route Django ORM queries to dedicated tenant storage. The supported design covers MySQL and MariaDB databases, PostgreSQL schemas (one schema per tenant), and SQLite files beside the catalog (one file per tenant). A shared catalog maps a public tenant name to an immutable UUID. Django aliases and physical storage names derive from that UUID. The catalog, authentication and memberships live in the shared database.

Development version `0.1.0.dev0`. The local integration pilot uses Python 3.12, Django 5.2.16, MySQL 8.0.44, MySQL Connector/Python 8.4.0 and Django REST Framework 3.15.2.

## Install from a checkout

Create a virtual environment, then install the package with the extra for the database backend you use:

| Database | Install command |
| --- | --- |
| SQLite | `python -m pip install -e .` |
| MySQL | `python -m pip install -e '.[mysql]'` |
| MariaDB | `python -m pip install -e '.[mariadb]'` |
| PostgreSQL | `python -m pip install -e '.[postgresql]'` |

Add `.[drf]` when using Django REST Framework. Use `.[test]` to install all drivers and test tooling.

## Try the two-tenant example

From a source checkout, with Python 3.12, Docker Compose and the native MySQL client development package installed, run the following commands. The MySQL service is exposed on loopback port 33307. The credentials below belong to this disposable service.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]' Django==5.2.16 mysql-connector-python==8.4.0 djangorestframework==3.15.2
docker compose up -d --wait mysql
docker compose exec mysql mysql -uroot -plocal-test -e \
  'CREATE DATABASE pilot_catalog CHARACTER SET utf8mb4'
export DTA_HOST=127.0.0.1 DTA_PORT=33307 DTA_DATABASE=pilot_catalog
export DTA_USER=root DTA_PASSWORD=local-test
export DTA_ADMIN_USER=root DTA_ADMIN_PASSWORD=local-test
export DJANGO_SETTINGS_MODULE=example_project.settings
python -m example_project.pilot
```

On Debian/Ubuntu, install the client headers used by the optional `mysqlclient` test dependency with `sudo apt-get install default-libmysqlclient-dev pkg-config`; on Fedora, use `sudo dnf install mysql-devel pkgconf-pkg-config`. The connector used by this quickstart is pure Python, but the test extra also exercises the native Django MySQL backend.

The pilot creates two tenants and an editor for each. It writes order 42 to each tenant store, requests both orders concurrently, checks a denied request, verifies migrations, then disables one tenant. Run it against a fresh example catalog. The recorded pilot uses a disposable MySQL server; the backend matrix below records the corresponding engine runs.

## Configure an application

1. Add `django_tenant_alias` to `INSTALLED_APPS` and `django_tenant_alias.router.TenantRouter` to `DATABASE_ROUTERS` before routers that would select a database for these apps.
2. Add `django_tenant_alias.middleware.tenant_middleware` before middleware that consumes tenant data. Configure session and authentication middleware for Django views that authenticate with a session.
3. Set `TENANT_ALIAS_SHARED_ALIAS` to the catalog alias (default `default`). Set `TENANT_ALIAS_SHARED_APPS` to every shared app label or dotted app name, including your membership app, user model app and its dependencies. The package always places its own catalog in the shared database. Other app models are tenant-scoped. Keep each FK, M2M and multi-table inheritance chain in one database.
4. Set `TENANT_ALIAS_ACCESS_CHECK` to a synchronous callable or dotted path that accepts `(user, tenant_name)` and returns `True` when the user has access. Store membership information in a shared model.
5. Configure the shared connection and the engine-specific tenant storage profile. MySQL and MariaDB use a database per tenant; PostgreSQL uses a schema per tenant in the configured database; SQLite uses a file beside the catalog per tenant. In management processes, configure a second connection profile and set `TENANT_ALIAS_ADMIN_ALIAS` to its alias. Give the management process only the DDL privileges needed for the selected engine and tenant stores; supply administrative credentials only to management processes.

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

After a failed or interrupted creation, run `create_tenant NAME --resume`. If storage exists but its origin is uncertain, the command stops for operator reconciliation and preserves it. Review partially applied DDL or schema/file state before retrying a migration that failed mid-operation. Fleet migrations serialize administrative coordination for the selected engine, migrate the catalog first, then report results for each ready tenant. A tenant failure results in a nonzero exit code after the remaining tenants are processed. Credential rotation requires restarting workers.

Engine-specific provisioning lives in [`django_tenant_alias.adapters`](src/django_tenant_alias/adapters/__init__.py): [`get_adapter()` selects the adapter](src/django_tenant_alias/adapters/__init__.py#L8-L16) from Django's connection vendor, while each adapter owns connection settings, storage creation/existence checks, and the fleet migration lock. The [`registry`](src/django_tenant_alias/registry.py#L14-L64) and [`lifecycle`](src/django_tenant_alias/lifecycle.py#L50-L72) modules retain alias snapshots and ownership markers around that contract.

## Verify a build

```sh
DTA_BACKEND=sqlite python -m pytest
python -m build
```

The test suite selects its disposable backend with `DTA_BACKEND`: `sqlite` needs no server; `mysql` and `mariadb` use the corresponding Compose service on ports 33307 and 33308; `postgresql` uses PostgreSQL on port 55432. Set `DTA_HOST`, `DTA_PORT`, `DTA_USER`, `DTA_PASSWORD` and (where needed) the administrative credentials for server backends. For example:

```sh
docker compose up -d --wait mysql
DTA_BACKEND=mysql DTA_HOST=127.0.0.1 DTA_PORT=33307 \
  DTA_USER=root DTA_PASSWORD=local-test python -m pytest

docker compose up -d --wait mariadb
DTA_BACKEND=mariadb DTA_HOST=127.0.0.1 DTA_PORT=33308 \
  DTA_USER=root DTA_PASSWORD=local-test python -m pytest

docker compose up -d --wait postgres
DTA_BACKEND=postgresql DTA_HOST=127.0.0.1 DTA_PORT=55432 \
  DTA_USER=dta DTA_PASSWORD=local-test python -m pytest
```

Recorded matrix results use Django 5.2.16; exact engine and driver versions are listed in the [pilot report](docs/pilot.md). The commands above target the disposable Compose services; repeat them when changing versions.

The final matrix recorded 31 passed and 5 skipped for MySQL and MariaDB, 33 passed and 3 skipped for PostgreSQL, and 30 passed and 6 skipped for SQLite. The `dbshell` tests require native `mysql`, `psql` and `sqlite3` command-line clients on `PATH` in addition to the Python drivers.

The workflow is available for manual dispatch; validate changes locally before considering it. The [pilot report](docs/pilot.md) records local results and release guidance.
