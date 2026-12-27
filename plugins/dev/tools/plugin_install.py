#!/usr/bin/env python3
"""The plugin a loop runs from and the one that is installed, which every agent it
dispatches loads: their versions, the guard that holds the two together
(`assert_plugin_current`), the installed plugin's data folder, and the skill files a plan
names. Stdlib only.
"""

import re
from pathlib import Path

from loop_basics import _read_json
from loop_errors import Bailout

# The plugin manifest beside this tools/ directory — the installed clone has
# the same layout as the repo.
PLUGIN_MANIFEST = Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json"


def plugin_version() -> str | None:
    """The version of the plugin this loop runs from, for the state file —
    so a slice's record says which plugin produced it and runs can be read
    before/after a change. None when the manifest is unreadable (a loop is
    never held up by its own bookkeeping)."""
    manifest = _read_json(PLUGIN_MANIFEST) or {}
    return manifest.get("version") or None


# Claude Code's record of what is installed — the plugin every agent a loop
# dispatches loads. The loop itself runs from wherever it was launched, and
# the plugin cache keeps old versions, so the two can differ. A module
# constant so the suites point it away from the operator's own file.
INSTALLED_PLUGINS = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
TOOLS_DIR = Path(__file__).resolve().parent
# Where Claude Code keeps what it installs: the marketplace clones and the
# per-version cache. A loop that runs from anywhere else runs from a checkout
# a session was given with `--plugin-dir` (runs_from_checkout). Its own
# constant, so the suites can stand their checkout in for an install.
PLUGINS_HOME = Path.home() / ".claude" / "plugins"


def _installed_key(tools_dir: Path | None = None) -> tuple[str, dict] | None:
    """(the key this plugin is installed under in installed_plugins.json,
    the file's `plugins` table), or None when that cannot be told. The key
    is `<name>@<marketplace>`: the marketplace is read off the cache layout
    this file runs from (`.../plugins/cache/<marketplace>/<name>/<version>/
    tools/`), else the file's sole `<name>@*` key is taken; several or none
    is None. A loop run from a checkout gets the installed key all the same
    — the plugin every agent it dispatches loads."""
    manifest = _read_json(PLUGIN_MANIFEST)
    name = manifest.get("name") if isinstance(manifest, dict) else None
    data = _read_json(INSTALLED_PLUGINS)
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not name or not isinstance(plugins, dict):
        return None
    parts = (tools_dir or TOOLS_DIR).parts
    if (len(parts) >= 6 and parts[-1] == "tools" and parts[-3] == name
            and parts[-5] == "cache" and parts[-6] == "plugins"):
        return f"{name}@{parts[-4]}", plugins
    keys = [k for k in plugins if k.split("@", 1)[0] == name]
    return (keys[0], plugins) if len(keys) == 1 else None


def installed_plugin(tools_dir: Path | None = None) -> tuple[str, str] | None:
    """(version, installPath) of this plugin as installed_plugins.json has it,
    or None when that cannot be told: the entry under its key
    (`_installed_key`), within which the user-scope install wins, else a
    lone one."""
    found = _installed_key(tools_dir)
    if found is None:
        return None
    key, plugins = found
    entry = _install_entry(plugins.get(key))
    version = entry.get("version") if entry else None
    if not isinstance(version, str) or not version:
        return None
    path = entry.get("installPath")
    return version, path if isinstance(path, str) else ""


# What Claude Code turns an installed plugin's key into for the name of its
# data folder — its `${CLAUDE_PLUGIN_DATA}`, `data/<id>` under its plugin
# home: every character but a letter, a digit, `_` or `-` becomes `-`
# (`dev@aiworkflow` → `dev-aiworkflow`). The folder survives plugin updates
# and goes with the plugin's uninstall.
PLUGIN_DATA_ID_RE = re.compile(r"[^A-Za-z0-9_-]")


def plugin_data_id(key: str) -> str:
    """The data folder's name for installed_plugins.json key `key`."""
    return PLUGIN_DATA_ID_RE.sub("-", key)


def plugin_data_dir(tools_dir: Path | None = None) -> Path | None:
    """The installed plugin's data folder, `PLUGINS_HOME/data/<id>` — or None
    when its key cannot be told (`_installed_key`). Computed, never read
    from `CLAUDE_PLUGIN_DATA`: the variable reaches no Bash command, so
    no loop sees it, and a `--plugin-dir` session's value names another
    folder (`<name>-inline`). The installed
    key's folder is the one place, whichever copy of the plugin runs."""
    found = _installed_key(tools_dir)
    return PLUGINS_HOME / "data" / plugin_data_id(found[0]) if found else None


def _install_entry(entries) -> dict | None:
    """The install an installed_plugins.json key stands for: its user-scope
    entry, else a lone one; several and none of them the user's is None."""
    if not isinstance(entries, list):
        return None
    entries = [e for e in entries if isinstance(e, dict)]
    user = [e for e in entries if e.get("scope") == "user"]
    return user[0] if user else entries[0] if len(entries) == 1 else None


# A skill a plan names for its work, as `/dev:plan-slice` writes it: the
# backticked `<plugin>:<skill>`. Every role is spawned without the Skill tool
# (SPAWN_FLAGS), so the driver hands the role the skill's file instead.
SKILL_REF_RE = re.compile(r"`([a-z0-9][a-z0-9-]*):([a-z0-9][a-z0-9-]*)`")


def resolve_skills(text: str) -> list[tuple[str, Path | None]]:
    """The skills `text` names, in order of first mention, each once:
    (`<plugin>:<skill>`, its installed SKILL.md), the path None when the
    installed plugin has no such skill. A name whose plugin is not installed
    is no skill reference (`origin:main` in backticks), and this plugin's own
    are its roles' already. The install is the one an interactive session
    loads: a `<plugin>@*` key's user-scope entry, else its lone one, the
    first such key in file order when several qualify. Nothing installed on
    record is no skills at all."""
    data = _read_json(INSTALLED_PLUGINS)
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, dict):
        return []
    manifest = _read_json(PLUGIN_MANIFEST)
    own = manifest.get("name") if isinstance(manifest, dict) else None
    found: list[tuple[str, Path | None]] = []
    for match in SKILL_REF_RE.finditer(text):
        plugin, skill = match.groups()
        name = f"{plugin}:{skill}"
        if plugin == own or any(n == name for n, _ in found):
            continue
        keys = [k for k in plugins if k.split("@", 1)[0] == plugin]
        if not keys:
            continue
        installs = [e for e in (_install_entry(plugins[k]) for k in keys) if e]
        entry = next((e for e in installs if e.get("scope") == "user"),
                     next(iter(installs), None))
        root = entry.get("installPath") if entry else None
        path = (Path(root) / "skills" / skill / "SKILL.md"
                if isinstance(root, str) and root else None)
        found.append((name, path if path and path.is_file() else None))
    return found


def stale_plugin(script: str) -> tuple[str, str, str] | None:
    """(this plugin's version, the installed one's, where the installed copy
    of `script` is) when the two versions differ, else None. Fail open — an
    unknown version on either side is no evidence of a mismatch. The loops'
    guard (`assert_plugin_current`) is its one caller."""
    ours = plugin_version()
    installed = installed_plugin()
    if not ours or installed is None or installed[0] == ours:
        return None
    version, path = installed
    loop = (str(Path(path) / "tools" / script) if path
            else f"the installed plugin's tools/{script}")
    return ours, version, loop


def runs_from_checkout(tools_dir: Path | None = None) -> bool:
    """Whether this loop runs from outside Claude Code's plugin home: a
    checkout, such as a branch a session was given with `--plugin-dir`, and
    no installed copy."""
    tools = (tools_dir or TOOLS_DIR).resolve()
    try:
        tools.relative_to(PLUGINS_HOME.resolve())
    except ValueError:
        return True
    return False


def assert_plugin_current(script: str, rerun: str) -> str | None:
    """Bail (`plugin_version`, an error) when this loop runs another plugin
    version than the one its agents load: a newer agent writes what this
    driver ignores, an older one misses what it expects. `script` is the
    launching loop's filename, `rerun` how a relaunch picks the run up.

    Relaxed for a loop run from a checkout (runs_from_checkout): a session
    given a branch with `--plugin-dir` launches the branch's loop, while
    every agent it dispatches loads the installed plugin, since a
    `kc session` takes no plugin directory. That difference is the run's
    premise, not a stale copy, so it does not bail: the line saying so is
    returned for the log. None otherwise."""
    stale = stale_plugin(script)
    if stale is None:
        return None
    ours, version, relaunch = stale
    if runs_from_checkout():
        return (f"this loop runs plugin {ours} from a checkout "
                f"({TOOLS_DIR.parent}), a --plugin-dir run; the agents it "
                f"dispatches load the installed {version}, and the version "
                "guard lets that pass")
    raise Bailout(
        "plugin_version",
        details=f"this loop runs plugin {ours} from {TOOLS_DIR}; the "
                f"installed plugin is {version}, which the agents it "
                "dispatches load, so driver and agents disagree on what they "
                f"hand each other. Relaunch from {relaunch} with the same "
                f"arguments{rerun}.")
