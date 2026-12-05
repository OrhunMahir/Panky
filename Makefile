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
.PHONY: install-ocr replay split-ids holdout eval peek errors history degrade ocr-bench test-eval reproduce reproduce-c3 reproduce-c7c reproduce-c10 reproduce-c11 reproduce-c12 reproduce-c11-ocr reproduce-qf2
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

reproduce: # rerun test from the committed caches, model server unreachable; compare with FINAL byte for byte (rule 7d)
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
reproduce-c7c: # rebuild the combined candidate from the committed caches: medium-OCR run, small-OCR run, small-OCR run with rows along the tilt, second opinion
	@mkdir -p runs
	PANKY_READER=m2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c7c_first.csv
	PANKY_READER=2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c7c_second.csv
	PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run python -m panky.run --split test --out runs/c7c_third.csv
	uv run python -m panky.second_opinion runs/c7c_first.csv runs/c7c_second.csv runs/c7c_third.csv --out runs/reproduce_c7c.csv
	@cmp runs/reproduce_c7c.csv $(C7C) && echo "identical to $(C7C)" && shasum -a 256 runs/reproduce_c7c.csv

C10 ?= submissions/candidate_c10_test.csv
reproduce-c10: # rebuild candidate C10 from the committed caches: the three OCR runs of c7 combined, the run on the vision transcriptions (PANKY_READER=q), second opinion, vision codes
	@mkdir -p runs
	PANKY_READER=m2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c10_first.csv
	PANKY_READER=2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c10_second.csv
	PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run python -m panky.run --split test --out runs/c10_third.csv
	PANKY_READER=q $(OFFLINE) uv run python -m panky.run --split test --out runs/c10_vision.csv
	uv run python -m panky.second_opinion runs/c10_first.csv runs/c10_second.csv runs/c10_third.csv --out runs/c10_base.csv
	uv run python -m panky.vision_codes runs/c10_base.csv runs/c10_vision.csv --no-dates --out runs/reproduce_c10.csv
	@cmp runs/reproduce_c10.csv $(C10) && echo "identical to $(C10)" && shasum -a 256 runs/reproduce_c10.csv

C11 ?= submissions/candidate_c11_test.csv
reproduce-c11: # rebuild candidate C11 from the committed caches: the four runs of C10 with the code of C11, second opinion, agreement, vision codes
	@mkdir -p runs
	PANKY_READER=m2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c11_first.csv
	PANKY_READER=2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c11_second.csv
	PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run python -m panky.run --split test --out runs/c11_third.csv
	PANKY_READER=q $(OFFLINE) uv run python -m panky.run --split test --out runs/c11_vision.csv
	uv run python -m panky.second_opinion runs/c11_first.csv runs/c11_second.csv runs/c11_third.csv --out runs/c11_base.csv
	uv run python -m panky.agreement runs/c11_base.csv runs/c11_first.csv runs/c11_second.csv runs/c11_third.csv runs/c11_vision.csv --out runs/c11_agreed.csv
	uv run python -m panky.vision_codes runs/c11_agreed.csv runs/c11_vision.csv --no-dates --out runs/reproduce_c11.csv
	@cmp runs/reproduce_c11.csv $(C11) && echo "identical to $(C11)" && shasum -a 256 runs/reproduce_c11.csv

C12 ?= submissions/candidate_c12_test.csv
reproduce-c12: # rebuild candidate C12 from the committed caches: the runs and steps of C11; vision codes also takes both dates when the base breaks the payment terms and the vision reading keeps them
	@mkdir -p runs
	PANKY_READER=m2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c12_first.csv
	PANKY_READER=2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c12_second.csv
	PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run python -m panky.run --split test --out runs/c12_third.csv
	PANKY_READER=q $(OFFLINE) uv run python -m panky.run --split test --out runs/c12_vision.csv
	uv run python -m panky.second_opinion runs/c12_first.csv runs/c12_second.csv runs/c12_third.csv --out runs/c12_base.csv
	uv run python -m panky.agreement runs/c12_base.csv runs/c12_first.csv runs/c12_second.csv runs/c12_third.csv runs/c12_vision.csv --out runs/c12_agreed.csv
	uv run python -m panky.vision_codes runs/c12_agreed.csv runs/c12_vision.csv --out runs/reproduce_c12.csv
	@cmp runs/reproduce_c12.csv $(C12) && echo "identical to $(C12)" && shasum -a 256 runs/reproduce_c12.csv

C11_OCR ?= submissions/candidate_c11_ocr_only_test.csv
reproduce-c11-ocr: # rebuild the hedge candidate from the committed caches: C11 without the vision transcription (three OCR runs, second opinion, agreement)
	@mkdir -p runs
	PANKY_READER=m2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c11o_first.csv
	PANKY_READER=2 $(OFFLINE) uv run python -m panky.run --split test --out runs/c11o_second.csv
	PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run python -m panky.run --split test --out runs/c11o_third.csv
	uv run python -m panky.second_opinion runs/c11o_first.csv runs/c11o_second.csv runs/c11o_third.csv --out runs/c11o_base.csv
	uv run python -m panky.agreement runs/c11o_base.csv runs/c11o_first.csv runs/c11o_second.csv runs/c11o_third.csv --out runs/reproduce_c11_ocr.csv
	@cmp runs/reproduce_c11_ocr.csv $(C11_OCR) && echo "identical to $(C11_OCR)" && shasum -a 256 runs/reproduce_c11_ocr.csv

QF2 ?= submissions/candidate_qf2_test.csv
reproduce-qf2: # rebuild candidate QF2, a final without any vision model: the C11-OCR recipe, then codes, amounts, names and dates by the majority of the three OCR readings (panky.majority)
	@mkdir -p runs
	PANKY_READER=m2 $(OFFLINE) uv run python -m panky.run --split test --out runs/qf2_first.csv
	PANKY_READER=2 $(OFFLINE) uv run python -m panky.run --split test --out runs/qf2_second.csv
	PANKY_READER=2 PANKY_ROWS=level $(OFFLINE) uv run python -m panky.run --split test --out runs/qf2_third.csv
	uv run python -m panky.second_opinion runs/qf2_first.csv runs/qf2_second.csv runs/qf2_third.csv --out runs/qf2_base.csv
	uv run python -m panky.agreement runs/qf2_base.csv runs/qf2_first.csv runs/qf2_second.csv runs/qf2_third.csv --out runs/qf2_agreed.csv
	uv run python -m panky.majority runs/qf2_agreed.csv runs/qf2_first.csv runs/qf2_second.csv runs/qf2_third.csv --out runs/reproduce_qf2.csv
	@cmp runs/reproduce_qf2.csv $(QF2) && echo "identical to $(QF2)" && shasum -a 256 runs/reproduce_qf2.csv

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
