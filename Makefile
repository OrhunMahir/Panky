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
.PHONY: install-ocr reproduce-second replay split-ids holdout eval peek errors history degrade ocr-bench test-eval reproduce
FINAL ?= submissions/final_test_ocr2.csv
SECOND ?= submissions/candidate_tilt_second_opinion_test.csv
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

reproduce: # rerun test from the committed caches, model server unreachable; compare with FINAL byte for byte (rule 7d)
	@mkdir -p runs
	LLM_BASE_URL=http://127.0.0.1:9 LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all uv run python -m panky.run --split test --out runs/reproduce_test.csv
	@cmp runs/reproduce_test.csv $(FINAL) && echo "identical to $(FINAL)" && shasum -a 256 runs/reproduce_test.csv

reproduce-second: # rule 7d for a file made of two runs: test from the committed caches with the rows as read and with rows along the tilt (PANKY_ROWS=level), combined by panky.second_opinion; compare with SECOND byte for byte
	@mkdir -p runs
	LLM_BASE_URL=http://127.0.0.1:9 LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all uv run python -m panky.run --split test --out runs/reproduce_first.csv
	PANKY_ROWS=level LLM_BASE_URL=http://127.0.0.1:9 LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all uv run python -m panky.run --split test --out runs/reproduce_second.csv
	uv run python -m panky.second_opinion runs/reproduce_first.csv runs/reproduce_second.csv --out runs/reproduce_second_opinion.csv
	@cmp runs/reproduce_second_opinion.csv $(SECOND) && echo "identical to $(SECOND)" && shasum -a 256 runs/reproduce_second_opinion.csv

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
