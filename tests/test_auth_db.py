"""
Tests du mode « base de données » de l'auth et du flash (sessions/messages
partagés entre instances) + hachage PBKDF2 — exécutés via l'interpréteur.
"""
import os
import subprocess
import sys

import pytest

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


PROG = '''use "oktopios_framework/auth.okp"
use "oktopios_framework/flash.okp"
inject File

var db = "{db}"
if (File.exists(db) == true) {{ File.remove(db) }}

var a = new Auth()
a.useDatabase(db)
var h = a.hashPassword("secret")
print("ok=" + a.verify("secret", h))
print("bad=" + a.verify("nope", h))

var tok = a.loginAs("patron", "admin")
print("user=" + a.userFor(tok))
print("role=" + a.roleFor(tok))
a.logout(tok)
print("gone=" + a.userFor(tok))

var fb = new FlashBag()
fb.useDatabase(db)
fb.add("k", "success", "Enregistre")
var p1 = fb.pull("k")
var c1 = 0
for (m in p1) {{ c1 = c1 + 1 }}
print("f1=" + c1)
var p2 = fb.pull("k")
var c2 = 0
for (m in p2) {{ c2 = c2 + 1 }}
print("f2=" + c2)
'''


def test_auth_and_flash_database_mode(tmp_path):
    db = str(tmp_path / "a.db").replace("\\", "/")
    app = tmp_path / "prog.okp"
    app.write_text(PROG.format(db=db), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "vm.main", str(app)],
        cwd=REPO_ROOT, env=_child_env(),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
    )
    out = proc.stdout.decode("utf-8", "replace")
    assert "ok=True" in out, out          # PBKDF2 verify
    assert "bad=False" in out, out
    assert "user=patron" in out, out      # session lue en base
    assert "role=admin" in out, out
    assert "gone=None" in out, out        # logout supprime la session en base
    assert "f1=1" in out, out             # flash en base
    assert "f2=0" in out, out             # one-shot (vidé)
