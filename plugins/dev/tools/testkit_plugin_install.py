"""An installed plugin that holds skills, as installed_plugins.json has it. Stdlib only.
"""

import json
from pathlib import Path

import plugin_install

OURS = plugin_install.plugin_version()


def skills_installed(tmp, *skills):
    """installed_plugins.json in `tmp`: kubecoder's install holding `skills`,
    and this plugin's at this tree's version (the guard passes) holding one
    of its own; returns (file, kubecoder's install)."""
    kc = Path(tmp) / "cache" / "kubecoder-config" / "kubecoder" / "0.10.12"
    ours = Path(tmp) / "cache" / "aiworkflow" / "dev" / str(OURS)
    for root, names in ((kc, skills), (ours, ("run-slice",))):
        for name in names:
            (root / "skills" / name).mkdir(parents=True)
            (root / "skills" / name / "SKILL.md").write_text(f"# {name}\n")
    path = Path(tmp) / "installed_plugins.json"
    path.write_text(json.dumps({"version": 2, "plugins": {
        "kubecoder@kubecoder-config": [
            {"scope": "user", "installPath": str(kc), "version": "0.10.12"}],
        "dev@aiworkflow": [
            {"scope": "user", "installPath": str(ours), "version": OURS}]}}))
    return path, kc


def skill_md(install, name):
    return install / "skills" / name / "SKILL.md"
