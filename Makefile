# Platform Runtime & Services — thin wrappers around the checks CI runs.
# Usage: make [target]   |   override the interpreter with PYTHON=python3

PYTHON ?= python

IMPORT_MODULES := weave_cache weave_codec weave_compat weave_compiler weave_config \
	weave_db weave_event weave_fs weave_i18n weave_memory weave_net weave_observability \
	weave_plugin weave_proto weave_queue weave_scheduler weave_search weave_security \
	weave_spec weave_stack weave_stream weave_workflow weave_energy weave_fabric
IMPORT_NUMPY := weave_detect weave_chip_adapter

SMOKE_MODULES := weave_spec weave_fabric weave_cache weave_config weave_event \
	weave_queue weave_workflow weave_stream weave_codec weave_plugin

.PHONY: help verify imports smoke stack test clean

help:
	@echo "make verify   - provenance hashes, py_compile, README link check (python verify.py)"
	@echo "make imports  - import every module that can import in a bare interpreter"
	@echo "make smoke    - run the offline module demos that are known to exit 0"
	@echo "make stack    - full 19-layer weave_stack.py run"
	@echo "make test     - verify + imports + smoke"
	@echo "make clean    - remove __pycache__ and .verify-* leftovers"
	@echo "PYTHON=$(PYTHON)"

verify:
	@$(PYTHON) verify.py

imports:
	@$(PYTHON) -c "import importlib, importlib.util; mods = '$(IMPORT_MODULES)'.split(); gated = '$(IMPORT_NUMPY)'.split(); have_numpy = importlib.util.find_spec('numpy') is not None; done = [importlib.import_module(m) for m in mods]; extra = [importlib.import_module(m) for m in gated] if have_numpy else []; print('import matrix: %d/%d modules imported%s' % (len(done) + len(extra), len(mods) + len(gated), '' if have_numpy else ' (%d numpy-gated skipped)' % len(gated)))"

smoke:
	@for m in $(SMOKE_MODULES); do \
		$(PYTHON) $$m.py > /dev/null || exit 1; \
		echo "smoke ok   $$m"; \
	done

stack:
	@$(PYTHON) weave_stack.py

test: verify imports smoke

clean:
	@rm -rf __pycache__ .verify-* 2>/dev/null || true
