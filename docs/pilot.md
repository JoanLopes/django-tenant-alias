# Local pilot

The example application owns its catalog, memberships and order models. All records in this pilot were synthetic.

| Check | Local observation |
| --- | --- |
| Environment | CPython 3.12.16, Django 5.2.16, MySQL 8.0.44, MySQL Connector/Python 8.4.0, DRF 3.15.2 |
| Initial catalog migration | 2.172 seconds |
| Tenant provisioning with migrations | 0.597 seconds for the first tenant and 0.576 seconds for the second |
| Warm tenant resolution | Median 0.732 ms over 50 catalog lookups and alias resolutions |
| MySQL connections | Server high-water mark of 15 since startup, including earlier integration tests |
| Data isolation | Concurrent requests for order 42 returned each tenant's own description |
| Access control | An editor requesting the other tenant received 403. A disabled tenant returned 404. |

Timings come from one local Docker run. Use the example pilot to obtain a baseline on the intended deployment hardware.

## Verification coverage

The integration suite exercises concurrent registration, a fresh migration subprocess, creation and resume, ownership checks, WSGI and ASGI requests, authorization, Django REST Framework, buffered and streaming responses, nested scopes, transactions, M2M, historical data migrations and tenant management commands. A dedicated test starts a web process with a separate account granted access to the catalog lookup and a tenant table.

## Release work

Select a distribution license, run the workflow on the hosted CI provider, and evaluate the pilot in staging. Build the distribution artifacts from the release commit and check the distribution name on PyPI at release time. TestPyPI and production publishing require a maintainer's account and release decision.

The tested scope is one MySQL database per tenant with reads on its primary. django CMS integration, site-specific URL resolution, tenant-aware caching, background task propagation, other database engines and replicas are outside this pilot.
