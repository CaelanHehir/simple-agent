# Work log — sandbox (bturro)

## Session (2026-10-16 → 2026-10-18)

Focus: read the subject, designed the sandbox from first principles, started the
interactive REPL. Full design reasoning lives in `NOTES.md`.

### Learned / reasoned
- **Execution core:** `exec(code, namespace)` with one dict (passed as globals so
  comprehensions/closures resolve correctly); same dict reused → variables persist.
- **compile modes:** `"single"` for the human REPL (auto-echoes expressions),
  `"exec"` for agent blocks. `eval` = expressions, `exec` = statements.
- **Proved the escape in our own code:** with `__builtins__ = {'print': print}`,
  `().__class__.__bases__[0].__subclasses__()` still reaches the full class graph,
  and `<method>.__globals__` hands back the REAL builtins + `os.environ` (API keys!).
  ⇒ in-process restriction is NOT a wall; the OS boundary is.
- **allowlist > blocklist:** false-positive (safe code blocked, cheap) beats
  false-negative (escape, catastrophic). Generous with SAFE builtins is free;
  capability builtins (open/eval/exec/__import__/compile) stay out — also because
  `exam_sandbox.sh` tests builtin/import block independently.
- **final_answer** = a custom exception that is raised (carries the value) → stops
  exec. Exception handling: `except FinalAnswer` then `except Exception`; let
  KeyboardInterrupt/SystemExit propagate (they're BaseException, not Exception).
- **Tracebacks don't cross a process boundary / can't be pickled** → format in the
  child to strings. `traceback.format_exception_only` = clean error w/o frame chain;
  compile-time SyntaxError (no frames) vs runtime raise (full stack) explains the
  "clean vs noisy" traceback difference.
- **MCP tools** run OUTSIDE the sandbox (separate server, not subject to sandbox
  timeout). Sandbox injects wrapper functions into the namespace that forward calls
  to the MCP client. Tools are DISCOVERED at runtime ("list tools") — nothing
  hardcoded; wrappers + the sandbox manual are generated from the same schema.

### Decisions
- **subprocess architecture** (not multiprocessing): fresh interpreter, explicit
  scrubbed `env=` (no API keys in the child), flat JSON over stdin/stdout. Child
  spawned ONCE before the loop; child owns the persistent namespace; parent holds
  keys + loop and never execs LLM code.
- REPL uses `codeop.compile_command` for multiline continuation; agent path doesn't
  need it (LLM sends complete blocks).
- Prompt color dropped — libedit (macOS readline) doesn't honor `\001/\002`
  width markers, so colored prompts corrupt history redraw. Plain `>>> ` / `... `.

### Code progress
- Packaging fixed: added `[build-system]` (hatchling) + `packages = ["src/sandbox"]`,
  entry point `sandbox.__main__:main`. `uv run sandbox` works.
- `interactive_sandbox()`: input loop, `codeop.compile_command` multiline buffer,
  `exec` into namespace, SyntaxError shown via `format_exception_only`, readline
  history, `exit`/EOF handling, KeyboardInterrupt caught.
- Argparse: `template_file_path` (nargs="?"), `--mcp-stdio`, `--mcp-server`.

### Open / next
- Add `except Exception` around the exec so runtime errors don't crash the REPL.
- Builtins allowlist: in SandboxConfig vs hardcoded vs hardcoded-default-config-narrows
  (leaning hardcoded, security-critical, shouldn't be user-wideneable).
- MCP client placement: parent vs child (how a wrapper call crosses to the server).
- Killability of the long-lived child (interrupt-inside vs parent-kills + namespace
  loss tradeoff).
- OS-level filesystem enforcement with stdlib only (MBPP, no Docker).
- Move the subprocess child + JSON protocol from design to code.
