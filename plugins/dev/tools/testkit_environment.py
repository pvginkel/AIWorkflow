"""What the pod runs and what a repo asks of it: the manifests and configs that name tools
and services, and `kc env describe`'s word on a container that was killed or lost. Stdlib only.
"""

import contextlib

import kc_environment
from testkit_driver import REAL_OOM_KILLED_SERVICES, patched
from testkit_slice import make_sibling

DEPLOY_MANIFEST = """\
projects:
  - name: root
    test: cexec aac-tools gen-architecture && cexec python pytest
"""
HOST_CONFIG = """\
repos:
  - url: https://example.invalid/Specs
tools:
  # the suites
  - use: python
{extra}
preamble:
  instructions: |
    use: not-a-tool
"""


def deploy_repo(tmp, manifest=DEPLOY_MANIFEST, name="Deploy"):
    """A sibling repo whose manifest calls `aac-tools`, a tool the suite's
    pod (RUNNING) does not run."""
    sib = make_sibling(tmp, name=name)
    (sib / ".kubecoder" / "project.yaml").write_text(manifest)
    return sib


def host_config(repo, *declared):
    (repo / ".kubecoder").mkdir(parents=True, exist_ok=True)
    (repo / ".kubecoder" / "config.yaml").write_text(HOST_CONFIG.format(
        extra="".join(f"  - use: {t}\n" for t in declared)))


INVENTORY_CONFIG = """\
# services:
#   - commented-out
tools:
  - use: python
services:
  # the suites' database
  - postgres
  - use: s3storage
    expose: [9000]
preamble:
  instructions: |
    - not-a-service
"""


def inventory_repo(tmp, config=INVENTORY_CONFIG, name="Inventory"):
    """A sibling repo whose environment config declares `postgres` and
    `s3storage`, services the suite's pod (RUNNING_SERVICES) does not run."""
    sib = make_sibling(tmp, name=name)
    (sib / ".kubecoder" / "config.yaml").write_text(config)
    return sib


def host_services(repo, *declared):
    (repo / ".kubecoder").mkdir(parents=True, exist_ok=True)
    (repo / ".kubecoder" / "config.yaml").write_text(
        "tools:\n  - use: python\nservices:\n"
        + "".join(f"  - {s}\n" for s in declared))


def kc_time(at):
    """A time as kc gives `finishedAt`: RFC3339 UTC, to the second."""
    return at.astimezone(kc_environment.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def oom_entry(at, name="postgres", limit="1Gi", reason="OOMKilled"):
    """One entry of `kc env describe`'s `services`, its last termination at
    `at` (kc's time), or none when `at` is None."""
    return {"name": name, "state": "ready", "memoryLimit": limit,
            "lastTermination": None if at is None else {
                "reason": reason, "exitCode": 137, "finishedAt": at},
            "ports": []}


@contextlib.contextmanager
def describing(services, asked=None):
    """The real `oom_killed_services`, over a describe whose `services` are
    `services` — a list, or a callable giving one at each ask, or an
    exception to raise; every ask's key appended to `asked`."""
    def env_list(key):
        if asked is not None:
            asked.append(key)
        answer = services() if callable(services) else services
        if isinstance(answer, Exception):
            raise answer
        return answer

    with patched(kc_environment, oom_killed_services=REAL_OOM_KILLED_SERVICES,
                 _env_list=env_list):
        yield


KC_DOWN = ValueError("`kc env describe --output=json` failed (rc=1): no pod")


OOM_KILL = {"name": "postgres", "memoryLimit": "1Gi",
            "finishedAt": "2026-11-04T10:12:33Z"}


LOST_LINE = ("cexec: the connection to the modern-app tool container was lost "
             "while the command was running (EOF); the loss was abrupt and "
             "the command's exit is not known\n")
