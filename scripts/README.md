# Scripts Directory

This directory contains utility scripts for database management and testing.

## 📁 Scripts Overview

### **Core Database Scripts**

#### `setup_database.py` - **Main Database Setup**
- **Purpose**: Complete database initialization for development
- **Usage**: `python scripts/setup_database.py`
- **What it does**:
  - Generates Prisma client
  - Pushes database schema
  - Seeds initial data
- **When to use**: First-time setup, development environment

#### `seed_database.py` - **Database Seeding**
- **Purpose**: Populates database with default data
- **Usage**: `python scripts/seed_database.py`
- **What it does**:
  - Creates workspace "1" if needed
  - Creates system user
  - Creates default "general" channel
  - Adds welcome message
- **When to use**: After migrations, data reset

#### `create_workspace_1_and_merge_users.py` - **Production Workspace Management**
- **Purpose**: Production workspace consolidation and user management
- **Usage**: `python scripts/create_workspace_1_and_merge_users.py`
- **What it does**:
  - Creates workspace "1" if needed
  - Merges all users into workspace "1"
  - Creates default channels
  - Cleans up duplicate workspaces
  - Updates member counts
- **When to use**: Production deployments, workspace migrations

### **Testing Scripts**

#### `test_websocket.py` - **WebSocket Testing**
- **Purpose**: Test WebSocket connections and messaging
- **Usage**: `python scripts/test_websocket.py`
- **What it does**:
  - Connects to WebSocket endpoint
  - Tests channel joining
  - Tests message sending/receiving
- **When to use**: Development testing, debugging WebSocket issues

## 🚀 Quick Start

### Development Setup
```bash
# 1. Set up environment
cp .env.example .env

# 2. Start database setup
python scripts/setup_database.py

# 3. Start development server
python run_dev.py
```

### Production Deployment
```bash
# 1. Run migrations
docker compose run --rm migration

# 2. Run workspace setup
docker compose run --rm workspace-migration

# 3. Start production services
docker compose -f docker-compose.prod.yml up
```

## 🔧 Environment Variables

All scripts use environment variables from `.env`:
- `DATABASE_URL` - Database connection string
- `SECRET_KEY` - Application secret key
- Other variables as defined in `.env.example`

## 📝 Notes

- Scripts are designed to be **idempotent** - safe to run multiple times
- All scripts include proper error handling and logging
- Scripts automatically create required users and workspaces
- Database connections are properly managed with cleanup
