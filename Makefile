.PHONY: build up down logs clean shell restart help setup check status

# Handle service arguments
SERVICE ?= $(word 2,$(MAKECMDGOALS))
VALID_services := api ui mlflow postgres

# Docker Compose command (Compose v2 plugin required)
COMPOSE ?= docker compose

# Single root-level .env shared by all services
ENV_FILE := .env

help:
	@echo "AdventureWorks DSPy Demo — Common Commands"
	@echo ""
	@echo "Getting Started:"
	@echo "  make setup          - Validate dev environment (check .env, Docker, etc)"
	@echo "  make up             - Start all services"
	@echo "  make down           - Stop all services"
	@echo ""
	@echo "Building:"
	@echo "  make build          - Rebuild all Docker images"
	@echo "  make build api      - Rebuild just the API image"
	@echo "  make build ui       - Rebuild just the UI image"
	@echo "  make build postgres - Rebuild the postgres image (reloads AdventureWorks data)"
	@echo "  make build-clean    - Rebuild everything without cache"
	@echo ""
	@echo "Service Management:"
	@echo "  make restart api    - Restart the API service"
	@echo "  make status         - Show status of all services"
	@echo ""
	@echo "Debugging:"
	@echo "  make logs           - Tail logs from all services"
	@echo "  make logs api       - Tail API logs only"
	@echo "  make shell api      - Open shell in the API container"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean          - Stop services and remove volumes (wipes DB + MLflow data)"
	@echo ""
	@echo "Services:"
	@echo "  - UI:     http://localhost:5173"
	@echo "  - API:    http://localhost:8000"
	@echo "  - MLflow: http://localhost:5001"

# Prevent Make from trying to build service names as targets
.SILENT: %
%:
	@:

setup:
	@echo "Validating development environment..."
	@if ! docker info > /dev/null 2>&1; then \
		echo "❌ Docker is not running. Please start Docker first."; \
		exit 1; \
	fi
	@if [ ! -f "$(ENV_FILE)" ]; then \
		echo "❌ .env not found. Please create .env based on .env.example"; \
		exit 1; \
	fi
	@echo "✅ Basic environment validation completed."

up: setup
	@echo "Starting services..."
	@cd local && $(COMPOSE) --env-file ../$(ENV_FILE) up -d
	@echo ""
	@echo "Services will be available at:"
	@echo "   → UI:     http://localhost:5173"
	@echo "   → API:    http://localhost:8000"
	@echo "   → MLflow: http://localhost:5001"
	@echo ""
	@echo "💡 Use 'make status' to check health"
	@echo "💡 Use 'make logs' to tail logs"

build:
	@if [ -z "$(SERVICE)" ]; then \
		cd local && $(COMPOSE) --env-file ../$(ENV_FILE) build; \
	else \
		cd local && $(COMPOSE) --env-file ../$(ENV_FILE) build $(SERVICE); \
	fi

build-clean:
	@if [ -z "$(SERVICE)" ]; then \
		cd local && $(COMPOSE) --env-file ../$(ENV_FILE) build --no-cache; \
	else \
		cd local && $(COMPOSE) --env-file ../$(ENV_FILE) build $(SERVICE) --no-cache; \
	fi

down:
	cd local && $(COMPOSE) down

logs:
	@SERVICES="$(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))"; \
	if [ -z "$$SERVICES" ]; then \
		cd local && $(COMPOSE) logs -f; \
	else \
		cd local && $(COMPOSE) logs -f $$SERVICES; \
	fi

shell:
	@if [ -z "$(SERVICE)" ]; then \
		echo "❌ Please specify a service: make shell api|ui|postgres"; \
		exit 1; \
	fi
	cd local && $(COMPOSE) exec $(SERVICE) sh

restart:
	@if [ -z "$(SERVICE)" ]; then \
		echo "❌ Please specify a service: make restart api|ui|mlflow"; \
		exit 1; \
	fi
	cd local && $(COMPOSE) restart $(SERVICE)

status:
	@cd local && $(COMPOSE) ps

clean:
	cd local && $(COMPOSE) down -v --remove-orphans
