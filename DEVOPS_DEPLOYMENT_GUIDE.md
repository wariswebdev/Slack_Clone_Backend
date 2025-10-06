# 🚀 Slack Clone - DevOps Deployment Guide

## 📋 **Prerequisites**

- Docker & Docker Compose installed
- Git access to the repository
- Production environment variables configured
- Domain names and SSL certificates ready

---

## 🏗️ **Environment Setup**

### **1. Environment Files Structure**

```
Slack_Clone_BE/
├── .env.development     # Development environment
├── .env.production     # Production environment
├── docker-compose.dev.yml
├── docker-compose.prod.yml
└── nginx.prod.conf
```

### **2. Required Environment Variables**

#### **Backend (.env.production)**
```bash
# Database
DATABASE_URL=postgresql://user:password@postgres:5432/slack_clone
POSTGRES_DB=slack_clone
POSTGRES_USER=slack_user
POSTGRES_PASSWORD=secure_password_here
POSTGRES_PORT=5432

# Redis
REDIS_URL=redis://redis:6379
REDIS_PASSWORD=secure_redis_password
REDIS_PORT=6379

# Clerk Authentication
CLERK_SECRET_KEY=sk_live_your_production_secret_key
CLERK_PUBLISHABLE_KEY=pk_live_your_production_publishable_key
CLERK_JWKS_URL=https://your-clerk-instance.clerk.accounts.dev/.well-known/jwks.json
CLERK_WEBHOOK_SECRET=your_webhook_secret

# Security
SECRET_KEY=your_32_character_secret_key_here
ACCESS_TOKEN_EXPIRE_MINUTES=30

# CORS & URLs
ALLOWED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
FRONTEND_URL=https://yourdomain.com
BACKEND_URL=https://api.yourdomain.com

# WebSocket
WEBSOCKET_URL=wss://api.yourdomain.com
WEBSOCKET_HEARTBEAT_INTERVAL=30
WEBSOCKET_TIMEOUT=300

# Production Settings
ENVIRONMENT=production
DEBUG=false
LOG_LEVEL=ERROR

# AWS S3 (Optional)
AWS_ACCESS_KEY_ID=your_aws_access_key
AWS_SECRET_ACCESS_KEY=your_aws_secret_key
AWS_REGION=us-east-1
S3_BUCKET_NAME=your-s3-bucket

# Container Names
POSTGRES_CONTAINER_NAME=slack_postgres_prod
REDIS_CONTAINER_NAME=slack_redis_prod
BACKEND_CONTAINER_NAME=slack_backend_prod
NGINX_CONTAINER_NAME=slack_nginx_prod
MIGRATION_CONTAINER_NAME=slack_migration_prod
SEED_CONTAINER_NAME=slack_seed_prod

# Ports (Host:Container)
BACKEND_PORT=8000
BACKEND_CONTAINER_PORT=8000
POSTGRES_PORT=5432
POSTGRES_CONTAINER_PORT=5432
REDIS_PORT=6379
REDIS_CONTAINER_PORT=6379
NGINX_HTTP_PORT=80
NGINX_HTTP_CONTAINER_PORT=80
NGINX_HTTPS_PORT=443
NGINX_HTTPS_CONTAINER_PORT=443
```

#### **Frontend (.env.production)**
```bash
# API Configuration
VITE_API_BASE_URL=https://api.yourdomain.com
VITE_WEBSOCKET_URL=wss://api.yourdomain.com/ws

# Clerk Authentication
VITE_CLERK_PUBLISHABLE_KEY=pk_live_your_production_publishable_key

# Logging
VITE_LOG_LEVEL=error
VITE_ENABLE_DEBUG_LOGGING=false
VITE_NODE_ENV=production
```

---

## 🐳 **Docker Compose Commands**

### **Development Environment**

```bash
# Start development environment
docker compose --env-file .env.development -f docker-compose.dev.yml up -d

# View logs
docker compose --env-file .env.development -f docker-compose.dev.yml logs -f

# Stop development environment
docker compose --env-file .env.development -f docker-compose.dev.yml down

# Restart specific service
docker compose --env-file .env.development -f docker-compose.dev.yml restart backend
```

### **Production Environment**

```bash
# Start production environment
# 1) Build backend image
docker compose --env-file .env.production -f docker-compose.prod.yml build backend

# 2) Start infra
docker compose --env-file .env.production -f docker-compose.prod.yml up -d postgres redis

# 3) Generate Prisma client (one-time per image; needs root because of site-packages)
docker compose --env-file .env.production -f docker-compose.prod.yml run --rm --user root backend \
  python -m prisma generate

# 4) Apply schema + seed/migrations
docker compose --env-file .env.production -f docker-compose.prod.yml run --rm --user root backend \
  python scripts/setup_database.py

# 5) Start the app
docker compose --env-file .env.production -f docker-compose.prod.yml up -d backend

# View logs
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f

# Stop production environment
docker compose --env-file .env.production -f docker-compose.prod.yml down

# Restart specific service
docker compose --env-file .env.production -f docker-compose.prod.yml restart backend

# Restart all services
docker compose --env-file .env.production -f docker-compose.prod.yml restart
```

---

## 🔄 **Deployment Workflows**

### **1. Initial Production Deployment**

```bash
# 1. Clone repository
git clone <repository-url>
cd Slack_Clone_BE

# 2. Create production environment file
cp .env.example .env.production
# Edit .env.production with production values

# 3. Build and start services
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build

# 4. Check service status
docker compose --env-file .env.production -f docker-compose.prod.yml ps

# 5. View logs
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f
```

### **2. Code Update Deployment**

```bash
# 1. Pull latest changes
git pull origin main

# 2. Rebuild and restart backend
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build backend

# 3. Restart nginx if needed
docker compose --env-file .env.production -f docker-compose.prod.yml restart nginx
```

### **3. Database Migration**

```bash
# Run database migrations
docker compose --env-file .env.production -f docker-compose.prod.yml run --rm migration

# Seed database (if needed)
docker compose --env-file .env.production -f docker-compose.prod.yml run --rm seed
```

### **4. Emergency Restart**

```bash
# Restart all services
docker compose --env-file .env.production -f docker-compose.prod.yml restart

# Restart specific service
docker compose --env-file .env.production -f docker-compose.prod.yml restart backend

# Force recreate (if needed)
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --force-recreate backend
```

---

## 🔍 **Health Checks & Monitoring**

### **Service Health Checks**

```bash
# Check all services
docker compose --env-file .env.production -f docker-compose.prod.yml ps

# Check specific service health
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend curl -f http://localhost:8000/health

# Check database connection
docker compose --env-file .env.production -f docker-compose.prod.yml exec postgres pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}

# Check Redis connection
docker compose --env-file .env.production -f docker-compose.prod.yml exec redis redis-cli ping
```

### **Log Monitoring**

```bash
# View all logs
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f

# View specific service logs
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f backend
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f nginx

# View logs with timestamps
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f -t
```

---

## 🛠️ **Troubleshooting Commands**

### **Container Issues**

```bash
# Check container status
docker ps -a

# View container logs
docker logs <container_name>

# Execute commands in container
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend bash
docker compose --env-file .env.production -f docker-compose.prod.yml exec postgres psql -U ${POSTGRES_USER} -d ${POSTGRES_DB}

# Restart specific container
docker restart <container_name>
```

### **Database Issues**

```bash
# Connect to database
docker compose --env-file .env.production -f docker-compose.prod.yml exec postgres psql -U ${POSTGRES_USER} -d ${POSTGRES_DB}

# Check database size
docker compose --env-file .env.production -f docker-compose.prod.yml exec postgres psql -U ${POSTGRES_USER} -d ${POSTGRES_DB} -c "SELECT pg_size_pretty(pg_database_size('${POSTGRES_DB}'));"

# Backup database
docker compose --env-file .env.production -f docker-compose.prod.yml exec postgres pg_dump -U ${POSTGRES_USER} ${POSTGRES_DB} > backup.sql
```

### **Network Issues**

```bash
# Check network connectivity
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend ping postgres
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend ping redis

# Check port accessibility
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend curl -f http://postgres:5432
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend curl -f http://redis:6379
```

---

## 🔐 **Security Checklist**

### **Environment Variables**
- [ ] All secrets in environment variables (no hardcoded values)
- [ ] Production Clerk keys (not test keys)
- [ ] Strong database passwords
- [ ] Secure Redis passwords
- [ ] Proper CORS origins (no wildcards in production)

### **Container Security**
- [ ] Non-root user in production containers
- [ ] No development volume mounts in production
- [ ] Proper network isolation
- [ ] Health checks configured

### **SSL/TLS**
- [ ] SSL certificates configured
- [ ] HTTPS redirects enabled
- [ ] Secure headers in nginx

---

## 📊 **Performance Monitoring**

### **Resource Usage**

```bash
# Check container resource usage
docker stats

# Check specific service resources
docker stats <container_name>

# Monitor disk usage
docker system df
```

### **Application Metrics**

```bash
# Check API health
curl -f https://api.yourdomain.com/health

# Check WebSocket health
curl -f https://api.yourdomain.com/health/websocket

# Test authentication
curl -H "Authorization: Bearer <token>" https://api.yourdomain.com/api/v1/users/me
```

---

## 🚨 **Emergency Procedures**

### **Service Down**

```bash
# Quick restart
docker compose --env-file .env.production -f docker-compose.prod.yml restart

# Check logs for errors
docker compose --env-file .env.production -f docker-compose.prod.yml logs --tail=100

# Force recreate if needed
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --force-recreate
```

### **Database Issues**

```bash
# Restart database
docker compose --env-file .env.production -f docker-compose.prod.yml restart postgres

# Check database logs
docker compose --env-file .env.production -f docker-compose.prod.yml logs postgres

# Restore from backup if needed
docker compose --env-file .env.production -f docker-compose.prod.yml exec postgres psql -U ${POSTGRES_USER} -d ${POSTGRES_DB} < backup.sql
```

### **Complete System Restart**

```bash
# Stop all services
docker compose --env-file .env.production -f docker-compose.prod.yml down

# Remove volumes (CAUTION: This will delete data)
docker compose --env-file .env.production -f docker-compose.prod.yml down -v

# Start fresh
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

---

## 📝 **Quick Reference Commands**

```bash
# Start production
docker compose --env-file .env.production -f docker-compose.prod.yml up -d

# Stop production
docker compose --env-file .env.production -f docker-compose.prod.yml down

# Restart backend
docker compose --env-file .env.production -f docker-compose.prod.yml restart backend

# View logs
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f

# Check status
docker compose --env-file .env.production -f docker-compose.prod.yml ps

# Update and restart
git pull && docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build backend
```

---

## 🎯 **Production Checklist**

- [ ] Environment variables configured
- [ ] SSL certificates installed
- [ ] Domain names pointing to server
- [ ] Database backups scheduled
- [ ] Monitoring setup
- [ ] Log rotation configured
- [ ] Security headers enabled
- [ ] Rate limiting configured
- [ ] Health checks working
- [ ] All services running
- [ ] No development code in production
- [ ] Proper error handling
- [ ] CORS configured correctly
- [ ] Authentication working
- [ ] WebSocket connections working

---

**📞 Support**: Contact the development team for any deployment issues or questions.
