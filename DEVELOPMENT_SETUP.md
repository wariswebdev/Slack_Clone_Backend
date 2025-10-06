# Development Environment Setup

## Required Environment Variables

Create a `.env.local` file in the backend root with the following variables:

```env
# Database Configuration
DATABASE_URL=postgresql://slack_user:slack_password@localhost:5432/slack_db
POSTGRES_USER=slack_user
POSTGRES_PASSWORD=slack_password
POSTGRES_DB=slack_db

# Clerk Authentication (Get these from your Clerk dashboard)
CLERK_SECRET_KEY=sk_test_your_actual_clerk_secret_key_here
CLERK_PUBLISHABLE_KEY=pk_test_your_actual_clerk_publishable_key_here
CLERK_JWKS_URL=https://your-actual-clerk-instance.clerk.accounts.dev/.well-known/jwks.json

# JWT Secret (Generate a secure random string)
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

# AWS S3 (Optional - for file uploads)
AWS_ACCESS_KEY_ID=your_aws_access_key_id_here
AWS_SECRET_ACCESS_KEY=your_aws_secret_access_key_here
AWS_REGION=us-east-1
S3_BUCKET_NAME=your-s3-bucket-name
```

## Security Notes

1. **Never commit `.env.local` to version control**
2. **Generate a secure JWT secret**: Use a tool like `openssl rand -base64 32`
3. **Use environment-specific Clerk keys**: Different keys for dev/staging/prod
4. **Rotate secrets regularly** in production

## Quick Start

1. Copy `env.example` to `.env.local`
2. Fill in your actual Clerk credentials
3. Generate a secure SECRET_KEY
4. Run `docker-compose up` to start development environment
