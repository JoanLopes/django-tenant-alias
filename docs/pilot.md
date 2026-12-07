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

The integration suite passed all 23 tests on the isolated MySQL 8.0.44 server. It exercises concurrent registration, a fresh migration subprocess, creation and resume, ownership checks, WSGI and ASGI requests, authorization, Django REST Framework, buffered and streaming responses, nested scopes, transactions, M2M, historical data migrations and tenant management commands. A dedicated test starts a web process with a separate account granted access to the catalog lookup and a tenant table. Clean wheel and source distributions built locally and include the MIT license and SPDX metadata.

The SQLite matrix run also passed 23 tests with 5 server-specific tests skipped. Run it with `DTA_BACKEND=sqlite python -m pytest`; server runs select `mysql`, `mariadb` or `postgresql` and require the matching disposable Compose service and credentials. These counts describe the runs recorded here and are not claims about unexecuted engine/version combinations.

## Release work

The project uses the MIT License. This pilot was validated locally; hosted workflow runs and staging evaluation are deferred. Before a future release, build and inspect artifacts from the intended release commit, check the distribution name on PyPI, and make an explicit release decision. TestPyPI and production publishing require a maintainer's account and release decision.

The recorded pilot covers one MySQL database per tenant with reads on its primary. The project design also covers MariaDB databases, PostgreSQL schemas (one per tenant), and SQLite files beside the catalog (one per tenant); those engine-specific combinations require their own validation before results or version support are claimed. django CMS integration, site-specific URL resolution, tenant-aware caching, background task propagation and replicas are outside this pilot.
