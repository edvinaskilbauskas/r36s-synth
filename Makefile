.PHONY: build test package run bench
build:
	engine/build.sh

test:
	python3 tests/test_engine.py
	python3 tests/test_app.py
	python3 tests/test_update.py

package:
	scripts/package.sh

run:
	SYNTH_DEVICE=default python3 -B app/synth.py --window

bench:
	app/engine-$$(uname -m) --bench
