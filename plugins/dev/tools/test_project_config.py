"""Tests for the project config — `.aiworkflowrc`, the one file a repo uses to
describe itself to the pipeline.

The subject is `project_config.load`: what it defaults, what it rejects, and
where each path resolves from. Whether a pointer's target exists is preflight's
question, not this module's, so nothing here touches the targets.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_project_config.py` or via pytest.
"""

import importlib.util
import sys
import tempfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "project_config", Path(__file__).resolve().parent / "project_config.py"
)
project_config = importlib.util.module_from_spec(_spec)
# Registered before exec: @dataclass resolves its annotations through
# sys.modules[cls.__module__], which a bare spec-load leaves unset.
sys.modules["project_config"] = project_config
_spec.loader.exec_module(project_config)


def write(tmp, text):
    root = Path(tmp)
    (root / project_config.CONFIG_NAME).write_text(text)
    return root


def load(tmp, text):
    return project_config.load(write(tmp, text))


def refuses(tmp, text, *fragments):
    try:
        project_config.load(write(tmp, text))
    except project_config.ConfigError as e:
        for fragment in fragments:
            assert fragment in str(e), f"{fragment!r} not in {e}"
        return str(e)
    raise AssertionError(f"accepted a config it should refuse:\n{text}")


# -- defaults ----------------------------------------------------------------

def test_a_config_naming_only_its_pointers_runs_every_phase():
    """The defaults are the pipeline's full behaviour, so the switches are
    what a project opts *out* with — nobody loses a phase by omission."""
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, 'spec_repo = "../specs"\n'
                        '[test_phase]\nstrategy = "t.md"\n'
                        '[doc_phase]\nplan = "d.md"\n')
        assert cfg.test_phase and cfg.doc_phase and cfg.push
        assert cfg.push_deploys, "a push not known to be harmless deploys"
        assert not cfg.push_deploys_stated, "and the file did not say so"


def test_a_push_that_deploys_nothing_says_so_and_a_push_switched_off_deploys_nothing():
    """`push.deploys` is what `/dev:run-slice` asks first on while Pilot's
    auto pilot is off: false for a project whose push is harmless, refused
    beside a push switched off, which deploys nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        assert not load(tmp, 'spec_repo = "../specs"\n'
                             '[push]\ndeploys = false\n').push_deploys
        stated = load(tmp, 'spec_repo = "../specs"\n[push]\ndeploys = true\n')
        assert stated.push_deploys and stated.push_deploys_stated
        assert not load(tmp, 'spec_repo = "../specs"\n'
                             '[push]\nenabled = false\n').push_deploys
        refuses(tmp, 'spec_repo = "../specs"\n[push]\nenabled = false\ndeploys = true\n',
                "disabled but still sets `deploys`")
        refuses(tmp, '[push]\ndeploys = "yes"\n', "must be true or false")


def test_an_unnamed_lease_is_a_devlock_that_never_engages():
    """One dev instance is a fact about a deployed project, not about every
    repo — so unlike the phases, the devlock defaults off."""
    with tempfile.TemporaryDirectory() as tmp:
        assert load(tmp, 'spec_repo = "../specs"\n').devlock_lease is None


def test_no_migrations_table_is_no_migration_check():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, 'spec_repo = "../specs"\n')
        assert cfg.migration_paths == () and cfg.migration_check is None


def test_a_migrations_table_reads_back_its_globs_and_its_command():
    """The globs stay pathspecs relative to the repo root — git matches
    them, so nothing resolves them here — and the command stays a string
    for `sh -c`."""
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, 'spec_repo = "../specs"\n[migrations]\n'
                        'paths = ["backend/versions/*.py", " db/**/*.sql "]\n'
                        'check = "test $(alembic heads | wc -l) -eq 1"\n')
        assert cfg.migration_paths == ("backend/versions/*.py", "db/**/*.sql")
        assert cfg.migration_check == "test $(alembic heads | wc -l) -eq 1"


def test_a_migrations_table_needs_both_keys_and_globs_relative_to_the_repo():
    """Either half alone is a check that silently never runs."""
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, '[migrations]\npaths = ["v/*.py"]\n',
                "needs both `paths` and `check`", "no `check`")
        refuses(tmp, '[migrations]\ncheck = "true"\n', "no `paths`")
        refuses(tmp, '[migrations]\n', "no `paths` and no `check`")
        refuses(tmp, '[migrations]\npaths = "v/*.py"\ncheck = "true"\n',
                "`migrations.paths`", "list of one or more")
        refuses(tmp, '[migrations]\npaths = []\ncheck = "true"\n',
                "list of one or more")
        refuses(tmp, '[migrations]\npaths = ["/abs/*.py"]\ncheck = "true"\n',
                "`/abs/*.py`", "relative to the repo root")
        refuses(tmp, '[migrations]\npaths = ["v/*.py"]\ncheck = ""\n',
                "`migrations.check`", "non-empty string")
        refuses(tmp, '[migrations]\npaths = ["v/*.py"]\ncheck = "true"\n'
                     'heads = 1\n', "unknown key", "`heads`")


def test_the_gate_mark_is_forty_minutes_unless_the_repo_sets_its_own():
    """A code round's step is marked once its own gate runs pass the
    minutes (D3): the operator's 40, or what `[progress]` sets."""
    with tempfile.TemporaryDirectory() as tmp:
        assert load(tmp, 'spec_repo = "../s"\n').gate_mark_minutes == 40
        assert project_config.GATE_MARK_MINUTES == 40
        assert load(tmp, 'spec_repo = "../s"\n[progress]\n'
                         'gate_mark_minutes = 15\n').gate_mark_minutes == 15
        assert load(tmp, 'spec_repo = "../s"\n[progress]\n'
                         ).gate_mark_minutes == 40


def test_the_gate_mark_is_a_positive_whole_number_of_minutes():
    with tempfile.TemporaryDirectory() as tmp:
        for value in ("0", "-5", "2.5", '"40"', "true"):
            refuses(tmp, f'[progress]\ngate_mark_minutes = {value}\n',
                    "`progress.gate_mark_minutes`",
                    "positive whole number of minutes",
                    "`gate_mark_minutes = 40`")
        refuses(tmp, '[progress]\ngate_mark = 40\n', "unknown key",
                "`gate_mark`", "`gate_mark_minutes`")
        refuses(tmp, 'progress = 40\n', "must be a table")


def test_a_phase_gate_runs_every_test_unless_the_repo_says_it_selects():
    """Off by default, unlike the phases: only a project whose test command
    selects can turn it on."""
    with tempfile.TemporaryDirectory() as tmp:
        assert load(tmp, 'spec_repo = "../specs"\n').gate_selection is False
        assert load(tmp, "[phase_gate]\n").gate_selection is False
        assert load(tmp, "[phase_gate]\nselection = false\n"
                    ).gate_selection is False
        assert load(tmp, "[phase_gate]\nselection = true\n"
                    ).gate_selection is True
        for value in ('"yes"', "1", "[]"):
            refuses(tmp, f"[phase_gate]\nselection = {value}\n",
                    "`phase_gate.selection`", "must be true or false")
        refuses(tmp, "[phase_gate]\nselect = true\n", "unknown key",
                "`select`", "Known keys: `selection`")
        refuses(tmp, "phase_gate = true\n", "must be a table",
                "write it as `[phase_gate]`")


def test_a_doc_gate_runs_every_test_unless_the_repo_says_it_selects():
    """Off by default, and a switch of its own: neither gate's sets the
    other's, and it needs no doc phase."""
    with tempfile.TemporaryDirectory() as tmp:
        def switches(text):
            cfg = load(tmp, text)
            return cfg.gate_selection, cfg.doc_gate_selection

        assert switches('spec_repo = "../specs"\n') == (False, False)
        assert switches("[doc_gate]\n") == (False, False)
        assert switches("[doc_gate]\nselection = false\n") == (False, False)
        assert switches("[doc_gate]\nselection = true\n") == (False, True)
        assert switches("[phase_gate]\nselection = true\n") == (True, False)
        assert switches("[doc_phase]\nenabled = false\n\n"
                        "[doc_gate]\nselection = true\n") == (False, True)
        for value in ('"yes"', "1", "[]"):
            refuses(tmp, f"[doc_gate]\nselection = {value}\n",
                    "`doc_gate.selection`", "must be true or false")
        refuses(tmp, "[doc_gate]\nselect = true\n", "unknown key",
                "`select`", "Known keys: `selection`")
        refuses(tmp, "doc_gate = true\n", "must be a table",
                "write it as `[doc_gate]`")


def test_origin_is_taken_before_the_lease_only_where_the_repo_says_so():
    """Off by default, and off where there is nothing to take it for: no
    lease, no test phase, no push."""
    lease = 'spec_repo = "../specs"\n[devlock]\nlease = "s/.devlock.lock"\n'
    with tempfile.TemporaryDirectory() as tmp:
        assert load(tmp, 'spec_repo = "../specs"\n').take_origin is False
        assert load(tmp, lease).take_origin is False
        assert load(tmp, lease + "take_origin = false\n").take_origin is False
        assert load(tmp, lease + "take_origin = true\n").take_origin is True
        for off in ("[test_phase]\nenabled = false\n",
                    "[push]\nenabled = false\n"):
            assert load(tmp, lease + "take_origin = true\n" + off
                        ).take_origin is False
        assert load(tmp, "[devlock]\ntake_origin = true\n"
                    ).take_origin is False
        for value in ('"yes"', "1", "[]"):
            refuses(tmp, lease + f"take_origin = {value}\n",
                    "`devlock.take_origin`", "must be true or false")
        refuses(tmp, lease + "takes_origin = true\n", "unknown key",
                "`takes_origin`", "`lease`, `take_origin`")


def test_switches_read_back_as_written():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, 'spec_repo = "../specs"\n'
                        '[test_phase]\nenabled = false\n'
                        '[doc_phase]\nenabled = false\n'
                        '[push]\nenabled = false\n')
        assert not cfg.test_phase and not cfg.doc_phase and not cfg.push
        assert cfg.test_strategy is None and cfg.doc_plan is None


# -- path resolution ---------------------------------------------------------

def test_pointers_resolve_against_the_repo_root_and_the_lease_against_specs():
    """Every path is the repo's except the lease: it names a file in the spec
    repo, the shared mount each contending code repo can see."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg = load(tmp, 'spec_repo = "../specs"\n'
                        'design_philosophy = "docs/discipline.md"\n'
                        '[test_phase]\nstrategy = "docs/t.md"\n'
                        '[devlock]\nlease = "scripts/.devlock.lock"\n')
        assert cfg.design_philosophy == root / "docs" / "discipline.md"
        assert cfg.test_strategy == root / "docs" / "t.md"
        assert cfg.spec_repo == root / ".." / "specs"
        assert cfg.devlock_lease == root / ".." / "specs" / "scripts" / ".devlock.lock"


def test_an_absolute_path_is_taken_as_given():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, f'spec_repo = "{tmp}/specs"\n')
        assert cfg.spec_repo == Path(tmp) / "specs"


# -- what it refuses ---------------------------------------------------------

def test_a_missing_config_prints_the_whole_schema():
    """The error text is how a repo self-onboards, so it carries the file
    rather than a pointer to documentation the reader has to go find."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            project_config.load(Path(tmp))
        except project_config.ConfigError as e:
            assert "spec_repo" in str(e) and "[test_phase]" in str(e)
        else:
            raise AssertionError("a missing config loaded")


def test_broken_toml_says_so():
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, 'spec_repo = ../specs\n', "not valid TOML")


def test_an_unknown_key_is_a_typo_not_a_key_to_ignore():
    """`enable = false` silently running the phase the project meant to switch
    off is exactly the failure the file exists to prevent."""
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, 'spec_repo = "../s"\n[test_phase]\nenable = false\n',
                "unknown key", "`enable`", "enabled")
        refuses(tmp, 'spec_repo = "../s"\nspecs_repo = "../s"\n',
                "unknown top-level key", "`specs_repo`", "`[[file_classes]]`")


def test_a_switched_off_phase_may_not_still_name_a_procedure_doc():
    """Reading the file, the pointer says the project has a testing strategy
    and the switch says it never runs. One of them is wrong."""
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, 'spec_repo = "../s"\n'
                     '[doc_phase]\nenabled = false\nplan = "d.md"\n',
                "disabled but still names", "`plan`")


def test_a_lease_with_no_spec_repo_to_resolve_it_against_is_refused():
    """Silently getting no devlock would look identical to a project that
    wanted none — and this one asked for one."""
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, '[devlock]\nlease = "scripts/.devlock.lock"\n',
                "relative to the spec repo", "`spec_repo` is not set")


def test_a_switch_must_be_a_boolean_and_a_pointer_a_path():
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, '[push]\nenabled = "yes"\n', "must be true or false")
        refuses(tmp, 'spec_repo = ""\n', "non-empty string")
        refuses(tmp, 'test_phase = "on"\n', "must be a table")


# -- file classes ---------------------------------------------------------------

def test_file_class_rules_load_in_the_files_order_and_none_is_an_empty_list():
    """The rules are the project's half of the labeller's classing, tried in
    order, so the order is kept; a project that states none has none, which
    the loops copy as `[]` so a removed rule reaches the labeller."""
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, 'spec_repo = "../s"\n'
                        '[[file_classes]]\nclass = "generated"\n'
                        'paths = ["backend/openapi-cache/**", " frontend/openapi-cache "]\n'
                        '[[file_classes]]\nclass = "docs"\npaths = ["*.md"]\n')
        assert cfg.file_classes == (
            {"class": "generated",
             "paths": ["backend/openapi-cache/**", "frontend/openapi-cache"]},
            {"class": "docs", "paths": ["*.md"]})
        assert load(tmp, 'spec_repo = "../s"\n').file_classes == ()


def test_a_file_class_rule_names_a_known_class_and_one_or_more_paths():
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, '[[file_classes]]\nclass = "vendored"\npaths = ["x/**"]\n',
                "`[[file_classes]]` 1", "'vendored'", "`generated`")
        refuses(tmp, '[[file_classes]]\nclass = "code"\npaths = []\n',
                "needs `paths`")
        refuses(tmp, '[[file_classes]]\nclass = "code"\npaths = "src/**"\n',
                "needs `paths`")
        refuses(tmp, '[[file_classes]]\nclass = "code"\npaths = ["src/**", ""]\n',
                "needs `paths`")
        refuses(tmp, '[[file_classes]]\nclass = "code"\n', "needs `paths`")
        refuses(tmp, '[[file_classes]]\nclass = "code"\npaths = ["a"]\npath = ["b"]\n',
                "unknown key", "`path`")
        refuses(tmp, '[file_classes]\nclass = "code"\npaths = ["a"]\n',
                "array of tables")


# -- component paths (AIWF-243) ------------------------------------------------

def test_component_paths_load_in_the_files_order_and_none_is_empty():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, 'spec_repo = "../s"\n'
                        '[[component_paths]]\ncomponent = "architecture"\n'
                        'paths = ["*/architecture.yaml", " docs/**/*.md "]\n'
                        '[[component_paths]]\ncomponent = " manual "\n'
                        'paths = ["manual/**"]\n')
        assert cfg.component_paths == (
            ("architecture", ("*/architecture.yaml", "docs/**/*.md")),
            ("manual", ("manual/**",)))
        assert load(tmp, 'spec_repo = "../s"\n').component_paths == ()


def test_a_component_paths_entry_names_one_component_once_and_its_globs():
    entry = '[[component_paths]]\ncomponent = "architecture"\n'
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, entry + 'paths = ["a"]\npath = ["b"]\n',
                "`[[component_paths]]` 1", "unknown key", "`path`")
        refuses(tmp, entry, "`component_paths.paths` of `architecture`",
                "one or more non-empty strings")
        refuses(tmp, entry + 'paths = []\n',
                "`component_paths.paths` of `architecture`")
        refuses(tmp, entry + 'paths = ["*.yaml", " "]\n',
                "one or more non-empty strings")
        refuses(tmp, entry + 'paths = ["/abs/architecture.yaml"]\n',
                "`/abs/architecture.yaml`", "relative to the repo root")
        refuses(tmp, '[[component_paths]]\npaths = ["a"]\n',
                "`[[component_paths]]` 1", "needs `component`")
        refuses(tmp, '[[component_paths]]\ncomponent = ""\npaths = ["a"]\n',
                "needs `component`")
        refuses(tmp, '[[component_paths]]\ncomponent = "root"\npaths = ["a"]\n',
                "names `root`", "every file no other component holds")
        refuses(tmp, entry + 'paths = ["a"]\n' + entry + 'paths = ["b"]\n',
                "`[[component_paths]]` 2", "names `architecture` again")
        refuses(tmp, '[component_paths]\ncomponent = "a"\npaths = ["a"]\n',
                "array of tables")


def test_no_refactor_table_holds_no_file_to_a_limit():
    with tempfile.TemporaryDirectory() as tmp:
        assert load(tmp, 'spec_repo = "../S"\n').refactor is None


def test_a_refactor_table_reads_back_its_limit_and_its_globs():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = load(tmp, 'spec_repo = "../S"\n[refactor]\nmax_lines = 1000\n'
                   'paths = ["**/*.py", " **/*.md "]\nexclude = ["alembic/**"]\n'
                   'spec_paths = ["design/database.md"]\n')
        assert cfg.refactor == project_config.Refactor(
            max_lines=1000, paths=("**/*.py", "**/*.md"), exclude=("alembic/**",),
            spec_paths=("design/database.md",))
        cfg = load(tmp, '[refactor]\nmax_lines = 900\npaths = ["*.py"]\n')
        assert cfg.refactor == project_config.Refactor(900, ("*.py",))


def test_a_refactor_table_needs_a_positive_limit_and_its_paths():
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, '[refactor]\npaths = ["*.py"]\n',
                "needs `max_lines` and `paths`", "no `max_lines`")
        refuses(tmp, '[refactor]\nmax_lines = 1000\n', "no `paths`")
        for bad in ("0", "-5", "true", '"1000"', "10.5"):
            refuses(tmp, f'[refactor]\nmax_lines = {bad}\npaths = ["*.py"]\n',
                    "`refactor.max_lines`", "positive whole number")
        refuses(tmp, '[refactor]\nmax_lines = 1\npaths = []\n',
                "`refactor.paths`", "one or more")
        refuses(tmp, '[refactor]\nmax_lines = 1\npaths = ["/abs/*.py"]\n',
                "relative to the repo root")
        refuses(tmp, '[refactor]\nmax_lines = 1\npaths = ["*.py"]\nexclude = []\n',
                "`refactor.exclude`")
        refuses(tmp, '[refactor]\nmax_lines = 1\npaths = ["*.py"]\nlimit = 3\n',
                "unknown key", "`limit`")
        refuses(tmp, '[refactor]\nmax_lines = 1\npaths = ["*.py"]\n'
                'spec_paths = ["design/*.md"]\n',
                "`refactor.spec_paths`", "`spec_repo` is not set")


TABLE = '[refactor]\nmax_lines = 1000\npaths = ["*.py"]\n'


def test_the_qlty_keys_default_to_qlty_off_and_its_own_test_patterns():
    with tempfile.TemporaryDirectory() as tmp:
        table = load(tmp, TABLE).refactor
        assert (table.qlty, table.function_complexity, table.identical_code,
                table.test_patterns, table.allow) == (
            False, 35, True, ("**/tests/**", "**/*.test.*", "**/*.spec.*"), ())


def test_the_qlty_keys_read_back_and_allow_holds_each_entry_by_its_kind():
    with tempfile.TemporaryDirectory() as tmp:
        table = load(tmp, TABLE + 'qlty = true\nfunction_complexity = 40\n'
                     'identical_code = false\ntest_patterns = ["t/**"]\n'
                     'allow = [\n'
                     '  { path = "a/b.py", function = "run" },\n'
                     '  { identical = ["c.py", " a.py ", "c.py"] },\n'
                     '  { identical = ["one.py"] },\n'
                     ']\n').refactor
        assert table == project_config.Refactor(
            max_lines=1000, paths=("*.py",), qlty=True, function_complexity=40,
            identical_code=False, test_patterns=("t/**",),
            allow=(("function", "a/b.py", "run"),
                   ("identical", ("a.py", "c.py")),
                   ("identical", ("one.py",))))
        assert [project_config.allow_toml(e) for e in table.allow] == [
            '{ path = "a/b.py", function = "run" }',
            '{ identical = ["a.py", "c.py"] }',
            '{ identical = ["one.py"] }']
        # accepted, and inert, while qlty is off
        assert load(tmp, TABLE + 'function_complexity = 20\n'
                    'allow = [{ identical = ["a.py"] }]\n').refactor.qlty is False


def test_the_qlty_keys_refuse_a_wrong_shape():
    with tempfile.TemporaryDirectory() as tmp:
        refuses(tmp, TABLE + 'qlty = "yes"\n', "`refactor.qlty`",
                "true or false")
        refuses(tmp, TABLE + 'identical_code = 1\n',
                "`refactor.identical_code`", "true or false")
        for bad in ("0", "-1", "true", '"35"', "3.5"):
            refuses(tmp, TABLE + f'function_complexity = {bad}\n',
                    "`refactor.function_complexity`", "positive whole number")
        refuses(tmp, TABLE + 'test_patterns = []\n', "`refactor.test_patterns`",
                "one or more")
        refuses(tmp, TABLE + 'test_patterns = [""]\n',
                "`refactor.test_patterns`")
        refuses(tmp, TABLE + 'allow = { path = "a.py", function = "f" }\n',
                "`refactor.allow`", "list of inline tables")
        for n, entry in (
                (1, '"a.py"'),
                (1, '{ path = "a.py" }'),
                (1, '{ function = "f" }'),
                (1, '{ path = "a.py", function = "" }'),
                (1, '{ path = " ", function = "f" }'),
                (1, '{ path = "a.py", function = "f", why = "x" }'),
                (1, '{ path = "a.py", identical = ["a.py"] }'),
                (1, '{ identical = [] }'),
                (1, '{ identical = "a.py" }'),
                (1, '{ identical = ["a.py", ""] }'),
                (1, '{ identical = [1] }'),
                (1, '{ path = 1, function = "f" }')):
            refuses(tmp, TABLE + f'allow = [{entry}]\n',
                    f"Entry {n} of `refactor.allow`", "write it as")
        refuses(tmp, TABLE + 'allow = [{ identical = ["a.py"] }, '
                '{ path = "a.py" }]\n', "Entry 2 of `refactor.allow`")
        refuses(tmp, TABLE + 'qlty_bar = 3\n', "unknown key", "`qlty_bar`")


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
