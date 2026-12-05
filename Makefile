.PHONY: help uv install download-data lint format test score
export PATH := $(HOME)/.local/bin:$(PATH)
# uv run loads LLM_NAME, LLM_BASE_URL, LLM_API_KEY from .env (gitignored; copy .env.example)
ifneq ($(wildcard .env),)
export UV_ENV_FILE := .env
endif
COMPETITION ?= hackapertus-artificialy
GROUND_TRUTHS ?= data/train.csv
PREDICTIONS ?= train_submission.csv
ONLY_SUBMITTED ?= false

help: # list the commands
	@awk -F ':.*# ' '/^[a-z-]+:.*# /{printf "%-14s %s\n", $$1, $$2}' Makefile

uv: # install uv, unless it is there
	@command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh

install: uv # install the dependencies into .venv
	uv sync

download-data: # download the data of the competition from Kaggle into data/
	uv run kaggle competitions download $(COMPETITION) -p data
	uv run python -m zipfile -e data/$(COMPETITION).zip data
	rm data/$(COMPETITION).zip

lint: # check the code with ruff
	uv run ruff check

format: # format the code with ruff
	uv run ruff format

test: # run the tests of utils/, and yours if you add them to tests/
	uv run pytest tests

score: # score your train PREDICTIONS, against train's GROUND_TRUTHS; ONLY_SUBMITTED=true leaves out the invoices you did not predict
	uv run python -m utils.score "$(PREDICTIONS)" "$(GROUND_TRUTHS)" $(if $(filter true,$(ONLY_SUBMITTED)),--only-submitted)

# --- Elsinore evaluation: src/evaluation, used by .claude/skills/elsinore-eval -----------------
.PHONY: install-ocr replay split-ids holdout eval peek errors history degrade ocr-bench test-eval reproduce reproduce-ocr2 reproduce-c3 reproduce-c7c c7-readings reproduce-digit-repair
FINAL ?= submissions/final_test_ocr2.csv
SPLIT ?= dev
CHANGE ?=
RUN_SECONDS ?=
ENGINES ?= pdftext
LIMIT ?= 0
DEGRADED ?=
FIELD ?=
MODEL ?=
DETAIL ?=
OUT ?= runs/replay.csv
FROM ?=

install-ocr: # the OCR engines for make ocr-bench (Docling, PaddleOCR); rerun after make install, which removes them
	uv sync --group ocr

reproduce: reproduce-digit-repair # rebuild the frozen candidate of this branch

reproduce-ocr2: # reproduce the older single-reader FINAL
	@mkdir -p runs
	LLM_BASE_URL=http://127.0.0.1:9 LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all uv run python -m panky.run --split test --out runs/reproduce_test.csv
	@cmp runs/reproduce_test.csv $(FINAL) && echo "identical to $(FINAL)" && shasum -a 256 runs/reproduce_test.csv

OFFLINE = LLM_BASE_URL=http://127.0.0.1:9 LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all
C3 ?= submissions/candidate_c3_test.csv
reproduce-c3: # rebuild candidate C3 (Kaggle 0.97397) from the committed caches: medium-OCR run, small-OCR run, second opinion
	@mkdir -p runs
	PANKY_READER=m2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c3_first.csv
	PANKY_READER=2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c3_second.csv
	uv run python -m panky.second_opinion runs/c3_first.csv runs/c3_second.csv --out runs/reproduce_c3.csv
	@cmp runs/reproduce_c3.csv $(C3) && echo "identical to $(C3)" && shasum -a 256 runs/reproduce_c3.csv

C7C ?= submissions/candidate_c7_combined_test.csv
c7-readings: # run the three C7 readers and combine them with the decision policy of this checkout
	@mkdir -p runs
	PANKY_READER=m2 PANKY_ROWS= $(OFFLINE) uv run --offline --no-sync python -m panky.run --split test --out runs/c7c_first.csv
	PANKY_READER=2 PANKY_ROWS= $(OFFLINE) uv run --offline --no-sync python -m panky.run --split test --out runs/c7c_second.csv
	PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run --offline --no-sync python -m panky.run --split test --out runs/c7c_third.csv
	uv run --offline --no-sync python -m panky.second_opinion runs/c7c_first.csv runs/c7c_second.csv runs/c7c_third.csv --out runs/reproduce_c7c.csv

reproduce-c7c: c7-readings # compare the combined output with the historical C7 artifact
	@cmp runs/reproduce_c7c.csv $(C7C) && echo "identical to $(C7C)" && shasum -a 256 runs/reproduce_c7c.csv

reproduce-digit-repair: # rebuild using only committed answers and digit evidence, then verify the whole CSV
	@mkdir -p runs
	@PANKY_CACHE_ONLY=1 PANKY_CACHE=cache/llm $(MAKE) -s c7-readings >runs/digit_baseline.log 2>&1 || { echo "Baseline failed. See runs/digit_baseline.log"; exit 1; }
	@PANKY_CACHE_ONLY=1 PANKY_CACHE=cache/llm $(OFFLINE) uv run --offline --no-sync python -m panky.digit_run runs/reproduce_c7c.csv logs/c7c_first_detail.jsonl logs/c7c_second_detail.jsonl logs/c7c_third_detail.jsonl --cohort test --out runs/digit_repair_test.csv
	@shasum -a 256 -c eval/digit_repair/reproduce.sha256

.PHONY: digit-dev digit-holdout digit-damaged
digit-dev digit-holdout: digit-%:
	@mkdir -p runs logs
	@PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run --offline --no-sync python -m evaluation.replay eval/tilt_rows/$*_detail.jsonl runs/digit_$*_base.csv --detail-out logs/digit_$*_base.jsonl
	@PANKY_CACHE_ONLY=1 $(OFFLINE) uv run --offline --no-sync python -m panky.digit_run runs/digit_$*_base.csv logs/digit_$*_base.jsonl --cohort $* --out runs/digit_$*.csv

digit-damaged:
	@mkdir -p runs logs
	@PANKY_READER=2 PANKY_ROWS= $(OFFLINE) uv run --offline --no-sync python -m evaluation.replay eval/digit_repair/damaged_detail.jsonl.gz runs/digit_damaged_base.csv --detail-out logs/digit_damaged_base.jsonl
	@PANKY_CACHE_ONLY=1 $(OFFLINE) uv run --offline --no-sync python -m panky.digit_run runs/digit_damaged_base.csv logs/digit_damaged_base.jsonl --cohort damaged --out runs/digit_damaged.csv

replay: # re-decide DETAIL (a panky.run logs/*_detail.jsonl) with the current code, no model calls; OUT=runs/replay.csv; FROM=train|test|degraded for an old DETAIL
	uv run python -m evaluation.replay "$(DETAIL)" "$(OUT)" $(if $(FROM),--split $(FROM))

split-ids: # print the ids of SPLIT, one per line, to run the pipeline on exactly that split
	@uv run python -m evaluation.splits --list $(SPLIT)

holdout: # once: set aside 100 training invoices (eval/holdout_ids.txt, stratified, seed 42); commit it
	uv run python -m evaluation.splits

eval: # score PREDICTIONS on SPLIT=dev|holdout, log to eval/runs.csv; CHANGE="what changed" RUN_SECONDS=<run on this split> MODEL=<if not .env's>
	uv run python -m evaluation.run "$(PREDICTIONS)" --split $(SPLIT) --change "$(CHANGE)" $(if $(RUN_SECONDS),--seconds $(RUN_SECONDS)) $(if $(MODEL),--model $(MODEL))

peek: # like eval, but print only, no row: for uncommitted work in progress
	uv run python -m evaluation.run "$(PREDICTIONS)" --split $(SPLIT) --no-log $(if $(MODEL),--model $(MODEL))

errors: # dev only: each wrong field and decision, truth vs predicted; FIELD=total LIMIT=40
	uv run python -m evaluation.errors "$(PREDICTIONS)" $(if $(FIELD),--field $(FIELD)) $(if $(filter-out 0,$(LIMIT)),--limit $(LIMIT))

history: # the run log of SPLIT as a markdown table, oldest first; SPLIT=holdout for the report
	uv run python -m evaluation.history --split $(SPLIT)

degrade: # degraded copies of SPLIT invoices in data/degraded/ (rotated, stained, struck out); LIMIT=50
	uv run python -m evaluation.degrade --split $(SPLIT) --limit $(LIMIT)

ocr-bench: # OCR ceiling per engine, field and format; ENGINES=pdftext,docling,paddle,apertus DEGRADED=1
	uv run python -m evaluation.ocr_bench --engines $(ENGINES) --split $(SPLIT) --limit $(LIMIT) $(if $(DEGRADED),--degraded)

test-eval: # the tests of src/evaluation
	uv run pytest tests/evaluation_test.py -q
# --- end Elsinore evaluation ---
