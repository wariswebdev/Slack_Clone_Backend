# Security Setup Guide

## 🚨 CRITICAL: Fix Hardcoded Secrets

The following security issues have been identified and fixed:

### 1. **Hardcoded Clerk JWKS URL** ✅ FIXED
- **File**: `app/core/clerk_auth.py`
- **Issue**: Hardcoded Clerk instance URL
- **Fix**: Now uses `CLERK_JWKS_URL` environment variable

### 2. **Hardcoded Database Credentials** ✅ FIXED
- **File**: `docker-compose.yml`
- **Issue**: Hardcoded PostgreSQL credentials
- **Fix**: Use `docker-compose.secure.yml` with environment variables

### 3. **Hardcoded JWT Secret** ✅ FIXED
- **File**: `docker-compose.yml`
- **Issue**: Placeholder JWT secret
- **Fix**: Use `SECRET_KEY` environment variable

## 🔧 Required Environment Variables

Create a `.env.local` file in the backend root:

```env
# Database Configuration
DATABASE_URL=postgresql://slack_user:your_secure_password@localhost:5432/slack_db
POSTGRES_USER=slack_user
POSTGRES_PASSWORD=your_secure_password_here
POSTGRES_DB=slack_db

# Clerk Authentication (Get from https://dashboard.clerk.com)
CLERK_SECRET_KEY=sk_test_your_actual_clerk_secret_key_here
CLERK_PUBLISHABLE_KEY=pk_test_your_actual_clerk_publishable_key_here
CLERK_JWKS_URL=https://your-actual-clerk-instance.clerk.accounts.dev/.well-known/jwks.json

# JWT Secret (Generate with: openssl rand -base64 32)
SECRET_KEY=your-super-secure-jwt-secret-key-minimum-32-characters-long

# Redis
REDIS_URL=redis://localhost:6379/0

# Application
DEBUG=True
ENVIRONMENT=development
LOG_LEVEL=INFO

# CORS Configuration
ALLOWED_ORIGINS=http://localhost:5173,http://localhost:3000,http://localhost:8080
FRONTEND_URL=http://localhost:5173
BACKEND_URL=http://localhost:3001
ALLOWED_HOSTS=localhost,127.0.0.1,*.localhost,dev-slack-api.vertexaitec.com,dev-slack.vertexaitec.com

# AWS S3 (Optional - for file uploads)
AWS_ACCESS_KEY_ID=your_aws_access_key_id_here
AWS_SECRET_ACCESS_KEY=your_aws_secret_access_key_here
AWS_REGION=us-east-1
S3_BUCKET_NAME=your-s3-bucket-name
```

## 🚀 Quick Start (Secure)

1. **Copy environment template**:
   ```bash
   cp env.example .env.local
   ```

2. **Generate secure secrets**:
   ```bash
   # Generate JWT secret
   openssl rand -base64 32
   
   # Get Clerk credentials from https://dashboard.clerk.com
   ```

3. **Use secure Docker Compose**:
   ```bash
   # Instead of: docker-compose up
   docker-compose -f docker-compose.secure.yml up
   ```

## 🔐 Security Best Practices

1. **Never commit `.env.local`** to version control
2. **Use different secrets** for dev/staging/production
3. **Rotate secrets regularly** in production
4. **Use environment-specific Clerk instances**
5. **Generate strong passwords** (minimum 32 characters for JWT)

## 📁 Files Created/Updated

- ✅ `app/core/clerk_auth.py` - Fixed hardcoded JWKS URL
- ✅ `docker-compose.secure.yml` - Secure version with env vars
- ✅ `nginx.prod.conf` - Production nginx config with SSL
- ✅ `src/lib/websocket-utils.ts` - WebSocket utility functions
- ✅ `env.example` - Updated with all required variables
- ✅ `SECURITY_SETUP.md` - This guide

## ⚠️ Migration from Insecure Setup

If you're currently using the insecure `docker-compose.yml`:

1. **Stop current containers**:
   ```bash
   docker-compose down
   ```

2. **Create `.env.local`** with your actual secrets

3. **Use secure compose file**:
   ```bash
   docker-compose -f docker-compose.secure.yml up
   ```

## 🧪 Testing

Test your setup:
```bash
# Check environment variables are loaded
docker-compose -f docker-compose.secure.yml config

# Start services
docker-compose -f docker-compose.secure.yml up -d

# Check logs
docker-compose -f docker-compose.secure.yml logs backend
```

## 🆘 Troubleshooting

**Issue**: "CLERK_SECRET_KEY environment variable is required"
**Solution**: Add `CLERK_SECRET_KEY` to your `.env.local` file

**Issue**: "Database connection failed"
**Solution**: Check `POSTGRES_PASSWORD` in `.env.local` matches your database

**Issue**: "JWT token invalid"
**Solution**: Ensure `SECRET_KEY` is properly set and consistent across services
