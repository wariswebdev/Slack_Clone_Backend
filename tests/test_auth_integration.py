"""Integration tests for Clerk authentication."""

import pytest
import asyncio
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
import json

from app.main import app
from app.core.clerk_auth import clerk_auth


class TestClerkAuthIntegration:
    """Test Clerk authentication integration."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)
    
    @pytest.fixture
    def mock_clerk_payload(self):
        """Mock Clerk JWT payload."""
        return {
            "sub": "user_2abc123def456",
            "email": "test@example.com",
            "given_name": "Test",
            "family_name": "User",
            "preferred_username": "testuser",
            "picture": "https://example.com/avatar.jpg",
            "aud": "pk_test_dml0YWwtZ2hvc3QtMTguY2xlcmsuYWNjb3VudHMuZGV2JA",
            "iss": "https://api.clerk.com",
            "exp": 9999999999,
            "iat": 1000000000
        }
    
    @pytest.fixture
    def mock_user_data(self):
        """Mock user data from database."""
        return {
            "id": "user_db_123",
            "clerkId": "user_2abc123def456",
            "email": "test@example.com",
            "username": "testuser",
            "fullName": "Test User",
            "avatarUrl": "https://example.com/avatar.jpg",
            "bio": None,
            "phone": None,
            "timezone": "UTC",
            "status": "online",
            "lastSeen": None,
            "lastLogin": None,
            "createdAt": "2024-01-01T00:00:00Z",
            "updatedAt": "2024-01-01T00:00:00Z"
        }
    
    @pytest.mark.asyncio
    async def test_verify_token_success(self, mock_clerk_payload):
        """Test successful token verification."""
        with patch.object(clerk_auth.jwks_client, 'get_signing_key_from_jwt') as mock_get_key:
            with patch('jose.jwt.decode') as mock_decode:
                mock_get_key.return_value = type('Key', (), {'key': 'mock_key'})()
                mock_decode.return_value = mock_clerk_payload
                
                result = await clerk_auth.verify_token("mock_token")
                
                assert result == mock_clerk_payload
                mock_decode.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_verify_token_invalid(self):
        """Test token verification with invalid token."""
        with patch.object(clerk_auth.jwks_client, 'get_signing_key_from_jwt') as mock_get_key:
            mock_get_key.side_effect = Exception("Invalid token")
            
            with pytest.raises(Exception):
                await clerk_auth.verify_token("invalid_token")
    
    def test_health_check_endpoint(self, client):
        """Test health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert "status" in data
        assert "database" in data
        assert "version" in data
        assert "auth" in data
    
    def test_cors_endpoint(self, client):
        """Test CORS configuration endpoint."""
        response = client.get("/test-cors")
        assert response.status_code == 200
        
        data = response.json()
        assert "message" in data
        assert "allowed_origins" in data
    
    @pytest.mark.asyncio
    async def test_auth_endpoint_with_valid_token(self, client, mock_clerk_payload, mock_user_data):
        """Test authentication endpoint with valid token."""
        with patch('app.core.clerk_auth.clerk_auth.verify_token') as mock_verify:
            with patch('app.core.database.get_db') as mock_get_db:
                with patch('app.core.clerk_auth.get_or_create_user') as mock_get_user:
                    mock_verify.return_value = mock_clerk_payload
                    mock_get_user.return_value = type('User', (), mock_user_data)()
                    
                    response = client.get(
                        "/test-auth",
                        headers={"Authorization": "Bearer valid_token"}
                    )
                    
                    assert response.status_code == 200
                    data = response.json()
                    assert "message" in data
                    assert "user" in data
                    assert data["user"]["clerk_id"] == mock_clerk_payload["sub"]
    
    def test_auth_endpoint_without_token(self, client):
        """Test authentication endpoint without token."""
        response = client.get("/test-auth")
        assert response.status_code == 401
    
    def test_auth_endpoint_with_invalid_token(self, client):
        """Test authentication endpoint with invalid token."""
        response = client.get(
            "/test-auth",
            headers={"Authorization": "Bearer invalid_token"}
        )
        assert response.status_code == 401


class TestUserAPI:
    """Test user API endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)
    
    @pytest.fixture
    def mock_current_user(self):
        """Mock current user data."""
        return {
            "clerk_id": "user_2abc123def456",
            "user_id": "user_db_123",
            "email": "test@example.com",
            "username": "testuser",
            "full_name": "Test User",
            "avatar_url": "https://example.com/avatar.jpg",
            "role": "USER"
        }
    
    @pytest.mark.asyncio
    async def test_get_current_user_success(self, client, mock_current_user):
        """Test getting current user successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            mock_get_user.return_value = mock_current_user
            
            response = client.get(
                "/api/v1/users/me",
                headers={"Authorization": "Bearer valid_token"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["id"] == mock_current_user["user_id"]
            assert data["email"] == mock_current_user["email"]
    
    def test_get_current_user_unauthorized(self, client):
        """Test getting current user without authentication."""
        response = client.get("/api/v1/users/me")
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_list_users_success(self, client, mock_current_user):
        """Test listing users successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            with patch('app.core.database.get_db') as mock_get_db:
                mock_get_user.return_value = mock_current_user
                
                # Mock database response
                mock_db = AsyncMock()
                mock_db.user.count.return_value = 1
                mock_db.user.find_many.return_value = [{
                    "id": "user_db_123",
                    "clerkId": "user_2abc123def456",
                    "email": "test@example.com",
                    "username": "testuser",
                    "fullName": "Test User",
                    "avatarUrl": "https://example.com/avatar.jpg",
                    "status": "online",
                    "lastSeen": None,
                    "createdAt": "2024-01-01T00:00:00Z"
                }]
                mock_get_db.return_value = mock_db
                
                response = client.get(
                    "/api/v1/users/",
                    headers={"Authorization": "Bearer valid_token"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert "users" in data
                assert "total" in data
                assert data["total"] == 1


class TestWebSocketAuth:
    """Test WebSocket authentication."""
    
    @pytest.mark.asyncio
    async def test_websocket_connection_with_valid_token(self, mock_clerk_payload, mock_user_data):
        """Test WebSocket connection with valid token."""
        with patch('app.websocket.chat.clerk_auth.verify_token') as mock_verify:
            with patch('app.websocket.chat.get_or_create_user') as mock_get_user:
                mock_verify.return_value = mock_clerk_payload
                mock_get_user.return_value = type('User', (), mock_user_data)()
                
                # This would require a more complex WebSocket test setup
                # For now, we'll just test the authentication logic
                from app.websocket.chat import get_current_user_from_token
                
                result = await get_current_user_from_token("valid_token", AsyncMock())
                
                assert result["clerk_id"] == mock_clerk_payload["sub"]
                assert result["user_id"] == mock_user_data["id"]
    
    @pytest.mark.asyncio
    async def test_websocket_connection_with_invalid_token(self):
        """Test WebSocket connection with invalid token."""
        with patch('app.websocket.chat.clerk_auth.verify_token') as mock_verify:
            mock_verify.side_effect = Exception("Invalid token")
            
            from app.websocket.chat import get_current_user_from_token
            
            with pytest.raises(Exception):
                await get_current_user_from_token("invalid_token", AsyncMock())


if __name__ == "__main__":
    pytest.main([__file__])
