# WebSocket Configuration Guide

This guide explains how to configure WebSocket connections for both development and production environments.

## Overview

The Slack Clone Backend now supports both HTTP/WS and HTTPS/WSS WebSocket connections with automatic protocol detection and proper CORS handling.

## Environment Variables

### Required Variables

All the following variables are now **required** and must be set in your `.env` file:

```env
# WebSocket Configuration
WEBSOCKET_URL=ws://localhost:8000  # Development
# For production: wss://yourdomain.com

# CORS Configuration
ALLOWED_ORIGINS=http://localhost:5173,http://localhost:3000,https://yourdomain.com
ALLOWED_HOSTS=localhost,127.0.0.1,*.localhost,yourdomain.com

# Clerk Authentication
CLERK_JWKS_URL=https://your-clerk-instance.clerk.accounts.dev/.well-known/jwks.json

# Other required variables
DATABASE_URL=postgresql://username:password@localhost:5432/database_name
REDIS_URL=redis://username:password@hostname:port/database
FRONTEND_URL=http://localhost:5173
BACKEND_URL=http://localhost:8000
```

### Optional SSL Variables (for production)

```env
# SSL Configuration (for HTTPS/WSS in production)
SSL_KEYFILE=/path/to/private.key
SSL_CERTFILE=/path/to/certificate.crt
SSL_CA_CERTS=/path/to/ca_bundle.crt
```

## Development Setup

### 1. Copy Environment File

```bash
cp .env.example .env
```

### 2. Update Environment Variables

Edit `.env` with your actual values:

```env
# Update these with your actual values
CLERK_SECRET_KEY=sk_test_your_actual_key_here
CLERK_PUBLISHABLE_KEY=pk_test_your_actual_key_here
CLERK_JWKS_URL=https://your-actual-clerk-instance.clerk.accounts.dev/.well-known/jwks.json
DATABASE_URL=postgresql://your_user:your_password@localhost:5432/your_database
REDIS_URL=redis://localhost:6379
```

### 3. Start Development Server

```bash
python app/main.py
# or
python start_production.py  # Uses environment-based configuration
```

## Production Setup

### 1. Environment Configuration

For production, set these environment variables:

```env
ENVIRONMENT=production
DEBUG=False
WEBSOCKET_URL=wss://yourdomain.com
ALLOWED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
FRONTEND_URL=https://yourdomain.com
BACKEND_URL=https://yourdomain.com
```

### 2. SSL Certificate Setup

#### Option A: Using SSL Files

```env
SSL_KEYFILE=/path/to/private.key
SSL_CERTFILE=/path/to/certificate.crt
SSL_CA_CERTS=/path/to/ca_bundle.crt
```

#### Option B: Using Reverse Proxy (Recommended)

Use Nginx or another reverse proxy to handle SSL termination:

```nginx
# nginx.conf
server {
    listen 443 ssl;
    server_name yourdomain.com;
    
    ssl_certificate /path/to/certificate.crt;
    ssl_certificate_key /path/to/private.key;
    
    location / {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### 3. Start Production Server

```bash
python start_production.py
```

## WebSocket Health Checks

### General Health Check

```bash
curl http://localhost:8000/health
```

Response includes WebSocket information:

```json
{
  "status": "healthy",
  "database": "connected",
  "websocket": {
    "url": "ws://localhost:8000",
    "secure": false,
    "protocol": "ws"
  },
  "version": "2.0.0",
  "auth": "clerk"
}
```

### WebSocket-Specific Health Check

```bash
curl http://localhost:8000/health/websocket
```

Response includes detailed WebSocket configuration:

```json
{
  "websocket_url": "ws://localhost:8000",
  "secure": false,
  "protocol": "ws",
  "cors_origins": ["http://localhost:5173", "http://localhost:3000"],
  "production_mode": false
}
```

## Frontend Integration

The frontend WebSocket utility (`websocket-utils.ts`) automatically handles protocol detection:

```typescript
// Automatically detects protocol based on current page
const isHttps = window.location.protocol === "https:" || url.startsWith('https://');
const wsProtocol = (isHttps || !isLocalhost) ? "wss:" : "ws:";
```

### Environment Variables for Frontend

Make sure your frontend has the correct WebSocket URL:

```env
# Frontend .env
VITE_WEBSOCKET_URL=ws://localhost:8000  # Development
# For production: wss://yourdomain.com
```

## Troubleshooting

### Common Issues

1. **WebSocket Connection Failed**
   - Check that `WEBSOCKET_URL` is correctly set
   - Verify CORS origins include your frontend URL
   - Ensure the backend is running on the correct port

2. **SSL/TLS Issues in Production**
   - Verify SSL certificates are valid and accessible
   - Check that `WEBSOCKET_URL` uses `wss://` for production
   - Ensure reverse proxy is configured correctly

3. **CORS Issues**
   - Verify `ALLOWED_ORIGINS` includes your frontend URL
   - Check that `ALLOWED_HOSTS` includes your domain
   - Ensure credentials are enabled for authenticated WebSocket connections

### Debug Mode

Enable debug logging by setting:

```env
LOG_LEVEL=DEBUG
DEBUG=True
```

This will provide detailed WebSocket connection logs.

## Security Considerations

1. **Always use HTTPS/WSS in production**
2. **Validate CORS origins carefully**
3. **Use proper SSL certificates**
4. **Implement rate limiting for WebSocket connections**
5. **Monitor WebSocket connections for abuse**

## Migration from Hardcoded Values

If you're upgrading from a version with hardcoded values:

1. **Update your `.env` file** with all required variables
2. **Remove any hardcoded values** from your configuration
3. **Test WebSocket connections** in both development and production
4. **Update your deployment scripts** to use the new environment variables

## Support

For issues or questions about WebSocket configuration, check:

1. Server logs for WebSocket connection errors
2. Browser developer tools for WebSocket connection issues
3. Health check endpoints for configuration validation
4. CORS settings for cross-origin issues
