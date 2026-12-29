.DEFAULT_GOAL := help
.PHONY: help lint

help: ## List the available commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

lint: ## Lint every chart under charts/
	@for chart in charts/*/; do helm lint "$$chart" || exit 1; done
