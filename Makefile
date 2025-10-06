# Slack Clone Backend - Server Management
# Author: Abdullah (Abdullah007bajwa)

.PHONY: help dev prod stop clean logs test install

# Default target
help:
	@echo "Slack Clone Backend - Server Management"
	@echo "======================================"
	@echo ""
	@echo "Development Commands:"
	@echo "  make dev          Start development server with auto-reload"
	@echo "  make dev-docker   Start development server in Docker"
	@echo "  make logs         Show server logs"
	@echo "  make stop         Stop all running servers"
	@echo ""
	@echo "Production Commands:"
	@echo "  make prod         Start production server"
	@echo "  make prod-docker  Start production server in Docker"
	@echo ""
	@echo "Utility Commands:"
	@echo "  make install      Install dependencies"
	@echo "  make test         Run tests"
	@echo "  make clean        Clean up temporary files"
	@echo "  make setup-db     Set up database and seed data"
	@echo ""

# Development server
dev:
	@echo "Starting development server..."
	@python run_dev.py

# Development server in Docker
dev-docker:
	@echo "Starting development server in Docker..."
	@docker-compose up --build backend

# Production server
prod:
	@echo "Starting production server..."
	@python run_prod.py

# Production server in Docker
prod-docker:
	@echo "Starting production server in Docker..."
	@docker-compose -f docker-compose.prod.yml up --build backend

# Stop all servers
stop:
	@echo "Stopping all servers..."
	@pkill -f "python.*run_dev.py" || true
	@pkill -f "python.*run_prod.py" || true
	@docker-compose down || true
	@docker-compose -f docker-compose.prod.yml down || true

# Show logs
logs:
	@echo "Showing server logs..."
	@tail -f logs/*.log 2>/dev/null || echo "No log files found"

# Install dependencies
install:
	@echo "Installing dependencies..."
	@pip install -r requirements.txt
	@python -m prisma generate

# Run tests
test:
	@echo "Running tests..."
	@python -m pytest tests/ -v

# Clean up
clean:
	@echo "Cleaning up..."
	@find . -type f -name "*.pyc" -delete
	@find . -type d -name "__pycache__" -delete
	@rm -rf logs/*.log
	@rm -rf .pytest_cache
	@rm -rf .coverage

# Set up database
setup-db:
	@echo "Setting up database..."
	@python scripts/setup_database.py

# Full development setup
setup: install setup-db
	@echo "Development setup complete!"
	@echo "Run 'make dev' to start the development server"

# Production setup
setup-prod: install
	@echo "Production setup complete!"
	@echo "Run 'make prod' to start the production server"

# Production deployment
deploy-prod:
	@echo "Deploying to production..."
	@docker-compose -f docker-compose.prod.yml --profile migration up migration
	@docker-compose -f docker-compose.prod.yml --profile migration up workspace-migration
	@docker-compose -f docker-compose.prod.yml up -d
	@echo "Production deployment completed!"

# Production with workspace migration
migrate-workspace:
	@echo "Migrating users to workspace 1..."
	@docker-compose -f docker-compose.prod.yml --profile migration up workspace-migration

# Production setup
setup-prod-full: install
	@echo "Setting up production environment..."
	@docker-compose -f docker-compose.prod.yml --profile migration up migration
	@docker-compose -f docker-compose.prod.yml --profile migration up workspace-migration
	@echo "Production setup complete!"