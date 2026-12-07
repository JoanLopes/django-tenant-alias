import os

SECRET_KEY = "local-example-only"
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django_tenant_alias",
    "example_project.orders",
]
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
backend = os.environ.get("DTA_BACKEND", "mysql")
engines = {
    "mysql": "mysql.connector.django",
    "mariadb": "django.db.backends.mysql",
    "postgresql": "django.db.backends.postgresql",
    "sqlite": "django.db.backends.sqlite3",
}
if backend not in engines:
    raise RuntimeError(f"Unsupported DTA_BACKEND={backend!r}")
DATABASES = {
    "default": {
        "ENGINE": engines[backend],
        "NAME": os.environ["DTA_DATABASE"],
    }
}
if backend != "sqlite":
    DATABASES["default"].update(
        USER=os.environ["DTA_USER"],
        PASSWORD=os.environ["DTA_PASSWORD"],
        HOST=os.environ.get("DTA_HOST", "127.0.0.1"),
        PORT=os.environ.get(
            "DTA_PORT", "3306" if backend in {"mysql", "mariadb"} else "5432"
        ),
    )
DATABASE_ROUTERS = ["django_tenant_alias.router.TenantRouter"]
# A distinct alias is required by management APIs. SQLite points both aliases at
# the same local catalog; server backends use the configured administrative account.
if backend == "sqlite" or os.environ.get("DTA_ADMIN_USER"):
    TENANT_ALIAS_ADMIN_ALIAS = "provisioner"
    DATABASES["provisioner"] = {
        **DATABASES["default"],
        "USER": os.environ.get("DTA_ADMIN_USER", os.environ.get("DTA_USER", "")),
        "PASSWORD": os.environ.get(
            "DTA_ADMIN_PASSWORD", os.environ.get("DTA_PASSWORD", "")
        ),
    }

INSTALLED_APPS += [
    "django.contrib.auth",
    "django.contrib.sessions",
    "example_project.accounts",
]
TENANT_ALIAS_SHARED_APPS = ["auth", "contenttypes", "sessions", "accounts"]
TENANT_ALIAS_ACCESS_CHECK = "example_project.access.can_access"
MIDDLEWARE = [
    "django_tenant_alias.middleware.tenant_middleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
ROOT_URLCONF = "example_project.urls"
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
