"""Tests for turn_steps — what one Bash command did, step by step.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_turn_steps.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import turn_profile  # noqa: E402
import turn_shell  # noqa: E402
import turn_steps  # noqa: E402
from testkit_turns import _call, _cls, _t  # noqa: E402


def test_reads_chained_in_one_command_are_counted_separately():
    """`tools/turn` cannot see this batching; `reads/turn` is the honest one."""
    turn = _t(1, _call("Bash", cmd="sed -n 1,40p plan.md && sed -n 1,20p slice.md"))
    _ops, _targets, reads = turn_steps.turn_ops(turn)
    assert reads == 2
    assert turn_steps.turn_ops(_t(1, _call("Read", key="plan.md")))[2] == 1


def test_an_edit_made_through_the_shell_is_an_edit():
    for cmd in ("sed -i 's/a/b/' run_loop.py",
                "echo hi > notes.md",
                "python3 - <<'PY'\nPath('x.py').write_text('a')\nPY"):
        assert "edit" in turn_steps.bash_ops(cmd), cmd
    assert "edit" not in turn_steps.bash_ops("kc project test 2>&1 | tail -5")


def test_a_gate_is_read_from_the_text_not_the_program():
    assert turn_steps.bash_ops("cexec python sh -c 'uv run --with pytest pytest'") == ["gate"]
    assert turn_steps.tool_class("Bash", "kc project test") == "gate"
    assert turn_steps.tool_class("Bash", "git diff --stat") == "git-inspect"
    assert turn_steps.tool_class("Read", "") == "Read"


CARD_PLAYWRIGHT = (
    'rm -rf test-results && timeout 1500 cexec modern-app pnpm playwright test '
    'tests/chat/chat-tab.spec.ts -g "closed again" --repeat-each=64 --workers=4 '
    '--reporter=line > /tmp/p9a-dbg3.log 2>&1; grep -c "^DBG" /tmp/p9a-dbg3.log; '
    'tail -3 /tmp/p9a-dbg3.log')
CARD_RUN_LOOP_GATE = ("git status --short; timeout 3500 python3 /x/dev/0.10.49/tools/"
                      "run_loop.py gate /s/phases/P9a/gate_spec.json 2>&1 | tail -30")


def test_a_node_gate_and_the_loops_gate_are_gates():
    """AIWF-156: the card's two commands, verbatim."""
    for cmd in (CARD_PLAYWRIGHT, CARD_RUN_LOOP_GATE):
        assert "gate" in turn_steps.bash_ops(cmd), cmd
        assert _cls(cmd) == "gate"
        assert turn_steps.tool_class("Bash", cmd) == "gate"
    for cmd in ("cd frontend && pnpm test", "pnpm -C frontend lint", "npm run build",
                "npx playwright test tests/x.spec.ts", "pnpm exec eslint src",
                "npx vitest run", "npx knip", "npx tsc --noEmit",
                "cexec modern-app sh -c 'cd frontend && pnpm lint'",
                "python3 /p/run_loop.py gate /s/gate_spec.json --detach",
                "python3 /p/run_loop.py gate /s/gate_spec.json --wait"):
        assert turn_steps.bash_ops(cmd)[-1] == "gate", cmd


def test_a_check_is_a_gate_at_the_program_not_anywhere_in_the_text():
    for cmd in ("python3 /p/tools/spec_check.py /s", "python3 plugins/dev/tools/test_run_loop.py",
                "python -m unittest discover -s tests", "python3 -m pytest -q",
                "cexec go go vet ./...", "gofmt -l .", "shellcheck scripts/*.sh",
                "bash -n deploy.sh", "node --test out/test", "cexec iac helm lint chart",
                "terraform validate", "ansible-playbook site.yml --syntax-check"):
        assert turn_steps.bash_ops(cmd) == ["gate"], cmd
    for cmd in ('grep -n "tmux\\|go test" Jenkinsfile', "cat test_run_loop.py",
                "echo 'run go vet next'", "grep -rn shellcheck docs"):
        assert "gate" not in turn_steps.bash_ops(cmd), cmd


def test_the_rest_of_a_command_after_a_heredoc_is_still_read():
    cmd = "cat > notes.md <<'EOF'\nline\nEOF\nkc project test"
    assert turn_steps.bash_ops(cmd) == ["edit", "gate"]
    assert turn_shell._strip_heredocs(cmd).strip().endswith("kc project test")
    # two heredocs, and the shell between and after them
    cmd = ("cat > a.md <<'A'\nx\nA\npython3 /p/close_out.py append /s --headline y <<'B'\n"
           "z\nB\ngit status")
    assert turn_steps.bash_ops(cmd) == ["edit", "record", "git-read"]


def test_a_variable_the_command_set_is_read_where_it_is_used():
    assert turn_steps.bash_ops("T=/p/close_out.py; python3 $T append $R --headline x") == [
        "noop", "record"]
    assert turn_steps.bash_ops('CO="python3 /p/close_out.py"; $CO list /s') == ["noop", "read"]
    assert turn_steps.bash_ops("T=x") == ["noop"]


def test_what_a_substitution_ran_the_step_did():
    assert turn_steps.bash_ops("H=$(git rev-parse HEAD)") == ["git-read"]
    assert turn_steps.bash_ops('echo "$(kc project test)"') == ["gate", "noop"]
    assert turn_steps.bash_ops("echo `git status --short`") == ["git-read", "noop"]
    assert turn_steps.bash_ops("echo $((1 + 2))") == ["noop"]
    assert turn_steps.bash_ops("echo '$(kc project test)' \\`pytest\\`") == ["noop"]
    assert turn_steps.bash_ops('git commit -m "$(cat <<\'EOF\'\nfix: x\nEOF\n)"') == ["git-mutate"]


def test_a_wrapper_is_unwrapped_to_the_program_it_runs():
    for cmd, op in (("timeout -k 5 60 cexec python sh -c 'cd x && uv run pytest'", "gate"),
                    ("env -u VIRTUAL_ENV kc project lint", "gate"),
                    ("poetry run pytest -q", "gate"),
                    ("cexec python uv run --with ruff ruff check .", "gate"),
                    ("bash -lc \"git -C /w/x commit -m 'y'\"", "git-mutate"),
                    ("git -C /w/x --no-pager log -3", "git-read"),
                    ("git -c user.name=x commit -m y", "git-mutate")):
        assert turn_steps.bash_ops(cmd)[-1] == op, cmd
    assert turn_shell._seg_prog("timeout 30 cexec iac kubectl get pods") == "kubectl"
    assert turn_shell._seg_prog("git -C /w/x --no-pager log") == "git log"


def test_a_shell_function_does_what_its_body_does():
    assert turn_steps.bash_ops("t() { kc project test; }\nt")[-1] == "gate"


def test_a_shell_builtin_does_nothing():
    for cmd in ("continue", "break", "return 1", "exit 0", "local x", "shift", "trap x EXIT",
                ":", ". ./env.sh", "eval $x"):
        assert turn_steps.bash_ops(cmd) == ["noop"], cmd


def test_a_read_program_is_a_read_whatever_its_arguments_say():
    assert turn_steps.bash_ops('grep -n "tmux\\|go test" Jenkinsfile') == ["read"]
    assert turn_steps.bash_ops("which track_build.py") == ["noop"]
    assert turn_steps.bash_ops("git merge-base HEAD main") == ["git-read"]
    assert turn_steps.bash_ops("git stash list") == ["git-read"]
    assert turn_steps.bash_ops('python3 /p/close_out.py rule /s/close-out.md B1 '
                               '--did "fixed (gated: kc project lint)"') == ["record"]
    assert turn_steps.bash_ops("sleep 30") == ["wait"]


def test_the_read_and_git_tables():
    for cmd in ("awk '{print $1}' a.txt", "sort a.txt", "uniq -c", "cut -d: -f1 a",
                "md5sum a", "sha256sum a", "cmp a b", "file a", "readlink -f a", "od -c a",
                "yq .a f.yaml", "ps aux", "pgrep -f x", "env", "id", "openssl x509 -in c"):
        assert turn_steps.bash_ops(cmd) == ["read"], cmd
    for cmd in ("git grep -n x", "git ls-tree HEAD", "git rev-list -1 HEAD", "git cat-file -p x",
                "git reflog -3", "git check-ignore -v a", "git ls-remote origin",
                "git describe --tags", "git config user.name", "git config --get a.b",
                "git fetch -q origin", "git worktree list", "git branch -a"):
        assert turn_steps.bash_ops(cmd) == ["git-read"], cmd
    for cmd in ("git pull --ff-only", "git mv a b", "git rm -q a", "git clone u d",
                "git worktree add /w/s HEAD", "git worktree remove /w/s", "git branch -D x",
                "git stash", "git stash pop", "git push origin main"):
        assert turn_steps.bash_ops(cmd) == ["git-mutate"], cmd
    for cmd in ("git checkout HEAD -- a.py", "git checkout -- a.py", "git restore a.py"):
        assert turn_steps.bash_ops(cmd) == ["edit"], cmd
    assert turn_steps.bash_ops("git restore --staged a.py") == ["git-mutate"]
    assert turn_steps.bash_ops("git config user.name 'X Y'") == ["other"]


def test_an_external_probe_is_a_read():
    for cmd in ("cexec iac kubectl -n x get pods", "kubectl --context prd describe pod p",
                "kubectl logs deploy/x", "kubectl top pods", "kubectl auth can-i get x",
                "kubectl config view", "curl -s http://x/y", "wget -qO- http://x",
                "gh api repos/o/r/contents/a", "gh pr view 3", "gh run list",
                "gh issue list", "helm template x chart", "helm get values x",
                "bao kv get secret/x", "vault kv metadata get secret/x",
                "docker inspect img", "crane ls reg/x", "skopeo inspect docker://x",
                "terraform show", "terraform output -json"):
        assert turn_steps.bash_ops(cmd) == ["read"], cmd
    for cmd in ("kubectl delete pod x", "kubectl -n x exec p -- ls", "curl -X POST http://x",
                "curl -s -d @f http://x", "curl -F f=@a http://x", "gh api -X PATCH repos/o/r",
                "gh pr create", "helm upgrade x chart", "bao kv put secret/x a=b",
                "terraform apply"):
        assert turn_steps.bash_ops(cmd) == ["other"], cmd
    assert turn_steps.bash_ops("gh run watch 12") == ["wait"]


def test_the_workflows_own_scripts_go_by_their_verb():
    co = "python3 /p/dev/0.10.49/tools/close_out.py"
    for verb in ("list", "show", "worklist", "labels", "counts", "render"):
        assert turn_steps.bash_ops(f"{co} {verb} /s/close-out.md") == ["read"], verb
    for verb in ("append", "note", "strike", "init", "stamp", "rule", "settle", "propose"):
        assert turn_steps.bash_ops(f"{co} {verb} /s/close-out.md B1") == ["record"], verb
    assert turn_steps.bash_ops(f"{co} append --help") == ["read"]
    assert turn_steps.bash_ops("python3 /p/asks.py list /s") == ["read"]
    assert turn_steps.bash_ops("python3 /p/asks.py append /s --title x") == ["record"]
    rl = "python3 /p/run_loop.py"
    assert turn_steps.bash_ops(f"{rl} wait /s --for 240") == ["wait"]
    assert turn_steps.bash_ops(f"{rl} status /s") == ["read"]
    assert turn_steps.bash_ops(f"{rl} run /s --dry-run") == ["read"]
    assert turn_steps.bash_ops(f"{rl} run /s --detach") == ["dispatch"]
    assert turn_steps.bash_ops(f"{rl} run /s") == ["wait"]
    assert turn_steps.bash_ops("python3 /p/plan_loop.py wait /s") == ["wait"]
    assert turn_steps.bash_ops("python3 /p/long_run.py wait /tmp/lr --for 240") == ["wait"]
    assert turn_steps.bash_ops("python3 /p/long_run.py start --dir /tmp/lr -- kc project test") == [
        "gate"]
    for script in ("preflight.py --for run", "slice_cards.py /s", "checks.py /s",
                   "slice_cost.py /s", "find_quote.py /s/plan.md 'a quoted > line'"):
        assert turn_steps.bash_ops(f"python3 /p/{script}") == ["read"], script
    assert turn_steps.bash_ops("python3 /p/slice_cost.py /s --write-state") == ["record"]
    assert turn_steps.bash_ops("python3 /p/close_slice.py /s") == ["git-mutate"]
    assert turn_steps.bash_ops("/p/allocate-next-slice.sh --number 041") == ["record"]
    assert turn_steps.bash_ops("kc session create-headless --prompt x") == ["dispatch"]
    assert turn_steps.bash_ops("kc session send abc 'go on'") == ["dispatch"]
    for cmd in ("kc session list", "kc session status x", "kc catalog", "kc project info",
                "kc env describe"):
        assert turn_steps.bash_ops(cmd) == ["read"], cmd


def test_a_write_to_a_scratch_file_or_inside_quotes_is_no_edit():
    assert turn_steps.bash_ops("jq '.a > 1' f.json") == ["read"]
    assert turn_steps.bash_ops('python3 /p/close_out.py note /s B1 --text "X > Y"') == ["record"]
    assert turn_steps.bash_ops("kc project test > /tmp/t.log 2>&1") == ["gate"]
    assert turn_steps.bash_ops("cat > /tmp/x.json <<'EOF'\n{}\nEOF") == ["noop"]
    assert turn_steps.bash_ops("echo hi > /dev/null; printf x > $TMPDIR/a") == ["noop", "noop"]
    assert turn_steps.bash_ops("D=$(mktemp -d); echo x > $D/a.txt") == ["noop", "noop"]
    assert turn_steps.bash_ops("grep x a.py | tee /tmp/hits") == ["read"]
    assert turn_steps.bash_ops("python3 - <<'PY'\nPath('/tmp/x.json').write_text('a')\nPY") == [
        "other"]
    # a real file is an edit: a quoted target, a repo clone under /work/scratch
    assert turn_steps.bash_ops('echo x > "notes.md"') == ["edit"]
    assert turn_steps.bash_ops("echo x >> /work/scratch/Repo/a.py") == ["edit"]
    assert turn_steps._bash_edit_targets("echo a > /tmp/x.md; echo b > notes.md") == ["notes.md"]
    turns = [_t(1, _call("Bash", cmd="kc project test > /tmp/t.log")),
             _t(2, _call("Bash", cmd="echo x > notes.md"))]
    assert turn_profile.first_edit_turn(turns) == 2


def test_an_inline_script_that_only_reads_is_a_read():
    for cmd in ('python3 -c "import json; print(json.load(open(\'v.json\'))[\'items\'])"',
                "python3 - <<'PY'\nimport yaml\nprint(yaml.safe_load(open('a.yaml')))\nPY",
                "cat <<'PY' | python3 -\nfrom pathlib import Path\n"
                "print(Path('a').read_text())\nPY",
                "node -e \"console.log(require('fs').readFileSync('a.json', 'utf8'))\""):
        assert turn_steps.bash_ops(cmd) == ["read"], cmd
    assert turn_steps.bash_ops('python3 -c "print(1 + 1)"') == ["other"]
    assert turn_steps.bash_ops("python3 - <<'PY'\np = open('a.py').read()\n"
                               "open('a.py', 'w').write(p)\nPY")[-1] == "edit"


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
