"""
Tests for ticket API endpoints with Prisma.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from fastapi import HTTPException
from app.api.v1.tickets import (
    list_tickets, create_ticket, get_ticket, update_ticket,
    add_ticket_comment, acknowledge_ticket, submit_ticket,
    approve_ticket, reject_ticket, delete_ticket
)
from app.schemas.ticket import TicketCreate, TicketUpdate, TicketCommentCreate


class TestTicketEndpoints:
    """Test ticket API endpoints."""
    
    def setup_method(self):
        """Setup test data."""
        self.mock_user = {
            "clerk_id": "user_123",
            "user_id": "user_123",
            "email": "test@example.com",
            "full_name": "Test User"
        }
        
        self.mock_workspace = Mock()
        self.mock_workspace.id = "workspace_123"
        self.mock_workspace.name = "Test Workspace"
        
        self.mock_ticket = Mock()
        self.mock_ticket.id = "ticket_123"
        self.mock_ticket.title = "Test Ticket"
        self.mock_ticket.description = "Test Description"
        self.mock_ticket.status = "pending"
        self.mock_ticket.priority = "medium"
        self.mock_ticket.category = "Bug"
        self.mock_ticket.tags = "test,urgent"
        self.mock_ticket.dueDate = None
        self.mock_ticket.createdById = "user_123"
        # Mock assignees relationship instead of old assignedToId
        self.mock_ticket.assignees = []
        self.mock_ticket.workspaceId = "workspace_123"
        self.mock_ticket.completedAt = None
        self.mock_ticket.isOverdue = False
        self.mock_ticket.createdAt = "2023-01-01T00:00:00Z"
        self.mock_ticket.updatedAt = "2023-01-01T00:00:00Z"
        self.mock_ticket.createdBy = Mock()
        self.mock_ticket.createdBy.fullName = "Test User"
        self.mock_ticket.createdBy.email = "test@example.com"
        self.mock_ticket.createdBy.avatarUrl = None
        # Mock assignees relationship
        self.mock_ticket.assignees = []
        self.mock_ticket.workspace = self.mock_workspace
        self.mock_ticket.comments = []
        self.mock_ticket.attachments = []
    
    @pytest.mark.asyncio
    async def test_list_tickets_success(self):
        """Test successful ticket listing."""
        mock_db = AsyncMock()
        mock_db.ticket.count.return_value = 1
        mock_db.ticket.find_many.return_value = [self.mock_ticket]
        
        result = await list_tickets(
            page=1,
            size=20,
            current_user=self.mock_user,
            db=mock_db
        )
        
        assert result.total == 1
        assert len(result.tickets) == 1
        assert result.tickets[0].title == "Test Ticket"
        mock_db.ticket.count.assert_called_once()
        mock_db.ticket.find_many.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_list_tickets_with_filters(self):
        """Test ticket listing with filters."""
        mock_db = AsyncMock()
        mock_db.ticket.count.return_value = 1
        mock_db.ticket.find_many.return_value = [self.mock_ticket]
        
        result = await list_tickets(
            page=1,
            size=20,
            status=["pending"],
            priority=["medium"],
            search="test",
            current_user=self.mock_user,
            db=mock_db
        )
        
        assert result.total == 1
        mock_db.ticket.count.assert_called_once()
        mock_db.ticket.find_many.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_create_ticket_success(self):
        """Test successful ticket creation."""
        mock_db = AsyncMock()
        mock_db.ticket.create.return_value = self.mock_ticket
        
        ticket_data = TicketCreate(
            title="New Ticket",
            description="New Description",
            priority="high",
            category="Feature",
            workspace_id="workspace_123"
        )
        
        with patch("app.api.v1.tickets.require_workspace_access") as mock_require_access:
            mock_require_access.return_value = self.mock_user
            
            result = await create_ticket(
                ticket_data=ticket_data,
                current_user=self.mock_user,
                db=mock_db
            )
            
            assert result.title == "Test Ticket"
            mock_db.ticket.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_ticket_success(self):
        """Test successful ticket retrieval."""
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = self.mock_ticket
        
        with patch("app.api.v1.tickets.require_workspace_access") as mock_require_access:
            mock_require_access.return_value = self.mock_user
            
            result = await get_ticket(
                ticket_id="ticket_123",
                current_user=self.mock_user,
                db=mock_db
            )
            
            assert result.title == "Test Ticket"
            mock_db.ticket.find_unique.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_ticket_not_found(self):
        """Test ticket retrieval when ticket not found."""
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = None
        
        with pytest.raises(HTTPException) as exc_info:
            await get_ticket(
                ticket_id="nonexistent",
                current_user=self.mock_user,
                db=mock_db
            )
        
        assert exc_info.value.status_code == 404
        assert "Ticket not found" in str(exc_info.value.detail)
    
    @pytest.mark.asyncio
    async def test_update_ticket_success(self):
        """Test successful ticket update."""
        updated_ticket = Mock()
        updated_ticket.id = "ticket_123"
        updated_ticket.title = "Updated Ticket"
        updated_ticket.description = "Updated Description"
        updated_ticket.status = "in_progress"
        updated_ticket.priority = "high"
        updated_ticket.category = "Bug"
        updated_ticket.tags = "updated,urgent"
        updated_ticket.dueDate = None
        updated_ticket.createdById = "user_123"
        updated_ticket.assignees = []
        updated_ticket.workspaceId = "workspace_123"
        updated_ticket.completedAt = None
        updated_ticket.isOverdue = False
        updated_ticket.createdAt = "2023-01-01T00:00:00Z"
        updated_ticket.updatedAt = "2023-01-01T00:00:00Z"
        updated_ticket.createdBy = Mock()
        updated_ticket.createdBy.fullName = "Test User"
        updated_ticket.createdBy.email = "test@example.com"
        updated_ticket.createdBy.avatarUrl = None
        updated_ticket.assignees = []
        updated_ticket.workspace = self.mock_workspace
        updated_ticket.comments = []
        updated_ticket.attachments = []
        
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = self.mock_ticket
        mock_db.ticket.update.return_value = updated_ticket
        
        ticket_data = TicketUpdate(
            title="Updated Ticket",
            status="in_progress",
            priority="high"
        )
        
        with patch("app.api.v1.tickets.require_workspace_access") as mock_require_access:
            mock_require_access.return_value = self.mock_user
            
            result = await update_ticket(
                ticket_id="ticket_123",
                ticket_data=ticket_data,
                current_user=self.mock_user,
                db=mock_db
            )
            
            assert result.title == "Updated Ticket"
            mock_db.ticket.update.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_add_ticket_comment_success(self):
        """Test successful ticket comment addition."""
        mock_comment = Mock()
        mock_comment.id = "comment_123"
        mock_comment.ticketId = "ticket_123"
        mock_comment.userId = "user_123"
        mock_comment.content = "Test comment"
        mock_comment.isInternal = False
        mock_comment.createdAt = "2023-01-01T00:00:00Z"
        mock_comment.updatedAt = "2023-01-01T00:00:00Z"
        mock_comment.user = Mock()
        mock_comment.user.fullName = "Test User"
        mock_comment.user.email = "test@example.com"
        mock_comment.user.avatarUrl = None
        
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = self.mock_ticket
        mock_db.ticketcomment.create.return_value = mock_comment
        
        comment_data = TicketCommentCreate(
            content="Test comment",
            is_internal=False
        )
        
        with patch("app.api.v1.tickets.require_workspace_access") as mock_require_access:
            mock_require_access.return_value = self.mock_user
            
            result = await add_ticket_comment(
                ticket_id="ticket_123",
                comment_data=comment_data,
                current_user=self.mock_user,
                db=mock_db
            )
            
            assert result.content == "Test comment"
            mock_db.ticketcomment.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_acknowledge_ticket_success(self):
        """Test successful ticket acknowledgment."""
        # Mock assignee relationship
        mock_assignee = Mock()
        mock_assignee.userId = "user_123"
        self.mock_ticket.assignees = [mock_assignee]
        
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = self.mock_ticket
        mock_db.ticket.update.return_value = self.mock_ticket
        mock_db.ticketcomment.create.return_value = Mock()
        
        from app.schemas.ticket import TicketAcknowledge
        acknowledge_data = TicketAcknowledge(comment="Acknowledged")
        
        result = await acknowledge_ticket(
            ticket_id="ticket_123",
            data=acknowledge_data,
            current_user=self.mock_user,
            db=mock_db
        )
        
        assert result["message"] == "Ticket acknowledged successfully"
        mock_db.ticket.update.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_acknowledge_ticket_wrong_user(self):
        """Test ticket acknowledgment by wrong user."""
        # Mock different assignee
        mock_assignee = Mock()
        mock_assignee.userId = "other_user"
        self.mock_ticket.assignees = [mock_assignee]
        
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = self.mock_ticket
        
        from app.schemas.ticket import TicketAcknowledge
        acknowledge_data = TicketAcknowledge(comment="Acknowledged")
        
        with pytest.raises(HTTPException) as exc_info:
            await acknowledge_ticket(
                ticket_id="ticket_123",
                data=acknowledge_data,
                current_user=self.mock_user,
                db=mock_db
            )
        
        assert exc_info.value.status_code == 403
        assert "Only assigned user can acknowledge ticket" in str(exc_info.value.detail)
    
    @pytest.mark.asyncio
    async def test_delete_ticket_success(self):
        """Test successful ticket deletion."""
        self.mock_ticket.createdById = "user_123"
        
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = self.mock_ticket
        mock_db.ticket.delete.return_value = self.mock_ticket
        
        result = await delete_ticket(
            ticket_id="ticket_123",
            current_user=self.mock_user,
            db=mock_db
        )
        
        assert result["message"] == "Ticket deleted successfully"
        mock_db.ticket.delete.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_delete_ticket_not_found(self):
        """Test ticket deletion when ticket not found."""
        mock_db = AsyncMock()
        mock_db.ticket.find_unique.return_value = None
        
        with pytest.raises(HTTPException) as exc_info:
            await delete_ticket(
                ticket_id="nonexistent",
                current_user=self.mock_user,
                db=mock_db
            )
        
        assert exc_info.value.status_code == 404
        assert "Ticket not found" in str(exc_info.value.detail)
