# Thin shim: `make <target>` and `bobp make <target>` forward to Taskfile.yml (go-task).
# All build logic lives in Taskfile.yml; the toolchain is declared in mise.toml
# (run `make setup` once, or `mise install`). Variables such as FILE, ARGS, E2E_ARGS,
# DIR, PORT and PI_PATCH reach the tasks through the environment.

export PATH := $(HOME)/.local/share/mise/shims:$(HOME)/.local/bin:/snap/bin:$(PATH)

.DEFAULT_GOAL := help
.PHONY: _check-task

_check-task:
	@command -v task >/dev/null 2>&1 || { echo "Error: 'task' (go-task) is not installed. Run 'mise install' (https://mise.jdx.dev)."; exit 1; }

Makefile Taskfile.yml mise.toml: ;

%: _check-task
	@task $@
