PYTHON ?= python
LIMIT ?= 50
CARD_LIMIT ?= 5

.PHONY: help sync install pipeline-dry-run pipeline-sample pipeline-full test web-install web-dev web-build clean-cache

help:
	@echo "Available targets:"
	@echo "  sync             - Update read-only upstream/mianstack submodule"
	@echo "  install          - Install Python pipeline dependencies"
	@echo "  pipeline-dry-run - Dry-run pipeline on LIMIT=$(LIMIT) items without API calls"
	@echo "  pipeline-sample  - Run pipeline end-to-end on sample LIMIT=$(LIMIT) (cards=$(CARD_LIMIT))"
	@echo "  pipeline-full    - Run full parse, dedup, and role filter pipeline"
	@echo "  test             - Run Python unit tests under pipeline/tests"
	@echo "  web-install      - Install frontend dependencies in web/"
	@echo "  web-dev          - Start local Vite dev server in web/"
	@echo "  web-build        - Build static site in web/"
	@echo "  clean-cache      - Clear index/cache directory"

sync:
	git submodule update --init --recursive --remote upstream/mianstack

install:
	$(PYTHON) -m pip install -r pipeline/requirements.txt

pipeline-dry-run:
	$(PYTHON) pipeline/parse_mianstack.py --limit $(LIMIT) --dry-run
	$(PYTHON) pipeline/dedup_cluster.py --limit $(LIMIT) --dry-run
	$(PYTHON) pipeline/role_filter.py --limit $(LIMIT) --dry-run
	$(PYTHON) pipeline/generate_cards.py --limit $(CARD_LIMIT) --dry-run

pipeline-sample:
	$(PYTHON) pipeline/parse_mianstack.py --limit $(LIMIT)
	$(PYTHON) pipeline/dedup_cluster.py --limit $(LIMIT)
	$(PYTHON) pipeline/role_filter.py --limit $(LIMIT)
	$(PYTHON) pipeline/generate_cards.py --limit $(CARD_LIMIT)

pipeline-full:
	$(PYTHON) pipeline/parse_mianstack.py
	$(PYTHON) pipeline/dedup_cluster.py
	$(PYTHON) pipeline/role_filter.py

test:
	$(PYTHON) -m unittest discover -s pipeline/tests -p "test_*.py" -v

web-install:
	cd web && npm install

web-dev:
	cd web && npm run dev

web-build:
	cd web && npm run build

clean-cache:
	$(PYTHON) -c "import shutil, pathlib; p = pathlib.Path('index/cache'); shutil.rmtree(p, ignore_errors=True); p.mkdir(parents=True, exist_ok=True)"
