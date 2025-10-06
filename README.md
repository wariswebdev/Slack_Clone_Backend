# Slack Clone Backend

A production-ready FastAPI backend for a Slack clone with full role-based access control, real-time chat, and ticket management system.

## 🚀 Features

### 🔐 Authentication & Authorization
- JWT-based authentication with access and refresh tokens
- Role-based access control (SUPER_ADMIN, ADMIN, EMPLOYEE)
- Password hashing with bcrypt
- Secure token rotation and revocation
- 2FA support (configurable for testing)

### 💬 Real-time Chat System
- WebSocket support for real-time messaging
- Redis Pub/Sub for horizontal scaling
- Message threads and reactions
- File attachments support
- User presence tracking (online/idle/offline)
- Typing indicators

### 🎫 Ticket Management
- Complete ticket lifecycle management
- Status tracking (PENDING → IN_PROGRESS → SUBMITTED → APPROVED/REJECTED)
- Role-based ticket operations
- Admin approval/rejection workflow
- Ticket comments and attachments
- Audit trail and history

### 🏢 Workspace & Channel Management
- Multi-workspace support
- Public and private channels
- Channel membership management
- Workspace-based access control
- Channel permissions and settings

### 🛡️ Production Ready
- Comprehensive test suite with pytest
- Docker containerization
- CI/CD pipeline with GitHub Actions
- Structured logging with structlog
- Rate limiting and CORS protection
- Database migrations with Alembic
- Security best practices
- Prometheus metrics
- Health checks

## 🏗️ Tech Stack

- **Framework**: FastAPI 0.104+
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Cache**: Redis for pub/sub and caching
- **Authentication**: JWT with python-jose
- **Password Hashing**: bcrypt via passlib
- **Migrations**: Alembic
- **Testing**: pytest with coverage
- **Containerization**: Docker & Docker Compose
- **CI/CD**: GitHub Actions
- **Monitoring**: Prometheus metrics
- **WebSocket**: Native FastAPI WebSocket support

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- Docker & Docker Compose (optional)

### Local Development

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd slack-backend
   ```

2. **Create virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**
   ```bash
   cp env.example .env
   # Edit .env with your configuration
   ```

5. **Set up database**
   ```bash
   # Start PostgreSQL and Redis services
   # Create database: slack_db
   
   # Run migrations
   alembic upgrade head
   ```

6. **Seed database with sample data**
   ```bash
   python scripts/seed_database.py
   ```

7. **Run the application**
   ```bash
   uvicorn app.main:app --reload
   ```

### Docker Development

1. **Start all services**
   ```bash
   docker-compose up -d
   ```

2. **Run migrations**
   ```bash
   docker-compose --profile migration up migration
   ```

3. **Seed database**
   ```bash
   docker-compose --profile seed up seed
   ```

4. **Access the application**
   - API: http://localhost:8000
   - API Docs: http://localhost:8000/docs
   - Health Check: http://localhost:8000/health

### Using Makefile

```bash
# Complete development setup
make setup

# Start development server
make dev

# Run tests
make test

# Run linting
make lint

# Format code
make format

# Database operations
make migrate
make seed
make db-reset

# Docker operations
make docker-up
make docker-down
make docker-logs
```

## 📚 API Documentation

### Authentication Endpoints
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login user
- `POST /api/v1/auth/refresh` - Refresh access token
- `GET /api/v1/auth/me` - Get current user info
- `POST /api/v1/auth/logout` - Logout user
- `POST /api/v1/auth/change-password` - Change password

### User Management
- `GET /api/v1/users/` - List users (admin only)
- `GET /api/v1/users/{id}` - Get user by ID
- `PUT /api/v1/users/{id}` - Update user
- `PATCH /api/v1/users/{id}/role` - Update user role (super admin only)
- `PATCH /api/v1/users/{id}/activate` - Activate user (admin only)

### Workspace Management
- `GET /api/v1/workspaces/` - List user's workspaces
- `POST /api/v1/workspaces/` - Create workspace
- `GET /api/v1/workspaces/{id}` - Get workspace by ID
- `PUT /api/v1/workspaces/{id}` - Update workspace
- `DELETE /api/v1/workspaces/{id}` - Delete workspace

### Channel Management
- `GET /api/v1/channels/` - List channels in workspace
- `POST /api/v1/channels/` - Create channel
- `GET /api/v1/channels/{id}` - Get channel by ID
- `PUT /api/v1/channels/{id}` - Update channel
- `DELETE /api/v1/channels/{id}` - Delete channel
- `POST /api/v1/channels/{id}/join` - Join channel
- `POST /api/v1/channels/{id}/leave` - Leave channel

### Message Management
- `GET /api/v1/messages/` - Get messages with pagination
- `POST /api/v1/messages/` - Create message
- `GET /api/v1/messages/{id}` - Get message by ID
- `PUT /api/v1/messages/{id}` - Update message
- `DELETE /api/v1/messages/{id}` - Delete message
- `POST /api/v1/messages/{id}/reactions` - Add reaction
- `DELETE /api/v1/messages/{id}/reactions/{emoji}` - Remove reaction

### Ticket Management
- `GET /api/v1/tickets/` - List tickets with filtering
- `POST /api/v1/tickets/` - Create ticket (admin only)
- `GET /api/v1/tickets/{id}` - Get ticket by ID
- `PUT /api/v1/tickets/{id}` - Update ticket (admin only)
- `PATCH /api/v1/tickets/{id}/acknowledge` - Acknowledge ticket
- `PATCH /api/v1/tickets/{id}/submit` - Submit ticket
- `PATCH /api/v1/tickets/{id}/approve` - Approve ticket (admin only)
- `PATCH /api/v1/tickets/{id}/reject` - Reject ticket (admin only)

### WebSocket
- `WS /ws/{channel_id}` - Real-time chat connection

## 🔐 Role-Based Access Control

### SUPER_ADMIN
- Full system access
- Can promote/demote admins
- Cannot be deleted or demoted
- Seeded during database migration

### ADMIN
- Manage tickets (create, approve, reject)
- Manage users (activate/deactivate)
- Access to all workspace data
- Cannot promote to super admin

### EMPLOYEE
- Default role for new users
- Can acknowledge and submit assigned tickets
- Access to assigned workspaces and channels
- Can send messages and reactions

## 🧪 Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_auth.py

# Run with verbose output
pytest -v

# Run tests in watch mode
pytest-watch
```

### Test Coverage
- Unit tests for all API endpoints
- Integration tests for database operations
- WebSocket connection tests
- Authentication and authorization tests
- Rate limiting tests
- Security tests

## 📊 Database Migrations

```bash
# Create new migration
alembic revision --autogenerate -m "Description of changes"

# Apply migrations
alembic upgrade head

# Rollback migration
alembic downgrade -1

# View migration history
alembic history
```

## 🔧 Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | Required |
| `REDIS_URL` | Redis connection string | Required |
| `SECRET_KEY` | JWT secret key | Required |
| `ALGORITHM` | JWT algorithm | HS256 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token expiry | 30 |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token expiry | 7 |
| `ENVIRONMENT` | Environment (development/production) | development |
| `DEBUG` | Debug mode | false |
| `ALLOWED_ORIGINS` | CORS allowed origins | http://localhost:3000 |
| `RATE_LIMIT_PER_MINUTE` | Rate limit per minute | 60 |
| `MAX_LOGIN_ATTEMPTS` | Max login attempts before lockout | 5 |
| `ACCOUNT_LOCKOUT_DURATION_MINUTES` | Account lockout duration | 15 |
| `PASSWORD_MIN_LENGTH` | Minimum password length | 8 |
| `MAX_FILE_SIZE_MB` | Maximum file upload size | 10 |
| `WEBSOCKET_HEARTBEAT_INTERVAL` | WebSocket heartbeat interval | 30 |
| `WEBSOCKET_TIMEOUT` | WebSocket timeout | 60 |
| `PROMETHEUS_ENABLED` | Enable Prometheus metrics | true |
| `TWO_FA_ENABLED` | Enable 2FA (for testing) | false |

## 🚀 Production Deployment

### Docker

```bash
# Build production image
docker build -t slack-backend:latest .

# Run with environment variables
docker run -p 8000:8000 \
  -e DATABASE_URL=postgresql://user:pass@host:5432/db \
  -e REDIS_URL=redis://host:6379/0 \
  -e SECRET_KEY=your-secret-key \
  slack-backend:latest
```

### Kubernetes

```bash
# Deploy to Kubernetes
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/ingress.yaml

# Check deployment status
kubectl get pods -n slack
kubectl get services -n slack
```

### Environment Setup

1. **Set up production environment variables**
2. **Use production database and Redis instances**
3. **Configure reverse proxy (nginx)**
4. **Set up SSL certificates**
5. **Configure monitoring and logging**
6. **Set up backup strategies**

## 📈 Monitoring & Observability

### Health Checks
- `GET /health` - Application health status
- `GET /metrics` - Prometheus metrics

### Logging
- Structured JSON logging
- Request/response logging
- Error tracking
- Audit logging for security events

### Metrics
- HTTP request metrics
- WebSocket connection metrics
- Database connection metrics
- Redis connection metrics
- Custom business metrics

## 🔒 Security Features

- JWT authentication with refresh token rotation
- Password strength validation
- Rate limiting (per-IP and per-user)
- CORS protection
- Input validation and sanitization
- SQL injection protection
- XSS protection
- Account lockout after failed attempts
- Audit logging for security events
- HTTPS enforcement in production

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Ensure all tests pass
6. Run linting and formatting
7. Submit a pull request

### Development Guidelines

- Follow PEP 8 style guide
- Write comprehensive tests
- Update documentation
- Use type hints
- Follow security best practices

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

For support and questions:
1. Check the API documentation at `/docs`
2. Review the integration guide in `integration.md`
3. Check the test cases for usage examples
4. Open an issue in the GitHub repository

## 🎯 Roadmap

- [ ] File upload with S3 integration
- [ ] Advanced search functionality
- [ ] Message encryption
- [ ] Video/audio calls
- [ ] Mobile app support
- [ ] Advanced analytics
- [ ] Multi-language support
- [ ] Plugin system

---

**Built with ❤️ by Abdullah007**