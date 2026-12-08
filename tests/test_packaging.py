import re
from importlib.metadata import metadata


def has_extra(requirement, extra):
    return re.search(rf"extra\s*==\s*['\"]{extra}['\"]", requirement, re.I)


def test_distribution_declares_only_django_as_a_core_dependency():
    package_metadata = metadata("django-tenant-alias")
    requirements = package_metadata.get_all("Requires-Dist")

    assert [item for item in requirements if "; extra" not in item.lower()] == [
        "django<5.3,>=5.2"
    ]
    extras = package_metadata.get_all("Provides-Extra")
    assert {"mysql", "mariadb", "mysqlclient", "postgresql", "drf", "test"} <= set(
        extras
    )

    assert any(
        "mysql-connector-python" in item and has_extra(item, "mysql")
        for item in requirements
    )
    assert any(
        "mysqlclient" in item and has_extra(item, "mariadb") for item in requirements
    )
    assert any(
        "mysqlclient" in item and has_extra(item, "mysqlclient")
        for item in requirements
    )
    assert any(
        "psycopg" in item and has_extra(item, "postgresql") for item in requirements
    )
    assert any(
        "mysql-connector-python" in item and has_extra(item, "test")
        for item in requirements
    )
    assert any(
        "mysqlclient" in item and has_extra(item, "test") for item in requirements
    )
    assert any("psycopg" in item and has_extra(item, "test") for item in requirements)
