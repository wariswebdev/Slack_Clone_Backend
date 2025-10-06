"""Tests for API endpoints."""

import pytest
import asyncio
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
import json

from app.main import app


class TestTicketsAPI:
    """Test tickets API endpoints."""
    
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
    
    @pytest.fixture
    def mock_ticket_data(self):
        """Mock ticket data."""
        return {
            "id": "ticket_123",
            "title": "Test Ticket",
            "description": "Test ticket description",
            "status": "pending",
            "priority": "medium",
            "category": "bug",
            "tags": "test,api",
            "dueDate": None,
            "createdById": "user_db_123",
            "assignees": [],
            "workspaceId": "workspace_123",
            "completedAt": None,
            "isOverdue": False,
            "createdAt": "2024-01-01T00:00:00Z",
            "updatedAt": "2024-01-01T00:00:00Z"
        }
    
    @pytest.mark.asyncio
    async def test_get_tickets_success(self, client, mock_current_user):
        """Test getting tickets successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            with patch('app.core.database.get_db') as mock_get_db:
                mock_get_user.return_value = mock_current_user
                
                # Mock database response
                mock_db = AsyncMock()
                mock_db.ticket.count.return_value = 1
                mock_db.ticket.find_many.return_value = [{
                    "id": "ticket_123",
                    "title": "Test Ticket",
                    "description": "Test description",
                    "status": "pending",
                    "priority": "medium",
                    "category": "bug",
                    "createdAt": "2024-01-01T00:00:00Z"
                }]
                mock_get_db.return_value = mock_db
                
                response = client.get(
                    "/api/v1/tickets/",
                    headers={"Authorization": "Bearer valid_token"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert "tickets" in data
                assert "total" in data
                assert data["total"] == 1
    
    @pytest.mark.asyncio
    async def test_create_ticket_success(self, client, mock_current_user, mock_ticket_data):
        """Test creating a ticket successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            with patch('app.core.database.get_db') as mock_get_db:
                mock_get_user.return_value = mock_current_user
                
                # Mock database response
                mock_db = AsyncMock()
                mock_db.ticket.create.return_value = type('Ticket', (), mock_ticket_data)()
                mock_get_db.return_value = mock_db
                
                ticket_data = {
                    "title": "Test Ticket",
                    "description": "Test ticket description",
                    "priority": "medium",
                    "category": "bug",
                    "workspace_id": "workspace_123"
                }
                
                response = client.post(
                    "/api/v1/tickets/",
                    json=ticket_data,
                    headers={"Authorization": "Bearer valid_token"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert data["title"] == ticket_data["title"]
                assert data["status"] == "pending"
    
    def test_get_tickets_unauthorized(self, client):
        """Test getting tickets without authentication."""
        response = client.get("/api/v1/tickets/")
        assert response.status_code == 401
    
    def test_create_ticket_unauthorized(self, client):
        """Test creating ticket without authentication."""
        ticket_data = {
            "title": "Test Ticket",
            "description": "Test description",
            "priority": "medium"
        }
        
        response = client.post("/api/v1/tickets/", json=ticket_data)
        assert response.status_code == 401


class TestMessagesAPI:
    """Test messages API endpoints."""
    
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
    async def test_get_messages_success(self, client, mock_current_user):
        """Test getting messages successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            with patch('app.core.database.get_db') as mock_get_db:
                mock_get_user.return_value = mock_current_user
                
                # Mock database response
                mock_db = AsyncMock()
                mock_db.message.count.return_value = 1
                mock_db.message.find_many.return_value = [{
                    "id": "msg_123",
                    "content": "Test message",
                    "messageType": "text",
                    "parentMessageId": None,
                    "userId": "user_db_123",
                    "workspaceId": "workspace_123",
                    "channelId": "channel_123",
                    "isEdited": False,
                    "isDeleted": False,
                    "editCount": 0,
                    "createdAt": "2024-01-01T00:00:00Z",
                    "updatedAt": "2024-01-01T00:00:00Z",
                    "editedAt": None,
                    "user": {
                        "id": "user_db_123",
                        "fullName": "Test User",
                        "username": "testuser",
                        "avatarUrl": "https://example.com/avatar.jpg",
                        "status": "online"
                    },
                    "attachments": []
                }]
                mock_get_db.return_value = mock_db
                
                response = client.get(
                    "/api/v1/messages/?channel_id=channel_123",
                    headers={"Authorization": "Bearer valid_token"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert "messages" in data
                assert "total" in data
                assert data["total"] == 1
                assert len(data["messages"]) == 1
                assert data["messages"][0]["content"] == "Test message"
    
    @pytest.mark.asyncio
    async def test_send_message_success(self, client, mock_current_user):
        """Test sending a message successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            with patch('app.core.database.get_db') as mock_get_db:
                mock_get_user.return_value = mock_current_user
                
                # Mock database response
                mock_db = AsyncMock()
                mock_db.message.create.return_value = type('Message', (), {
                    "id": "msg_123",
                    "content": "Test message",
                    "messageType": "text",
                    "parentMessageId": None,
                    "userId": "user_db_123",
                    "workspaceId": "workspace_123",
                    "channelId": "channel_123",
                    "isEdited": False,
                    "isDeleted": False,
                    "editCount": 0,
                    "createdAt": "2024-01-01T00:00:00Z",
                    "updatedAt": "2024-01-01T00:00:00Z",
                    "editedAt": None
                })()
                mock_db.user.find_unique.return_value = type('User', (), {
                    "id": "user_db_123",
                    "fullName": "Test User",
                    "username": "testuser",
                    "avatarUrl": "https://example.com/avatar.jpg",
                    "status": "online"
                })()
                mock_get_db.return_value = mock_db
                
                message_data = {
                    "channel_id": "channel_123",
                    "content": "Test message",
                    "message_type": "text"
                }
                
                response = client.post(
                    "/api/v1/messages/",
                    json=message_data,
                    headers={"Authorization": "Bearer valid_token"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert data["content"] == message_data["content"]
                assert data["channel_id"] == message_data["channel_id"]
    
    def test_get_messages_unauthorized(self, client):
        """Test getting messages without authentication."""
        response = client.get("/api/v1/messages/?channel_id=channel_123")
        assert response.status_code == 401
    
    def test_send_message_unauthorized(self, client):
        """Test sending message without authentication."""
        message_data = {
            "channel_id": "channel_123",
            "content": "Test message"
        }
        
        response = client.post("/api/v1/messages/", json=message_data)
        assert response.status_code == 401


class TestWorkspacesAPI:
    """Test workspaces API endpoints."""
    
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
    async def test_get_workspaces_success(self, client, mock_current_user):
        """Test getting workspaces successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            with patch('app.core.database.get_db') as mock_get_db:
                mock_get_user.return_value = mock_current_user
                
                # Mock database response
                mock_db = AsyncMock()
                mock_db.userworkspace.find_many.return_value = [{
                    "id": "uw_123",
                    "userId": "user_db_123",
                    "workspaceId": "workspace_123",
                    "role": "MEMBER",
                    "joinedAt": "2024-01-01T00:00:00Z",
                    "isActive": True,
                    "workspace": {
                        "id": "workspace_123",
                        "name": "Test Workspace",
                        "description": "Test workspace description",
                        "slug": "test-workspace",
                        "isActive": True,
                        "allowGuestAccess": False,
                        "requireApproval": False,
                        "ownerId": "user_db_123",
                        "memberCount": 1,
                        "createdAt": "2024-01-01T00:00:00Z",
                        "updatedAt": "2024-01-01T00:00:00Z"
                    }
                }]
                mock_get_db.return_value = mock_db
                
                response = client.get(
                    "/api/v1/workspaces/",
                    headers={"Authorization": "Bearer valid_token"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert "workspaces" in data
                assert len(data["workspaces"]) == 1
                assert data["workspaces"][0]["name"] == "Test Workspace"
    
    @pytest.mark.asyncio
    async def test_create_workspace_success(self, client, mock_current_user):
        """Test creating a workspace successfully."""
        with patch('app.core.clerk_auth.get_current_user') as mock_get_user:
            with patch('app.core.database.get_db') as mock_get_db:
                mock_get_user.return_value = mock_current_user
                
                # Mock database response
                mock_db = AsyncMock()
                mock_db.workspace.find_unique.return_value = None  # Slug not taken
                mock_db.workspace.create.return_value = type('Workspace', (), {
                    "id": "workspace_123",
                    "name": "New Workspace",
                    "description": "New workspace description",
                    "slug": "new-workspace",
                    "isActive": True,
                    "allowGuestAccess": False,
                    "requireApproval": False,
                    "ownerId": "user_db_123",
                    "memberCount": 1,
                    "createdAt": "2024-01-01T00:00:00Z",
                    "updatedAt": "2024-01-01T00:00:00Z"
                })()
                mock_db.userworkspace.create.return_value = type('UserWorkspace', (), {
                    "id": "uw_123",
                    "userId": "user_db_123",
                    "workspaceId": "workspace_123",
                    "role": "OWNER",
                    "isActive": True
                })()
                mock_get_db.return_value = mock_db
                
                workspace_data = {
                    "name": "New Workspace",
                    "description": "New workspace description",
                    "slug": "new-workspace"
                }
                
                response = client.post(
                    "/api/v1/workspaces/",
                    json=workspace_data,
                    headers={"Authorization": "Bearer valid_token"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert data["name"] == workspace_data["name"]
                assert data["slug"] == workspace_data["slug"]
    
    def test_get_workspaces_unauthorized(self, client):
        """Test getting workspaces without authentication."""
        response = client.get("/api/v1/workspaces/")
        assert response.status_code == 401
    
    def test_create_workspace_unauthorized(self, client):
        """Test creating workspace without authentication."""
        workspace_data = {
            "name": "New Workspace",
            "slug": "new-workspace"
        }
        
        response = client.post("/api/v1/workspaces/", json=workspace_data)
        assert response.status_code == 401


if __name__ == "__main__":
    pytest.main([__file__])
