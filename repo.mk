# blood_indexer: the contract is that of hero_indexer, the service has a name of its own
# The program is hindex (server/): the server and the command line. The service keeps the name blood_indexer.
NAME     = hindex
CONTRACT = hero_indexer
COMPAT_CMD = python3 compatibility_test/compare.py

##@ blood_indexer
.PHONY: contract performance screens test-screens docs-check docs-build
HDOCS ?= $(if $(wildcard $(HOME)/hero/bin/hdocs),$(HOME)/hero/bin/hdocs,$(shell command -v hdocs))

docs-check: ## Check manual chapter order and links
	@$(HDOCS) check docs/blood_indexer_manual

docs-build: ## Build PDF and ebook manual
	@$(HDOCS) build docs/blood_indexer_manual --strict

contract: ## Copy the contract again from ../hero_indexer, not the screens: those are ours. Commit it by itself
	@rsync -a --delete --exclude=/oschema --exclude=/happs --exclude=/happs2 ../hero_indexer/services/hero_indexer/ services/hero_indexer/
	@git status --short services

performance: release ## Rust beside ours: writes target/performance.json
	@python3 performance_test/measure.py

screens: ## happs (for the Rust Navigator) is a copy of happs2: change it there, then this
	@rsync -a --delete services/hero_indexer/happs2/ services/hero_indexer/happs/

test-screens: ## Open every page of the screens on the service that runs here
	@diff -r services/hero_indexer/happs2 services/hero_indexer/happs
	@python3 integration_test/screens.py
