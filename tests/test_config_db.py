"""
Config.database() : choisit le bon handle de base selon l'environnement
(chemin SQLite ou descripteur MySQL). Ne se connecte à aucune base.
"""
import os
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _child_env():
    env = dict(os.environ)
    extra = [REPO_ROOT]
    parent = os.path.dirname(REPO_ROOT)
    for sib in ("version.0.0.1", "oktopios-orm"):
        d = os.path.join(parent, sib)
        if os.path.isdir(d):
            extra.append(d)
    env["PYTHONPATH"] = os.pathsep.join(extra + [env.get("PYTHONPATH", "")])
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run(code, tmp_path):
    (tmp_path / "prog.okp").write_text(code, encoding="utf-8")
    lang = os.path.join(os.path.dirname(REPO_ROOT), "version.0.0.1")
    r = subprocess.run(
        [sys.executable, "-m", "vm.main", str(tmp_path / "prog.okp")],
        cwd=str(tmp_path), env=_child_env(),   # cwd = tmp_path pour trouver .env.*
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    return [ln for ln in r.stdout.splitlines()
            if ln.strip() and not ln.startswith("[Process finished")]


def test_config_database_sqlite(tmp_path):
    (tmp_path / ".env.local").write_text("DB_DRIVER=sqlite\nDB_PATH=mon.db\n", encoding="utf-8")
    out = _run(
        'use "oktopios_framework/config.okp"\n'
        'var c = new Config()\n'
        'c.load("local")\n'
        'print(c.database())\n',
        tmp_path,
    )
    assert out[-1] == "mon.db"


def test_config_database_mysql(tmp_path):
    (tmp_path / ".env.prod").write_text(
        "DB_DRIVER=mysql\nDB_HOST=db.example.com\nDB_USER=u\n"
        "DB_PASSWORD=secret\nDB_NAME=ma_base\nDB_PORT=3306\n",
        encoding="utf-8",
    )
    out = _run(
        'use "oktopios_framework/config.okp"\n'
        'var c = new Config()\n'
        'c.load("prod")\n'
        'var db = c.database()\n'
        'print(db["driver"])\n'
        'print(db["host"])\n'
        'print(db["database"])\n',
        tmp_path,
    )
    assert out[-3:] == ["mysql", "db.example.com", "ma_base"]
