#!/usr/bin/env python3
"""#2513: this public repo carries no secret file and no encrypted blob.

  guard [--root DIR]  red if a tracked path looks like a secret store, or gitleaks
                      (stack-secrets.gitleaks.toml) finds ciphertext or key material
  selftest            plants each mutant in a throwaway repo; every one must go red

Secrets belong in the private diegonmarcos/cloud-me-pvt-vault. Values are never printed.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

RULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stack-secrets.gitleaks.toml")
# sops *configuration* (public recipient and path rules only), no secret in it
ALLOWED = {".sops.yaml", "2_sops/sops.yaml"}
BAD_PATH = [
    r"^2_sops/",
    r"(^|/)([^/]*[._-])?secrets?\.(ya?ml|json|env|enc)(\.[^/]*)?$",
    r"\.sops\.(ya?ml|json|env)$",
    r"(^|/)\.env(\.(?!example$|sample$|template$)[^/]*)?$",
    r"\.(age|pem|key|p12|pfx|jks|keystore|kdbx|gpg|tfstate|tfvars)$",
    r"(^|/)id_(rsa|ed25519|ecdsa)$",
]


def guard(root):
    files = subprocess.run(["git", "-C", root, "ls-files", "-z"], check=True,
                           capture_output=True, text=True).stdout.split("\0")
    bad = [f for f in files if f and f not in ALLOWED and any(re.search(p, f) for p in BAD_PATH)]
    for f in bad:
        print(f"::error file={f}::secret-shaped path in a public repo; move it to cloud-me-pvt-vault")
    scan = subprocess.run(["gitleaks", "dir", "--config", RULES, "--redact", "--no-banner",
                           "--exit-code", "1", "--verbose", root]).returncode
    if scan:
        print("::error::ciphertext or key material in the tree; move it to cloud-me-pvt-vault")
    return 1 if bad or scan else 0


def selftest():
    body = "Q" * 64
    mutants = {
        "clean": ("notes.md", "the vault holds the secrets\n", 0),
        "sops-dir": ("2_sops/api.yaml", "a: b\n", 1),
        "secrets-file": ("x/signing.secrets.yaml", "a: b\n", 1),
        "dotenv": ("x/.env", "A=b\n", 1),
        "sops-value": ("x/innocent.yaml", "k: ENC[" + "AES256_GCM,data:" + body + ",iv:x]\n", 1),
        "age-armor": ("x/blob.txt", "-----BEGIN AGE " + "ENCRYPTED FILE-----\n" + body + "\n", 1),
        "age-identity": ("x/k.txt", "AGE-SECRET-" + "KEY-1" + "Q" * 58 + "\n", 1),
        "private-key": ("x/k.md", "-----BEGIN " + "PRIVATE KEY-----\n" + body + "\n", 1),
    }
    failed = 0
    for name, (path, text, want) in mutants.items():
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            os.makedirs(os.path.dirname(os.path.join(d, path)), exist_ok=True)
            with open(os.path.join(d, path), "w") as fh:
                fh.write(text)
            subprocess.run(["git", "-C", d, "add", "-f", path], check=True)
            got = subprocess.run([sys.executable, __file__, "guard", "--root", d],
                                 capture_output=True).returncode
        ok = got == want
        failed += not ok
        print(f"{'ok' if ok else 'FAIL'} {name}: exit {got}, want {want}")
    return 1 if failed else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["guard", "selftest"])
    ap.add_argument("--root", default=".")
    a = ap.parse_args()
    sys.exit(selftest() if a.cmd == "selftest" else guard(a.root))
