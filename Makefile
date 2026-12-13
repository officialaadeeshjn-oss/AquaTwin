# AquaTwin v2 Makefile
# Usage: make <target>

.PHONY: help install dev test lint build up down logs clean deploy sbom

# Default target
help:
	@echo "AquaTwin v2 - Digital Twin for Water Bodies"
	@echo ""
	@echo "Available targets:"
	@echo "  make install       - Install dependencies (conda/pip)"
	@echo "  make dev           - Start development environment"
	@echo "  make test          - Run tests"
	@echo "  make lint          - Run linting and type checking"
	@echo "  make build         - Build Docker image"
	@echo "  make up            - Start production stack"
	@echo "  make down          - Stop all containers"
	@echo "  make logs          - View logs"
	@echo "  make clean         - Clean up containers and volumes"
	@echo "  make deploy        - Deploy to Render"
	@echo "  make sbom          - Generate Software Bill of Materials"
	@echo ""

# ============================================
# Local Development
# ============================================
install:
	@echo "Installing dependencies..."
	conda env create -f environment.yml || pip install -r requirements.txt

install-dev:
	@echo "Installing development dependencies..."
	pip install -r requirements.txt
	pip install ruff black mypy pytest pytest-cov debugpy

dev:
	@echo "Starting development environment..."
	docker-compose -f docker-compose.yml -f docker-compose.dev.yml up

dev-build:
	@echo "Building and starting development environment..."
	docker-compose -f docker-compose.yml -f docker-compose.dev.yml up --build

# ============================================
# Testing & Quality
# ============================================
test:
	@echo "Running tests..."
	python -m pytest tests/ -v --cov=backend --cov-report=term-missing

test-watch:
	@echo "Running tests in watch mode..."
	python -m pytest tests/ -v --watch

lint:
	@echo "Running linting..."
	ruff check backend/ scripts/ tests/
	black --check backend/ scripts/ tests/
	mypy backend/ --ignore-missing-imports

format:
	@echo "Formatting code..."
	ruff check --fix backend/ scripts/ tests/
	black backend/ scripts/ tests/

type-check:
	@echo "Running type checking..."
	mypy backend/ --ignore-missing-imports

# ============================================
# Docker
# ============================================
build:
	@echo "Building Docker image..."
	docker build -t aquatwin:latest .

build-prod:
	@echo "Building production Docker image..."
	docker build -t aquatwin:prod --target production .

build-multi:
	@echo "Building multi-arch image..."
	docker buildx build --platform linux/amd64,linux/arm64 -t aquatwin:latest --push .

up:
	@echo "Starting production stack..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d

up-dev:
	@echo "Starting development stack..."
	docker-compose -f docker-compose.yml -f docker-compose.dev.yml up -d

down:
	@echo "Stopping all containers..."
	docker-compose down

down-volumes:
	@echo "Stopping containers and removing volumes..."
	docker-compose down -v

logs:
	@echo "Viewing logs..."
	docker-compose logs -f --tail=100

logs-app:
	@echo "Viewing app logs..."
	docker-compose logs -f app --tail=100

shell:
	@echo "Opening shell in app container..."
	docker-compose exec app bash

# ============================================
# Data & Reports
# ============================================
generate-data:
	@echo "Generating sample data..."
	python scripts/download_sample_data.py

run-pipeline:
	@echo "Running full pipeline..."
	python scripts/run_pipeline.py --verbose

generate-report:
	@echo "Generating report for station..."
	python -c "
from backend.services.data_service import DataService
from backend.reports.generator import ReportGenerator
ds = DataService()
rg = ReportGenerator()
rg.generate('WB_JAKKASANDRA', ds, 'reports/output/test_report.pdf', format='pdf')
print('Report generated!')
"

# ============================================
# Security
# ============================================
security-scan:
	@echo "Running security scans..."
	docker run --rm -v $(PWD):/app aquasecurity/trivy:latest fs /app
	bandit -r backend/ -f json -o bandit-results.json || true

sbom:
	@echo "Generating SBOM..."
	docker run --rm -v $(PWD):/app anchore/syft:latest /app -o spdx-json=sbom.spdx.json

# ============================================
# Deployment
# ============================================
deploy-staging:
	@echo "Deploying to staging..."
	@if [ -z "$$RENDER_DEPLOY_HOOK_STAGING" ]; then echo "RENDER_DEPLOY_HOOK_STAGING not set"; exit 1; fi
	curl -X POST "$$RENDER_DEPLOY_HOOK_STAGING"

deploy-prod:
	@echo "Deploying to production..."
	@if [ -z "$$RENDER_DEPLOY_HOOK_PROD" ]; then echo "RENDER_DEPLOY_HOOK_PROD not set"; exit 1; fi
	curl -X POST "$$RENDER_DEPLOY_HOOK_PROD"

# ============================================
# Cleanup
# ============================================
clean:
	@echo "Cleaning up..."
	docker-compose down -v --remove-orphans
	docker system prune -f

clean-all:
	@echo "Deep cleaning..."
	docker-compose down -v --remove-orphans
	docker system prune -af --volumes
	rm -rf sample_data/ reports/output/ __pycache__/ .pytest_cache/ .mypy_cache/ .ruff_cache/ htmlcov/

# ============================================
# Utilities
# ============================================
status:
	@echo "Container status:"
	docker-compose ps

health:
	@echo "Health checks:"
	curl -s http://localhost:8000/health | jq .

api-docs:
	@echo "Opening API docs..."
	@if command -v xdg-open > /dev/null; then xdg-open http://localhost:8000/docs; elif command -v open > /dev/null; then open http://localhost:8000/docs; fi

# ============================================
# CI/CD Helpers
# ============================================
ci-test:
	@echo "Running CI test suite..."
	python -m pytest tests/ -v --cov=backend --cov-report=xml --cov-fail-under=80

ci-lint:
	@echo "Running CI linting..."
	ruff check backend/ scripts/ tests/
	black --check backend/ scripts/ tests/
	mypy backend/ --ignore-missing-imports

ci-build:
	@echo "Building for CI..."
	docker build --target production -t aquatwin:ci .

# ============================================
# Monitoring
# ============================================
monitoring-up:
	@echo "Starting monitoring stack..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml --profile monitoring up -d

monitoring-down:
	@echo "Stopping monitoring stack..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml --profile monitoring down