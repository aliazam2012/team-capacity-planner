# Every target runs through uv, so the lockfile decides every version.
UV ?= uv
.PHONY: setup check lint types test eval eval-recorded record backtest report purity audit

setup:
	$(UV) sync

check: lint types test

lint:
	$(UV) run ruff check .
	$(UV) run ruff format --check .

types:
	$(UV) run mypy src/capacity_planner

test:
	$(UV) run pytest

# The assistant's golden set and the forecast calibration gate.
eval:
	$(UV) run capacity eval --reports var/eval-reports $(ARGS)
	$(UV) run capacity backtest --reports var/backtest-reports

# Replay the committed cassettes of a real model through the same floors.
eval-recorded:
	$(UV) run capacity eval --mode recorded

# Spends money: records a real model under a cap. Sample first, then the approved share:
# make record ARGS="--limit 3 --max-usd 0.5"
record:
	$(UV) run capacity eval --mode record $(ARGS)

backtest:
	$(UV) run capacity backtest --reports reports

report:
	$(UV) run capacity report --out var/site

purity:
	$(UV) run freight-purity .
	$(UV) run freight-links .

# Audit the locked third-party dependencies (this repo's own packages excluded).
audit:
	$(UV) export --no-emit-project --format requirements-txt -q | grep -v ' @ git+' > .audit-requirements.txt
	$(UV) tool run --python 3.12 pip-audit==2.9.0 -r .audit-requirements.txt --no-deps --disable-pip --progress-spinner off
	rm -f .audit-requirements.txt
