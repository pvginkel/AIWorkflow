"""Tests for plugin_install — the installed plugin and its data folder, the skill files a
plan names, and the guard over a loop whose version is not the installed one's. How a loop goes
on from a newer one is in test_newer_plugin.py.

The guard's tests run the driver, with its sessions scripted. Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_plugin_install.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import plugin_install  # noqa: E402
import run_records  # noqa: E402
from testkit_driver import REAL_PLUGIN_DATA_DIR, environ, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_newer_plugin import NEWER, releases  # noqa: E402
from testkit_plugin_install import OURS, skill_md, skills_installed  # noqa: E402
from testkit_slice import load_state, make_slice  # noqa: E402

# -- the installed-plugin and verification-key guards -----------------------

def write_installed(tmp, version, key="dev@aiworkflow", entries=None):
    """An installed_plugins.json in `tmp` naming `version` (None: no entry
    for this plugin) under `key`, beside another plugin's entry; returns
    (file, the entry's installPath)."""
    install = Path(tmp) / "cache" / "aiworkflow" / "dev" / str(version)
    plugins = {"kubecoder@kubecoder-config": [
        {"scope": "user", "installPath": "/elsewhere", "version": "0.8.4"}]}
    if entries is not None:
        plugins[key] = entries
    elif version is not None:
        plugins[key] = [{"scope": "user", "installPath": str(install),
                         "version": version}]
    path = Path(tmp) / "installed_plugins.json"
    path.write_text(json.dumps({"version": 2, "plugins": plugins}))
    return path, install


def test_installed_plugin_picks_the_entry_by_cache_layout_or_sole_key():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "installed_plugins.json"
        cached = Path("/h/.claude/plugins/cache/aiworkflow/dev/0.9.1/tools")
        repo = Path("/work/AIWorkflow/plugins/dev/tools")

        def with_keys(**keys):
            path.write_text(json.dumps({"plugins": {
                k.replace("_", "@"): [{"scope": "user", "version": v,
                                       "installPath": f"/i/{v}"}]
                for k, v in keys.items()}}))

        with patched(plugin_install, INSTALLED_PLUGINS=path):
            with_keys(dev_aiworkflow="1.0", dev_fork="2.0")
            assert plugin_install.installed_plugin(cached) == ("1.0", "/i/1.0"), \
                "the cache layout names the marketplace"
            assert plugin_install.installed_plugin(repo) is None, \
                "two dev@ keys and no layout to choose by"
            with_keys(dev_aiworkflow="1.0", kubecoder_cfg="0.8")
            assert plugin_install.installed_plugin(repo) == ("1.0", "/i/1.0"), \
                "outside the cache the sole dev@ key is taken"
            with_keys(dev_fork="2.0")
            assert plugin_install.installed_plugin(cached) is None, \
                "the layout's key is absent"
            with_keys(kubecoder_cfg="0.8")
            assert plugin_install.installed_plugin(repo) is None


def test_installed_plugin_prefers_the_user_install_and_reads_no_junk():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path("/work/AIWorkflow/plugins/dev/tools")
        project = {"scope": "project", "version": "3.0", "installPath": "/p"}
        user = {"scope": "user", "version": "1.0", "installPath": "/u"}
        cases = [
            ([project, user], ("1.0", "/u")),
            ([project], ("3.0", "/p")),
            ([project, dict(project, installPath="/q")], None),
            ([{"scope": "user", "installPath": "/u"}], None),
            ([{"scope": "user", "version": "1.0"}], ("1.0", "")),
            ({"scope": "user", "version": "1.0"}, None),
        ]
        for entries, want in cases:
            path, _ = write_installed(tmp, None, entries=entries)
            with patched(plugin_install, INSTALLED_PLUGINS=path):
                assert plugin_install.installed_plugin(repo) == want, entries
        path = Path(tmp) / "installed_plugins.json"
        for junk in ("{not json", "[]", '{"plugins": []}'):
            path.write_text(junk)
            with patched(plugin_install, INSTALLED_PLUGINS=path):
                assert plugin_install.installed_plugin(repo) is None, junk
        with patched(plugin_install, INSTALLED_PLUGINS=Path(tmp) / "absent.json"):
            assert plugin_install.installed_plugin(repo) is None


def test_an_older_installed_plugin_bails_at_startup_and_resumes_on_relaunch():
    """The loop runs the plugin it was launched from; its agents load the
    installed one. One that is older, a release taken back, is no plugin to go
    on from: an error before anything is dispatched, naming the installed loop
    to relaunch — which resumes as usual."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        path, install = write_installed(tmp, "0.0.1")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert run_to_exit(r) == 3
        assert not r.spawned
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "plugin_version"
        assert not bail["question"]
        assert f"runs plugin {OURS}" in bail["details"]
        assert "installed plugin is 0.0.1" in bail["details"]
        assert str(install / "tools" / "run_loop.py") in bail["details"]
        assert "--resume" in bail["details"]
        assert load_state(slice_dir)["bailouts"][0]["reason"] == \
            "plugin_version"

        write_installed(tmp, OURS)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert run_to_exit(r) == 0
        assert not r.script


def test_runs_from_checkout_is_anywhere_outside_claude_codes_plugin_home():
    home = Path("/h/.claude/plugins")
    with patched(plugin_install, PLUGINS_HOME=home):
        assert not plugin_install.runs_from_checkout(
            home / "cache" / "aiworkflow" / "dev" / "0.9.1" / "tools")
        assert not plugin_install.runs_from_checkout(
            home / "marketplaces" / "aiworkflow" / "plugins" / "dev" / "tools")
        assert plugin_install.runs_from_checkout(Path("/work/AIWorkflow/plugins/dev/tools"))


def test_a_plugin_dir_run_passes_the_version_guard_and_says_so_once():
    """A loop run from a checkout — a branch a session was given with
    `--plugin-dir` — dispatches agents that load the installed plugin, since
    a kc session takes no plugin directory. That is the run's premise, not a
    stale copy: no bail, and one line in the log naming both versions."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        with releases(tmp) as new, \
                patched(plugin_install, PLUGINS_HOME=Path(tmp) / "plugins-home"):
            new.install()
            assert run_to_exit(r) == 0
        assert not r.script and new.took_over == []
        said = [line for line in (slice_dir / "log.txt").read_text().splitlines()
                if "[plugin]" in line]
        assert len(said) == 1, said
        assert f"runs plugin {OURS} from a checkout" in said[0]
        assert f"load the installed {NEWER}" in said[0]


def test_a_matching_or_unknown_installed_plugin_proceeds():
    """Fail open: a missing file or a file without this plugin's entry is no
    evidence of a mismatch."""
    for version in (OURS, None, "absent"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            path, _ = write_installed(tmp, version)
            if version == "absent":
                path.unlink()
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], repo_root=repo)
            with patched(plugin_install, INSTALLED_PLUGINS=path):
                assert run_to_exit(r) == 0, version
            assert not r.script


def test_an_install_mid_run_that_cannot_be_gone_on_from_bails_before_the_next_dispatch():
    """Where its copy is not there, or says that it is another version. A loop
    that went on from that one would be behind again there, and go on to the
    same copy for good."""
    for install, why in (({"there": False}, "{script} is not there"),
                         ({"says": OURS}, f"the copy there says it is {OURS}"),
                         ({"version": "main"}, f"main is not a later version than {OURS}")):
        with tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
            slice_dir, repo = make_slice(tmp)
            r = SpawningLoop(slice_dir, [
                (*V["exec_done"], lambda loop, new=new, install=install: new.install(**install)),
                V["review_signoff"], *TAIL], repo_root=repo)
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 3
            assert new.took_over == []
            assert [s[0] for s in r.sessions] == ["code-writer"], \
                "the reviewer is never dispatched"
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "plugin_version"
            assert ("does not go on from that one by itself: "
                    + why.format(script=new.script())) in bail["details"]


def test_a_version_is_later_by_its_numbers():
    for ours, version, later in (
            ("0.11.9", "0.11.10", True), ("0.11.10", "0.11.9", False), ("0.11.9", "1.0", True),
            ("0.11.9", "0.11.9.1", True), ("0.11.9", "0.11.10-rc1", False)):
        why = plugin_install._why_not_from(ours, version, "/nowhere/tools/run_loop.py")
        assert ("is not there" in why) is later, (ours, version)


def test_the_newest_copy_of_a_loops_script_is_the_installed_one_where_it_is_newer():
    script = plugin_install.TOOLS_DIR / "run_loop.py"
    with tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
        assert plugin_install.newest_copy(script) == script
        new.install("0.0.1")
        assert plugin_install.newest_copy(script) == script
        new.install()
        assert plugin_install.newest_copy(script) == new.script()
        with patched(plugin_install, PLUGINS_HOME=Path(tmp) / "plugins-home"):
            assert plugin_install.newest_copy(script) == script, "a checkout stays one"


def test_resolve_skills_takes_the_backticked_names_of_installed_plugins():
    with tempfile.TemporaryDirectory() as tmp:
        path, kc = skills_installed(tmp, "jenkins-pipelines")
        text = ("Load the `kubecoder:jenkins-pipelines` skill before the "
                "file, and `kubecoder:no-such`. `origin:main` is a ref, "
                "`dev:run-slice` this plugin's own skill, and "
                "`kubecoder:jenkins-pipelines` is named once.")
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert plugin_install.resolve_skills(text) == [
                ("kubecoder:jenkins-pipelines",
                 skill_md(kc, "jenkins-pipelines")),
                ("kubecoder:no-such", None)]
            for bare in ("Load kubecoder:jenkins-pipelines first.",
                         "`kubecoder:jenkins-pipelines/SKILL.md`",
                         "`kubecoder:Jenkins`"):
                assert plugin_install.resolve_skills(bare) == [], bare
        path.write_text("{not json")
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert plugin_install.resolve_skills(text) == []
        with patched(plugin_install, INSTALLED_PLUGINS=Path(tmp) / "absent.json"):
            assert plugin_install.resolve_skills(text) == []


def test_resolve_skills_reads_the_install_an_interactive_session_loads():
    """The user-scope install of the plugin, whichever key holds it; with
    none of them the user's, the first key in file order with a lone one."""
    with tempfile.TemporaryDirectory() as tmp:
        roots = {}
        for version in ("old", "new", "proj"):
            roots[version] = Path(tmp) / version
            (roots[version] / "skills" / "s").mkdir(parents=True)
            (roots[version] / "skills" / "s" / "SKILL.md").write_text("s\n")

        def entry(scope, version):
            return {"scope": scope, "installPath": str(roots[version]),
                    "version": version}

        cases = [
            ({"kc@a": [entry("project", "proj")],
              "kc@b": [entry("user", "new")]}, "new"),
            ({"kc@a": [entry("project", "proj"), entry("user", "new")]},
             "new"),
            ({"kc@a": [entry("project", "old")],
              "kc@b": [entry("project", "new")]}, "old"),
            ({"kc@a": [entry("project", "old"), entry("project", "proj")],
              "kc@b": [entry("project", "new")]}, "new"),
        ]
        path = Path(tmp) / "installed_plugins.json"
        for plugins, want in cases:
            path.write_text(json.dumps({"plugins": plugins}))
            with patched(plugin_install, INSTALLED_PLUGINS=path):
                assert plugin_install.resolve_skills("`kc:s`") == [
                    ("kc:s", skill_md(roots[want], "s"))], plugins
        path.write_text(json.dumps({"plugins": {
            "kc@a": [entry("project", "old"), entry("project", "new")]}}))
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert plugin_install.resolve_skills("`kc:s`") == [("kc:s", None)], \
                "installed, but no install to read it from"


def test_the_data_folder_is_named_for_the_installed_key():
    assert plugin_install.plugin_data_id("dev@aiworkflow") == "dev-aiworkflow"
    assert plugin_install.plugin_data_id("my.plug_in@mkt place/v2+x~") \
        == "my-plug_in-mkt-place-v2-x-"
    assert plugin_install.plugin_data_id("a-b_C9") == "a-b_C9"


def test_the_data_folder_is_the_installed_keys_from_the_cache_or_a_checkout():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp) / ".claude" / "plugins"
        path = Path(tmp) / "installed_plugins.json"
        cached = home / "cache" / "my.market" / "dev" / "0.9.1" / "tools"
        checkout = Path("/work/AIWorkflow/plugins/dev/tools")

        def keys(*names):
            path.write_text(json.dumps({"plugins": {
                k: [{"scope": "user", "version": "1.0"}] for k in names}}))

        with patched(plugin_install, INSTALLED_PLUGINS=path, PLUGINS_HOME=home):
            data = REAL_PLUGIN_DATA_DIR
            keys("dev@my.market", "kubecoder@kubecoder-config")
            assert data(cached) == home / "data" / "dev-my-market"
            # a --plugin-dir run's checkout: the agents load the installed
            # plugin, and its folder is the one place
            assert data(checkout) == home / "data" / "dev-my-market"
            # a --plugin-dir session's own variable names another folder
            with environ(CLAUDE_PLUGIN_DATA=str(home / "data" / "dev-inline")):
                assert data(checkout) == home / "data" / "dev-my-market"
            keys("dev@my.market", "dev@fork")
            assert data(cached) == home / "data" / "dev-my-market", \
                "the cache layout names the marketplace"
            assert data(checkout) is None, "two dev@ keys and no layout"
            keys("kubecoder@kubecoder-config")
            assert data(checkout) is None
            path.unlink()
            assert data(cached) is None and data(checkout) is None
            # a slice's folder under it, from a checkout
            keys("dev@aiworkflow")
            slice_dir = Path(tmp) / "Specs" / "slices" / "active" / "012_x"
            slice_dir.mkdir(parents=True)
            with patched(plugin_install, plugin_data_dir=data):
                assert run_records.run_records_dir(slice_dir) == (
                    home / "data" / "dev-aiworkflow" / "runs" / "Specs"
                    / "012_x")


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
