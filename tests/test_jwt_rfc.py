"""
Conformité RFC 7515/7519 du JWT HS256 : signature = base64url (sans
remplissage) des octets BRUTS du HMAC-SHA256, et vérification du claim `exp`.
Point 5.1 du rapport Oktopios Learn.
"""
import base64
import hashlib
import hmac
import json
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


def _run_okp(code, tmp_path):
    f = tmp_path / "prog.okp"
    f.write_text(code, encoding="utf-8")
    r = subprocess.run(
        [sys.executable, "-m", "vm.main", str(f)],
        cwd=REPO_ROOT, env=_child_env(),
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    # vm.main ajoute un pied de page "[Process finished ...]" sur stdout.
    lines = [ln for ln in r.stdout.splitlines()
             if ln.strip() and not ln.startswith("[Process finished")]
    return "\n".join(lines)


def _b64url_decode(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def test_jwt_signature_is_rfc_compliant(tmp_path):
    out = _run_okp(
        'use "oktopios_framework/jwt.okp"\n'
        'var jwt = new Jwt("ma-cle-secrete")\n'
        'print(jwt.signer({ "sub": "awa", "role": "admin" }))\n',
        tmp_path,
    )
    token = out.strip().splitlines()[-1]
    h, p, s = token.split(".")

    # 1. Aucun remplissage '=' dans les trois segments.
    assert "=" not in token

    # 2. Signature = base64url des octets bruts du HMAC-SHA256 (pas du hex).
    raw = hmac.new(b"ma-cle-secrete", (h + "." + p).encode(), hashlib.sha256).digest()
    expected = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    assert s == expected

    # 3. Header et payload décodables en JSON.
    assert json.loads(_b64url_decode(h)) == {"alg": "HS256", "typ": "JWT"}
    assert json.loads(_b64url_decode(p)) == {"sub": "awa", "role": "admin"}


def test_jwt_roundtrip_and_tampering(tmp_path):
    out = _run_okp(
        'use "oktopios_framework/jwt.okp"\n'
        'var jwt = new Jwt("k")\n'
        'var t = jwt.signer({ "sub": "awa" })\n'
        'print(jwt.verifier(t)["sub"])\n'
        'print(jwt.verifier(t + "x"))\n',
        tmp_path,
    )
    lines = out.strip().splitlines()
    assert lines[-2] == "awa"       # round-trip
    assert lines[-1] == "null"      # signature trafiquée rejetée


def test_jwt_exp_claim_rejected_when_expired(tmp_path):
    out = _run_okp(
        'use "oktopios_framework/jwt.okp"\n'
        'var jwt = new Jwt("k")\n'
        'var bon = jwt.signerExp({ "sub": "awa" }, 3600)\n'
        'print(jwt.verifier(bon) != null)\n'          # non expiré -> true
        'var vieux = jwt.signer({ "sub": "awa", "exp": 1 })\n'
        'print(jwt.verifier(vieux))\n',               # exp dans le passé -> null
        tmp_path,
    )
    lines = out.strip().splitlines()
    assert lines[-2] == "true"
    assert lines[-1] == "null"
