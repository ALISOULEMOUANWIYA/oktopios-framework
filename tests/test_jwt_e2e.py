"""
Tests e2e de l'authentification stateless par JWT — examples/jwt_api.okp.
"""
import http.client
import json
import os
import socket
import subprocess
import sys
import time

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(REPO_ROOT, "examples", "jwt_api.okp")


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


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


@pytest.fixture(scope="module")
def server():
    if not os.path.exists(APP):
        pytest.skip("jwt_api.okp introuvable")
    port = _free_port()
    env = _child_env()
    env["OKTOPIOS_PORT"] = str(port)
    proc = subprocess.Popen(
        [sys.executable, "-m", "vm.main", APP],
        cwd=REPO_ROOT, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    deadline = time.time() + 15
    ready = False
    while time.time() < deadline:
        if proc.poll() is not None:
            pytest.fail("serveur arrete:\n" + proc.stdout.read().decode("utf-8", "replace"))
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            c.request("GET", "/token?user=x")
            c.getresponse().read()
            c.close()
            ready = True
            break
        except OSError:
            time.sleep(0.3)
    if not ready:
        proc.terminate()
        pytest.fail("serveur non demarre")
    yield port
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _get(port, path, bearer=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Authorization": "Bearer " + bearer} if bearer else {}
    c.request("GET", path, headers=headers)
    r = c.getresponse()
    body = r.read().decode("utf-8", "replace")
    status = r.status
    c.close()
    return status, body


def _token(port, user, role=None):
    path = "/token?user=%s" % user
    if role:
        path += "&role=" + role
    _, body = _get(port, path)
    return json.loads(body)["token"]


def test_jwt_protected_requires_token(server):
    st, _ = _get(server, "/me")
    assert st == 401


def test_jwt_me_returns_claims(server):
    tok = _token(server, "awa", "user")
    st, body = _get(server, "/me", bearer=tok)
    assert st == 200
    me = json.loads(body)
    assert me["user"] == "awa" and me["role"] == "user"


def test_jwt_role_guard(server):
    user_tok = _token(server, "bob", "user")
    st, _ = _get(server, "/admin", bearer=user_tok)
    assert st == 403
    admin_tok = _token(server, "patron", "admin")
    st2, body = _get(server, "/admin", bearer=admin_tok)
    assert st2 == 200 and "Zone admin" in body


def test_jwt_rejects_tampered_token(server):
    st, _ = _get(server, "/me", bearer="abc.def.ghi")
    assert st == 401
