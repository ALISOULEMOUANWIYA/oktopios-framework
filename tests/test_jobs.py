"""
Tests de la file d'attente de jobs (Queue) et des tâches planifiées (Cron).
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


PROG = '''use "oktopios_framework/jobs.okp"
inject DataImport
inject File

var db = "{db}"
if (File.exists(db) == true) {{ File.remove(db) }}
DataImport.execSQL(db, "CREATE TABLE envois (dest TEXT)", [])

var q = new Queue(db)
q.push("email", {{ "to": "a@b.c" }})
q.push("email", {{ "to": "d@e.f" }})
q.push("sms", {{ "num": "1" }})

fun envoyer(p: any): any {{
    DataImport.execSQL(db, "INSERT INTO envois (dest) VALUES (?)", [p["to"]])
    return true
}}
var handlers = {{ "email": envoyer }}
print("traites=" + q.workOnce(handlers))
print("done=" + q.compte("done"))
print("nohandler=" + q.compte("no_handler"))
var e = DataImport.execSQL(db, "SELECT COUNT(*) AS n FROM envois", [])
print("envoyes=" + e[0]["n"])

fun echoue(p: any): any {{ return false }}
q.push("email", {{ "to": "x" }})
q.workOnce({{ "email": echoue }})
print("failed=" + q.compte("failed"))

var cron = new Cron(db)
print("due1=" + cron.due("t", 3600))
print("due2=" + cron.due("t", 3600))
'''


def test_queue_and_cron(tmp_path):
    db = str(tmp_path / "jobs.db").replace("\\", "/")
    app = tmp_path / "prog.okp"
    app.write_text(PROG.format(db=db), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "vm.main", str(app)],
        cwd=REPO_ROOT, env=_child_env(),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
    )
    out = proc.stdout.decode("utf-8", "replace")
    assert "traites=2" in out, out        # 2 jobs email traités
    assert "done=2" in out, out
    assert "nohandler=1" in out, out      # le job sms sans handler
    assert "envoyes=2" in out, out        # le handler a réellement tourné
    assert "failed=1" in out, out         # handler renvoyant false -> failed
    assert "due1=True" in out, out        # cron : dû la 1re fois
    assert "due2=False" in out, out       # pas re-dû dans l'intervalle
