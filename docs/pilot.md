# Local pilot

The example application owns its catalog, memberships and order models. All records in this pilot were synthetic.

| Check | Local observation |
| --- | --- |
| Environment | CPython 3.12.16, Django 5.2.16, MySQL 8.0.44, MySQL Connector/Python 8.4.0, DRF 3.15.2 |
| Initial catalog migration | 2.160 seconds |
| Tenant provisioning with migrations | 0.568 seconds for the first tenant and 0.602 seconds for the second |
| Warm tenant resolution | Median 0.637 ms over 50 catalog lookups and alias resolutions |
| MySQL connections | Server high-water mark of 18 since startup, including the integration suite |
| Data isolation | Concurrent requests for order 42 returned each tenant's own description |
| Access control | An editor requesting the other tenant received 403. A disabled tenant returned 404. |

Timings come from one local Docker run. Use the example pilot to obtain a baseline on the intended deployment hardware.

## Verification coverage

The historical MySQL pilot passed 23 tests on isolated MySQL 8.0.44. The current backend matrix, after the final core commit, is:

| Backend and versions | Result |
| --- | ---: |
| MySQL 8.0.44 / Connector-Python 8.4.0 | 25 passed, 4 skipped |
| MariaDB 11.4.7 / mysqlclient 2.3.2 | 25 passed, 4 skipped |
| PostgreSQL 16.15 / psycopg 3.3.9 | 27 passed, 2 skipped |
| SQLite 3.53.1 | 23 passed, 6 skipped |

All four example pilots completed isolation, authorization, migration and disabled-tenant checks. Run SQLite with `DTA_BACKEND=sqlite python -m pytest`; server runs select `mysql`, `mariadb` or `postgresql` and require the matching disposable Compose service and credentials. The `dbshell` tests additionally require the native `mysql`, `psql` and `sqlite3` CLIs on `PATH`.

## Release work

The project uses the MIT License. This pilot was validated locally; hosted workflow runs and staging evaluation are deferred. Before a future release, build and inspect artifacts from the intended release commit, check the distribution name on PyPI, and make an explicit release decision. TestPyPI and production publishing require a maintainer's account and release decision.

The recorded pilot covers one MySQL database per tenant with reads on its primary. The completed matrix additionally covers MariaDB databases, PostgreSQL schemas (one per tenant), and SQLite files beside the catalog (one per tenant). django CMS integration, site-specific URL resolution, tenant-aware caching, background task propagation and replicas are outside this pilot.
