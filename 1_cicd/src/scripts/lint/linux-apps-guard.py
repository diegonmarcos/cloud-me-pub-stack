#!/usr/bin/env python3
"""#2512: this is the machine configuration repo. Linux app source, builds and releases live in cloudy-u-linux.

  linux-apps-guard.py guard --root .   fail when an app tree, an app build or a release job is back
  linux-apps-guard.py selftest         plant each mutant and require red
"""
import os, re, subprocess, sys, tempfile

APP_PATH = re.compile(r"^(eb_c3-store|ea_cloud-superapp)/|(^|/)(Cargo\.toml|tauri\.conf\.json|go\.mod)$|\.(apk|deb|AppImage)$")
JOB = re.compile(r"gh release (create|upload)|softprops/action-gh-release|tauri-apps/tauri-action|cargo (tauri )?build")
WORKFLOW = re.compile(r"^(\.github/workflows|1_cicd/src/cicd|1_cicd/dist)/[^/]+\.ya?ml$")
ARCHIVE = re.compile(r"^(z_|z_archive/)")


def guard(root):
    bad = []
    files = subprocess.check_output(["git", "-C", root, "ls-files", "-z"], text=True).split("\0")
    for f in filter(None, files):
        if ARCHIVE.search(f):
            continue
        if APP_PATH.search(f):
            bad.append("%s: Linux app source or package; it belongs in cloudy-u-linux" % f)
        if WORKFLOW.search(f) and os.path.isfile(os.path.join(root, f)):
            for n, line in enumerate(open(os.path.join(root, f)), 1):
                if not line.lstrip().startswith("#") and JOB.search(line):
                    bad.append("%s:%d: app build or release job; it belongs in cloudy-u-linux" % (f, n))
    return bad


def selftest():
    mutants = {
        "eb_c3-store/README.md": "back\n",
        "da_app/src-tauri/tauri.conf.json": "{}\n",
        "tool/Cargo.toml": "[package]\n",
        "dist/app.deb": "x\n",
        ".github/workflows/a.yml": "      - run: gh release create v1 app\n",
        "1_cicd/src/cicd/b.yaml": "      - run: cargo tauri build\n",
        "1_cicd/dist/c.yml": "      - uses: softprops/action-gh-release@v2\n",
    }
    clean = {".github/workflows/ok.yml": "# gh release create in a comment\n      - run: nix build .#host\n",
             "z_archive/app/Cargo.toml": "[package]\n"}
    failed = 0
    for name, extra in [("clean", {})] + [(k, {k: v}) for k, v in mutants.items()]:
        with tempfile.TemporaryDirectory() as d:
            for path, body in {**clean, **extra}.items():
                os.makedirs(os.path.dirname(os.path.join(d, path)), exist_ok=True)
                open(os.path.join(d, path), "w").write(body)
            subprocess.check_call(["git", "-C", d, "init", "-q"])
            subprocess.check_call(["git", "-C", d, "add", "-A"])
            ok = bool(guard(d)) == bool(extra)
            failed += not ok
            print("PASS" if ok else "FAIL", name)
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    root = sys.argv[sys.argv.index("--root") + 1] if "--root" in sys.argv else "."
    found = guard(root)
    print("\n".join("FAIL " + b for b in found) if found else "ok guard")
    sys.exit(1 if found else 0)
