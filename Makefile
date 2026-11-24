.PHONY: verify imports smoke test clean

MODULES = weave_spec weave_fabric weave_energy weave_energy_plot \
          weave_chip_adapter weave_detect weave_memory weave_compiler \
          weave_compat weave_proto weave_security weave_net weave_db \
          weave_fs weave_display weave_search weave_observability \
          perf_monitor weave_scheduler weave_workflow weave_event \
          weave_config weave_plugin weave_cache weave_queue weave_codec \
          weave_stream weave_i18n

# Provenance hashes + syntax + README links. Static only.
verify:
	python verify.py

# Import every module (exercises the import graph, nothing else).
imports:
	python -c "import weave_spec, weave_fabric, weave_energy, weave_energy_plot, weave_chip_adapter, weave_detect, weave_memory, weave_compiler, weave_compat, weave_proto, weave_security, weave_net, weave_db, weave_fs, weave_display, weave_search, weave_observability, perf_monitor, weave_scheduler, weave_workflow, weave_event, weave_config, weave_plugin, weave_cache, weave_queue, weave_codec, weave_stream, weave_i18n; print('all 28 modules imported')"

# Execute each module's __main__ demo. Known state (2026-11-24):
# 26 pass; weave_proto and weave_display fail — see docs/REVIEW.md F2.
smoke:
	@fail=0; total=0; \
	for m in $(MODULES); do \
	  total=$$((total+1)); \
	  printf '%-22s ' $$m; \
	  if python -X utf8 $$m.py >/dev/null 2>&1; then echo ok; \
	  else echo FAIL; fail=$$((fail+1)); fi; \
	done; \
	echo "---- $$((total-fail))/$$total modules ran their demo"; \
	test $$fail -eq 0

# Behavioural test seam: the only suite covering this slice lives in the
# sibling repository, so run it when weave-os is checked out next to this one.
test:
	@if [ -d ../weave-os/tests ]; then \
	  cd ../weave-os && PYTHONPATH=../weave-core python tests/test_weave_proto.py; \
	else \
	  echo "no ../weave-os/tests — falling back to static check"; \
	  python verify.py; \
	fi

clean:
	rm -rf __pycache__ examples/__pycache__ .pytest_cache
