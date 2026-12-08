from email.parser import Parser
from pathlib import Path
import subprocess
import sys
import zipfile


def test_wheel_declares_only_django_as_a_core_dependency(tmp_path):
    root = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(tmp_path)],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )

    wheel, = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        metadata_file, = (name for name in archive.namelist() if name.endswith(".dist-info/METADATA"))
        metadata = Parser().parsestr(archive.read(metadata_file).decode())

    requirements = metadata.get_all("Requires-Dist")
    assert [item for item in requirements if "; extra ==" not in item] == [
        "django<5.3,>=5.2"
    ]
    extras = metadata.get_all("Provides-Extra")
    assert {"mysql", "mariadb", "mysqlclient", "postgresql", "drf", "test"} <= set(extras)

    assert any("mysql-connector-python" in item and "extra == 'mysql'" in item for item in requirements)
    assert any("mysqlclient" in item and "extra == 'mariadb'" in item for item in requirements)
    assert any("mysql-connector-python" in item and "extra == 'test'" in item for item in requirements)
    assert any("mysqlclient" in item and "extra == 'test'" in item for item in requirements)
    assert any("psycopg" in item and "extra == 'test'" in item for item in requirements)
