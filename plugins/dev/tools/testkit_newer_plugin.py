"""A newer plugin under a loop: one that a scripted loop meets and would go on from (`releases`),
and a plugin home with several versions in it, each a copy whose loops start, with a `kc` whose
sessions write what a planning's do (`PluginHome`). Stdlib only.
"""

import contextlib
import io
import json
import os
import shutil
import sys
from pathlib import Path

import newer_plugin
import plugin_install
from testkit_driver import patched
from testkit_plan_loop import PHASE_BLOCK, PLAN_HEADER
from testkit_plugin_install import OURS

NEWER = "99.0.0"


class Releases:
    """What Claude Code has installed, in `tmp`, and what took a loop's process over: nothing
    does, so the loop ends as where its copy did not start."""

    def __init__(self, tmp):
        self.cache = Path(tmp).resolve() / "cache" / "aiworkflow" / "dev"
        self.file = Path(tmp) / "installed_plugins.json"
        self.took_over = []     # (script, arguments)
        self.stderr = io.StringIO()
        self.install(OURS)

    def script(self, version=NEWER, name="run_loop.py"):
        return self.cache / version / "tools" / name

    def install(self, version=NEWER, says=None, there=True):
        """`version` installed, its copy saying that it is `says`, or not `there`."""
        if there:
            for name in ("run_loop.py", "plan_loop.py"):
                self.script(version, name).parent.mkdir(parents=True, exist_ok=True)
                self.script(version, name).write_text("")
            manifest = self.cache / version / ".claude-plugin" / "plugin.json"
            manifest.parent.mkdir(exist_ok=True)
            manifest.write_text(json.dumps({"name": "dev", "version": says or version}))
        self.file.write_text(json.dumps({"version": 2, "plugins": {"dev@aiworkflow": [
            {"scope": "user", "version": version, "installPath": str(self.cache / version)}]}}))

    def out(self, *_):
        """A session's effect: the newer plugin is installed while it works."""
        self.install()

    def take_over(self, argv):
        assert argv[0] == sys.executable
        self.took_over.append((Path(argv[1]), argv[2:]))


@contextlib.contextmanager
def releases(tmp):
    r = Releases(tmp)
    with patched(plugin_install, INSTALLED_PLUGINS=r.file), \
            patched(newer_plugin, _exec=r.take_over), contextlib.redirect_stderr(r.stderr):
        yield r


# A session is named after its role. What it is sent names its verdict's file, and the release that
# `releases` has for the role comes out while it works.
KC = '''#!{python}
import json, pathlib, re, subprocess, sys
here = pathlib.Path(__file__).resolve().parent
verb, rest = sys.argv[1:3], sys.argv[3:]
if verb == ["session", "create-headless"]:
    print(rest[rest.index("--agent") + 1].split(":")[1])
elif verb == ["session", "send"]:
    role = rest[0]
    prompt = pathlib.Path(rest[rest.index("--prompt-file") + 1]).read_text()
    verdict = pathlib.Path(re.search(r"/\\S+_result_r\\d+\\.json", prompt).group())
    with open(here / "sessions", "a") as f:
        f.write(f"{{role}} {{verdict.name}}\\n")
    if role == "plan-writer":
        (verdict.parent / "plan.md").write_text({plan!r})
        (verdict.parent / "verification.json").write_text('{{"items": []}}\\n')
    outcome = "done" if role == "plan-writer" else "go"
    verdict.write_text(json.dumps({{"outcome": outcome, "summary": "ok"}}))
    for git in (["add", "."], ["commit", "-qm", role]):
        subprocess.run(["git", "-C", str(verdict.parent), *git], check=True)
    release = here / f"release-during-{{role}}.json"
    if release.exists():
        release.replace({installed!r})
elif verb == ["session", "status"]:
    print(json.dumps({{"sessionId": "sess-" + rest[0]}}))
elif verb == ["env", "describe"]:
    print('{{"sections": [], "repos": []}}')
elif verb == ["project", "list"]:
    print("[]")
'''


class PluginHome:
    """A home at `tmp`/home, whose Claude Code has versions of this plugin in its cache."""

    def __init__(self, tmp):
        self.home = Path(tmp).resolve() / "home"
        self.plugins = self.home / ".claude" / "plugins"
        self.installed = self.plugins / "installed_plugins.json"
        self.bin = self.home / "bin"
        self.bin.mkdir(parents=True)
        self.plugins.mkdir(parents=True)
        kc = self.bin / "kc"
        kc.write_text(KC.format(python=sys.executable, installed=str(self.installed),
                                plan=PLAN_HEADER + PHASE_BLOCK))
        kc.chmod(0o755)

    def path_of(self, version):
        return self.plugins / "cache" / "aiworkflow" / "dev" / version

    def script(self, version, name="plan_loop.py"):
        return self.path_of(version) / "tools" / name

    def copy(self, version):
        """This tree's plugin as `version`, in the cache."""
        source, target = plugin_install.TOOLS_DIR.parent, self.path_of(version)
        shutil.copytree(source / "tools", target / "tools", ignore=shutil.ignore_patterns(
            "test_*", "testkit_*", "__pycache__"))
        shutil.copytree(source / "agents", target / "agents")
        manifest = json.loads(plugin_install.PLUGIN_MANIFEST.read_text())
        (target / ".claude-plugin").mkdir()
        (target / ".claude-plugin" / "plugin.json").write_text(
            json.dumps({**manifest, "version": version}))
        # Its loops are processes of their own, which testkit_driver.py does not
        # reach: the host's halt would stop them too.
        self.change(version, "loop_halts.py",
                    f"HALT_FILE = Path({str(self.home / 'halt-requested')!r})\n")

    def change(self, version, module, code):
        """`code` at the end of a module of the copy of `version`."""
        with open(self.script(version, module), "a") as f:
            f.write(f"\n\n{code}")

    def _record(self, version):
        return json.dumps({"version": 2, "plugins": {"dev@aiworkflow": [
            {"scope": "user", "version": version, "installPath": str(self.path_of(version))}]}})

    def install(self, version):
        self.installed.write_text(self._record(version))

    def release_during(self, role, version):
        """`version` is installed while a session of `role` works."""
        (self.bin / f"release-during-{role}.json").write_text(self._record(version))

    def sessions(self):
        log = self.bin / "sessions"
        return log.read_text().splitlines() if log.exists() else []

    def environment(self):
        kept = {k: v for k, v in os.environ.items() if not k.startswith(("PILOT_", "KUBECODER_"))}
        return {**kept, "HOME": str(self.home),
                "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
