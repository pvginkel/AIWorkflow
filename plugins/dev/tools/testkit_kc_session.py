"""What a test of a `kc` session needs: a home of its own to copy the promoted MCP servers
in, and the argv a session is created with. Stdlib only.
"""

import json
from pathlib import Path

import kc_session
from testkit_driver import patched


class promoted_home(patched):
    """Point the promoted-MCP read and write at a throwaway home and drop the
    per-process flag cache on the way in and out, so one test's answer never
    becomes the next one's."""

    def __init__(self, home, claude_json=None):
        self.home = Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        if claude_json is not None:
            (self.home / kc_session.USER_CLAUDE_JSON).write_text(claude_json)
        super().__init__(kc_session, _user_home=lambda: self.home)

    @property
    def config_path(self):
        return self.home / kc_session.PROMOTED_MCP_FILE

    def __enter__(self):
        kc_session._PROMOTED_MCP.clear()
        return super().__enter__()

    def __exit__(self, *exc):
        kc_session._PROMOTED_MCP.clear()
        return super().__exit__(*exc)


# An invented ~/.claude.json: the promoted servers (fieldnotes with a bearer
# token, gitblit with none, the KubeCoder worker with the session header kc
# writes, as on the host), Jenkins, which travels to the wrap-up alone, and
# the rest of the file's top-level keys the copy must ignore.
FAKE_CLAUDE_JSON = json.dumps({
    "numStartups": 12,
    "mcpServers": {
        "fieldnotes": {"type": "http", "url": "https://fieldnotes.invalid/mcp",
                       "headers": {"Authorization": "Bearer sekrit-token"}},
        "gitblit": {"type": "http", "url": "http://git/api/mcp/mcp"},
        "kubecoder-worker": {
            "type": "http", "url": "http://127.0.0.1:44557/mcp",
            "headers": {"X-Kubecoder-Session-Name": "${KUBECODER_SESSION_NAME:-}"}},
        "jenkins": {"type": "http", "url": "https://jenkins.invalid/mcp"},
    },
    "projects": {"/work/app": {"mcpServers": {"fieldnotes": {"type": "sse"}}}},
})


def _create_args(**kwargs) -> list[str]:
    """Run run_kc_session far enough to capture the create-headless argv, then
    let the refused create short-circuit the rest."""
    seen = []

    class Refused:
        returncode, stdout, stderr = 1, "", "refused"

    class FakeSubprocess:
        @staticmethod
        def run(args, **_):
            seen.append(args)
            return Refused()

    with patched(kc_session, subprocess=FakeSubprocess):
        kc_session.run_kc_session("prompt", "/tmp", 60, **kwargs)
    return seen[0]
