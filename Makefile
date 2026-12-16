# Thin wrappers over the Python CLIs (EDW's pattern). EDW's SQL Server must be running (make up).
PY ?= python3
AS_OF ?= 2026-06-30
export PYTHONPATH := python

.PHONY: help up edw-check deploy redeploy generate api rebuild full incremental resume rerun proof freeze-check test test-unit test-integration

help:            ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/ —/'

up:              ## Start EDW's SQL Server container (through EDW_REPO_DIR)
	$(PY) -m utilities.edw_pin --up

edw-check:       ## Fail unless EDW_REPO_DIR is the pinned EDW and EduDW has a succeeded EDW batch (ERP-DEC-11)
	$(PY) -m utilities.edw_pin

deploy:          ## Create or update the five erp_* schemas, logins, tables and procs in EduDW
	$(PY) -m utilities.deploy

redeploy:        ## Drop and recreate only the erp_* schemas; EDW's objects are never touched
	$(PY) -m utilities.deploy --drop

generate:        ## Generate the API stores and the defect manifest from EDW's files
	$(PY) -m generator.generate

api:             ## Serve the mock API: make api AS_OF=2025-10-31
	$(PY) -m mock_api.serve --as-of $(AS_OF)

rebuild:         ## The one command: edw-check, redeploy, generate, full batch as of AS_OF, print the proof
	$(PY) -m orchestration.rebuild --as-of $(AS_OF)

full:            ## Full batch into empty erp_* schemas (needs `make api` running)
	$(PY) -m orchestration.run full --as-of $(AS_OF)

incremental:     ## Incremental batch (needs `make api AS_OF=...` running)
	$(PY) -m orchestration.run incremental --as-of $(AS_OF)

resume:          ## Continue the latest failed ERP batch from its failed step
	$(PY) -m orchestration.run resume

rerun:           ## Reprocess a finished batch from erp_raw: make rerun BATCH=3
	$(PY) -m orchestration.run rerun --batch-id $(BATCH)

proof:           ## Write datasets/proof/erp_proof.json from the deployed warehouse (D11)
	$(PY) -m validation.proof write

freeze-check:    ## Compare the deployed erp_* schemas with sql/schema_freeze.json
	$(PY) -m utilities.schema

test:            ## Every test (integration tests need SQL Server and EDW loaded)
	$(PY) -m pytest

test-unit:       ## Tests that need no database
	$(PY) -m pytest tests/unit

test-integration: ## Tests against SQL Server
	$(PY) -m pytest tests/integration -m integration
