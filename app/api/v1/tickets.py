"""Tickets API endpoints with Clerk authentication and Prisma ORM."""

import re
from typing import List, Optional, Dict, Any
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user, require_workspace_access
from app.core.error_handlers import create_success_response, APIError
from app.services.system_bot_service import SystemBotService
from app.schemas.ticket import (
    TicketCreate, TicketUpdate, TicketResponse, TicketListResponse,
    TicketCommentCreate, TicketCommentResponse, TicketAcknowledge,
    TicketSubmit, TicketApprove, TicketReject, TicketDashboardResponse
)

router = APIRouter()



async def validate_user_exists(db: Prisma, user_id: str, field_name: str = "user") -> None:
    """Validate that a user exists in the database."""
    user = await db.user.find_unique(where={"id": user_id})
    if not user:
        logger.error(f"{field_name.title()} {user_id} not found in database")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "detail": f"{field_name.title()} not found",
                "error_code": f"{field_name.upper()}_NOT_FOUND",
                "hint": f"The {field_name} with ID '{user_id}' does not exist."
            }
        )


async def validate_workspace_access(db: Prisma, user_id: str, workspace_id: str) -> None:
    """Validate that a user has access to a workspace."""
    user_workspace = await db.userworkspace.find_first(
        where={
            "userId": user_id,
            "workspaceId": workspace_id,
            "isActive": True
        }
    )
    if not user_workspace:
        logger.error(f"User {user_id} does not have access to workspace {workspace_id}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "detail": "Access denied to workspace",
                "error_code": "WORKSPACE_ACCESS_DENIED",
                "hint": "You do not have permission to access this workspace."
            }
        )


@router.get("/", response_model=TicketListResponse)
@router.get("", response_model=TicketListResponse)  # Handle both with and without trailing slash
async def list_tickets(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    ticket_status: Optional[List[str]] = Query(None),
    priority: Optional[List[str]] = Query(None),
    category: Optional[str] = Query(None, max_length=100),
    assigned_to: Optional[str] = Query(None),
    created_by: Optional[str] = Query(None),
    workspace_id: Optional[str] = Query(None),
    is_overdue: Optional[bool] = Query(None),
    search: Optional[str] = Query(None, max_length=255),
    created_from: Optional[str] = Query(None, description="Filter tickets created from this date (ISO format)"),
    created_to: Optional[str] = Query(None, description="Filter tickets created up to this date (ISO format)"),
    updated_from: Optional[str] = Query(None, description="Filter tickets updated from this date (ISO format)"),
    updated_to: Optional[str] = Query(None, description="Filter tickets updated up to this date (ISO format)"),
    channel_id: Optional[str] = Query(None, description="Filter tickets linked to this channel"),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """List tickets with filtering."""
    try:
        # Debug: Log received parameters
        logger.info(f"🔍 Ticket filtering parameters: created_from={created_from}, created_to={created_to}, updated_from={updated_from}, updated_to={updated_to}")
        logger.info(f"🔍 User info: user_id={current_user.get('user_id')}, email={current_user.get('email')}")
        logger.info(f"🔍 Database connection test starting...")
        
        # Build where clause
        where_clause = {}
        
        if ticket_status:
            where_clause["status"] = {"in": ticket_status}
        if priority:
            where_clause["priority"] = {"in": priority}
        if category:
            where_clause["category"] = category
        if assigned_to:
            # Filter by assignees using the new relationship
            where_clause["assignees"] = {"some": {"userId": {"in": assigned_to}}}
        if created_by:
            where_clause["createdById"] = created_by
        if workspace_id:
            where_clause["workspaceId"] = workspace_id
        else:
            # Default to workspace "1" if no workspace specified
            where_clause["workspaceId"] = "1"
        if is_overdue is not None:
            where_clause["isOverdue"] = is_overdue
        if search:
            where_clause["OR"] = [
                {"title": {"contains": search, "mode": "insensitive"}},
                {"description": {"contains": search, "mode": "insensitive"}}
            ]
        
        # Channel filtering
        if channel_id:
            where_clause["linkedChannels"] = {
                "some": {
                    "channelId": channel_id
                }
            }
        
        # Date filtering
        if created_from:
            try:
                from_date = datetime.fromisoformat(created_from.replace('Z', '+00:00'))
                where_clause["createdAt"] = {"gte": from_date}
            except ValueError:
                pass  # Invalid date format, ignore
        if created_to:
            try:
                to_date = datetime.fromisoformat(created_to.replace('Z', '+00:00'))
                # Set to end of day to include the entire day
                to_date = to_date.replace(hour=23, minute=59, second=59, microsecond=999999)
                if "createdAt" in where_clause:
                    where_clause["createdAt"]["lte"] = to_date
                else:
                    where_clause["createdAt"] = {"lte": to_date}
            except ValueError:
                pass  # Invalid date format, ignore
        if updated_from:
            try:
                from_date = datetime.fromisoformat(updated_from.replace('Z', '+00:00'))
                where_clause["updatedAt"] = {"gte": from_date}
            except ValueError:
                pass  # Invalid date format, ignore
        if updated_to:
            try:
                to_date = datetime.fromisoformat(updated_to.replace('Z', '+00:00'))
                # Set to end of day to include the entire day
                to_date = to_date.replace(hour=23, minute=59, second=59, microsecond=999999)
                if "updatedAt" in where_clause:
                    where_clause["updatedAt"]["lte"] = to_date
                else:
                    where_clause["updatedAt"] = {"lte": to_date}
            except ValueError:
                pass  # Invalid date format, ignore
        
        # Get tickets with pagination
        skip = (page - 1) * size
        logger.info(f"🔍 Executing database query with where_clause: {where_clause}")
        tickets = await db.ticket.find_many(
            where=where_clause,
            include={
                "createdBy": True,
                "assignees": {
                    "include": {
                        "user": True
                    }
                },
                "workspace": True,
                "comments": {
                    "take": 5,
                    "include": {"user": True}
                },
                "attachments": True,
                "linkedChannels": {
                    "include": {"channel": True}
                }
            },
            order={"createdAt": "desc"},
            skip=skip,
            take=size
        )
        
        # Get total count
        total = await db.ticket.count(where=where_clause)
        pages = (total + size - 1) // size

        # Convert to response format
        ticket_responses = []
        for ticket in tickets:
            # Build assignee data
            assignee_ids = [assignee.userId for assignee in ticket.assignees] if ticket.assignees else [] if ticket.assignees else []
            assignee_names = [assignee.user.fullName or assignee.user.email for assignee in ticket.assignees] if ticket.assignees else []
            assignee_avatars = [assignee.user.avatarUrl or "" for assignee in ticket.assignees] if ticket.assignees else []
            
            ticket_responses.append(TicketResponse(
                id=ticket.id,
                title=ticket.title,
                description=ticket.description,
                status=ticket.status,
                priority=ticket.priority,
                category=ticket.category,
                tags=ticket.tags,
                due_date=ticket.dueDate.isoformat() if ticket.dueDate else None,
                created_by=ticket.createdById,
                creator_name=ticket.createdBy.fullName or ticket.createdBy.email,
                creator_avatar=ticket.createdBy.avatarUrl or "",
                assigned_to=assignee_ids,
                assignee_names=assignee_names,
                assignee_avatars=assignee_avatars,
                workspace_id=ticket.workspaceId,
                workspace_name=ticket.workspace.name,
                completed_at=ticket.completedAt.isoformat() if ticket.completedAt else None,
                is_overdue=ticket.isOverdue,
                created_at=ticket.createdAt.isoformat(),
                updated_at=ticket.updatedAt.isoformat(),
                comments=[
                    TicketCommentResponse(
                        id=comment.id,
                        ticket_id=comment.ticketId,
                        user_id=comment.userId,
                        user_name=comment.user.fullName or comment.user.email,
                        user_avatar=comment.user.avatarUrl or "",
                        content=comment.content,
                        is_internal=comment.isInternal,
                        created_at=comment.createdAt.isoformat(),
                        updated_at=comment.updatedAt.isoformat()
                    )
                    for comment in ticket.comments
                ],
                attachments=[
                    {
                        "id": attachment.id,
                        "filename": attachment.filename,
                        "original_filename": attachment.originalFilename,
                        "file_size": attachment.fileSize,
                        "mime_type": attachment.mimeType,
                        "file_url": attachment.fileUrl,
                        "created_at": attachment.createdAt.isoformat()
                    }
                    for attachment in ticket.attachments
                ],
                history=[]
            ))
        
        return TicketListResponse(
            tickets=ticket_responses,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )

    except PrismaError as e:
        logger.error(f"Database error in list_tickets: {str(e)}", exc_info=True)
        # Check for specific Prisma errors and provide better error messages
        error_message = str(e).lower()
        if "foreign key constraint" in error_message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "detail": "Invalid workspace or user reference",
                    "error_code": "INVALID_REFERENCE",
                    "hint": "The specified workspace_id or user references do not exist."
                }
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "detail": "Failed to load tickets",
                    "error_code": "TICKETS_FETCH_ERROR",
                    "hint": "Database connection or query failed. Check database status and try again."
                }
            )
    except Exception as e:
        logger.error(f"Unexpected error in list_tickets: {str(e)}", exc_info=True)
        # Include more detailed error information for debugging
        error_detail = f"Failed to load tickets: {str(e)}"
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "detail": error_detail,
                "error_code": "TICKETS_FETCH_ERROR",
                "hint": "An unexpected error occurred. Please try again or contact support."
            }
        )


@router.post("/", response_model=TicketResponse)
@router.post("", response_model=TicketResponse)  # Handle both with and without trailing slash
async def create_ticket(
    ticket_data: TicketCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Create a new ticket."""
    try:
        # Always use workspace "1" for consistency
        workspace_id = "1"
        # Creating ticket for user
        
        # Validate that the current user exists in the database
        await validate_user_exists(db, current_user["user_id"], "creator")
        
        # Validate assigned users if provided
        if ticket_data.assigned_to:
            for user_id in ticket_data.assigned_to:
                await validate_user_exists(db, user_id, "assigned user")
        
        # Check if workspace exists
        workspace = await db.workspace.find_unique(where={"id": workspace_id})
        # Workspace lookup completed
        
        if not workspace:
            # Workspace not found - user_service should have created workspace "1"
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workspace {workspace_id} not found. Please ensure you're logged in properly."
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": workspace_id,
                "isActive": True
            }
        )
        # User workspace lookup completed

        if not user_workspace:
            # User not in workspace - user_service should have added them
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have access to this workspace. Please contact an administrator."
            )
        
        # Create ticket
        ticket = await db.ticket.create(
            data={
                "title": ticket_data.title,
                "description": ticket_data.description,
                "priority": ticket_data.priority,
                "category": ticket_data.category,
                "tags": ticket_data.tags,
                "dueDate": ticket_data.due_date,
                "createdById": current_user["user_id"],
                "workspaceId": workspace_id
            },
            include={
                "createdBy": True,
                "assignees": {
                    "include": {
                        "user": True
                    }
                },
                "workspace": True,
                "comments": True,
                "attachments": True
            }
        )
        
        
        # Create assignee records if provided
        if ticket_data.assigned_to:
            for user_id in ticket_data.assigned_to:
                await db.ticketassignee.create(
                    data={
                        "ticketId": ticket.id,
                        "userId": user_id
                    }
                )
        
        # Link ticket to channels if provided
        if ticket_data.linked_channels:
            for channel_id in ticket_data.linked_channels:
                try:
                    await db.ticketchannel.create(
                        data={
                            "ticketId": ticket.id,
                            "channelId": channel_id
                        }
                    )
                except PrismaError as e:
                    logger.warning(f"Failed to link ticket {ticket.id} to channel {channel_id}: {str(e)}")
                    # Continue with other channels even if one fails
        
        # Send system bot notification for ticket creation
        try:
            system_bot_service = SystemBotService(db)
            await system_bot_service.post_ticket_created(
                ticket_id=ticket.id,
                user_name=ticket.createdBy.fullName or ticket.createdBy.email
            )
        except Exception as e:
            logger.warning(f"Failed to send system bot notification for ticket {ticket.id}: {str(e)}")
            # Don't fail ticket creation if notification fails
        
        # Parse mentions in ticket description for auto-assignment
        assigned_user_id = ticket_data.assigned_to
        try:
            logger.info("🔍 PARSING MENTIONS IN TICKET DESCRIPTION", 
                       description=ticket_data.description, 
                       ticket_id=ticket.id, 
                       creator_id=current_user["user_id"])
            
            # Find @username patterns in description
            mention_pattern = r'@(\w+)'
            mentions = re.findall(mention_pattern, ticket_data.description)
            
            if mentions and not assigned_user_id:
                # Find the first mentioned user
                for username in mentions:
                    mentioned_user = await db.user.find_first(
                        where={
                            "OR": [
                                {"username": username},
                                {"fullName": {"contains": username, "mode": "insensitive"}},
                                {"email": {"contains": username, "mode": "insensitive"}}
                            ]
                        }
                    )
                    
                    if mentioned_user and mentioned_user.id != current_user["user_id"]:
                        # Auto-assign ticket to mentioned user
                        assigned_user_id = mentioned_user.id
                        logger.info("🎯 AUTO-ASSIGNING TICKET TO MENTIONED USER", 
                                   ticket_id=ticket.id, 
                                   mentioned_user=username, 
                                   assigned_user_id=assigned_user_id)
                        
                        # Create assignee record for mentioned user
                        await db.ticketassignee.create(
                            data={
                                "ticketId": ticket.id,
                                "userId": assigned_user_id
                            }
                        )
                        
                        # Update ticket with proper includes for multiple assignees
                        ticket = await db.ticket.update(
                            where={"id": ticket.id},
                            data={},  # No direct assignment needed, handled via TicketAssignee table
                            include={
                                "createdBy": True,
                                "assignees": {
                                    "include": {
                                        "user": True
                                    }
                                },
                                "workspace": True,
                                "comments": True,
                                "attachments": True
                            }
                        )
                        break
                        
        except Exception as e:
            logger.error("Failed to parse mentions in ticket description", 
                        error=str(e), 
                        ticket_id=ticket.id,
                        error_type=type(e).__name__)
        
        # Create notifications for ticket assignment
        if ticket_data.assigned_to:
            try:
                logger.info("🔔 CREATING TICKET ASSIGNMENT NOTIFICATIONS", 
                           ticket_id=ticket.id, 
                           creator_id=current_user["user_id"], 
                           assignee_ids=ticket_data.assigned_to)
                
                from app.services.notification_service import get_notification_service
                notification_service = get_notification_service(db)
                
                # Notify each assignee
                for user_id in ticket_data.assigned_to:
                    if user_id != current_user["user_id"]:
                        await notification_service.create_notification(
                            user_id=user_id,
                            notification_type="ticket_assigned",
                            title="You've been assigned to a ticket",
                            message=f"You've been assigned to: {ticket.title}",
                            entity_id=ticket.id,
                            entity_type="ticket"
                        )
                
                # Notify the creator
                assignee_names = [assignee.user.fullName or assignee.user.email for assignee in ticket.assignees] if ticket.assignees else []
                assignee_list = ", ".join(assignee_names) if assignee_names else "assigned users"
                
                await notification_service.create_notification(
                    user_id=current_user["user_id"],
                    notification_type="ticket_assigned",
                    title="Ticket assigned successfully",
                    message=f"'{ticket.title}' has been assigned to {assignee_list}",
                    entity_id=ticket.id,
                    entity_type="ticket"
                )
                
            except Exception as e:
                logger.error("Failed to create ticket assignment notifications", 
                            error=str(e), 
                            ticket_id=ticket.id,
                            error_type=type(e).__name__)
        
        # ✅ NEW: Parse and notify mentions in ticket description
        try:
            logger.info("🔔 PARSING MENTIONS FOR NOTIFICATIONS IN TICKET DESCRIPTION", 
                       description=ticket_data.description, 
                       ticket_id=ticket.id, 
                       creator_id=current_user["user_id"])
            
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            
            # Parse mentions and send notifications
            await notification_service.parse_and_notify_mentions(
                content=ticket_data.description,
                message_id=ticket.id,  # Use ticket ID as message ID for mentions
                author_id=current_user["user_id"]
            )
            
            logger.info("✅ MENTION NOTIFICATIONS SENT FOR TICKET CREATION", 
                       ticket_id=ticket.id, 
                       creator_id=current_user["user_id"])
            
        except Exception as e:
            logger.error("Failed to parse mentions for ticket creation notifications", 
                        error=str(e), 
                        ticket_id=ticket.id,
                        error_type=type(e).__name__)
        
        # History tracking disabled - tickethistory model not available
        
        # Build assignee data
        assignee_ids = [assignee.userId for assignee in ticket.assignees] if ticket.assignees else []
        assignee_names = [assignee.user.fullName or assignee.user.email for assignee in ticket.assignees] if ticket.assignees else []
        assignee_avatars = [assignee.user.avatarUrl or "" for assignee in ticket.assignees] if ticket.assignees else []
        
        ticket_response = TicketResponse(
            id=ticket.id,
            title=ticket.title,
            description=ticket.description,
            status=ticket.status,
            priority=ticket.priority,
            category=ticket.category,
            tags=ticket.tags,
            due_date=ticket.dueDate.isoformat() if ticket.dueDate else None,
            created_by=ticket.createdById,
            creator_name=ticket.createdBy.fullName or ticket.createdBy.email,
            creator_avatar=ticket.createdBy.avatarUrl or "",
            assigned_to=assignee_ids,
            assignee_names=assignee_names,
            assignee_avatars=assignee_avatars,
            workspace_id=ticket.workspaceId,
            workspace_name=ticket.workspace.name,
            completed_at=ticket.completedAt.isoformat() if ticket.completedAt else None,
            is_overdue=ticket.isOverdue,
            created_at=ticket.createdAt.isoformat(),
            updated_at=ticket.updatedAt.isoformat(),
            comments=[],
            attachments=[],
            history=[]
        )
        
        # Broadcast ticket creation via WebSocket
        try:
            from app.websocket.chat import manager
            import json
            from datetime import datetime
            
            ticket_message = {
                "type": "ticket_created",
                "data": {
                    "ticket": {
                        "id": ticket.id,
                        "title": ticket.title,
                        "description": ticket.description,
                        "status": ticket.status,
                        "priority": ticket.priority,
                        "category": ticket.category,
                        "tags": ticket.tags,
                        "due_date": ticket.dueDate.isoformat() if ticket.dueDate else None,
                        "created_by": ticket.createdById,
                        "creator_name": ticket.createdBy.fullName or ticket.createdBy.email,
                        "creator_avatar": ticket.createdBy.avatarUrl or "",
                        "assigned_to": [assignee.userId for assignee in ticket.assignees],
                        "assignee_names": [assignee.user.fullName or assignee.user.email for assignee in ticket.assignees],
                        "assignee_avatars": [assignee.user.avatarUrl or "" for assignee in ticket.assignees],
                        "workspace_id": ticket.workspaceId,
                        "workspace_name": ticket.workspace.name,
                        "created_at": ticket.createdAt.isoformat(),
                        "updated_at": ticket.updatedAt.isoformat()
                    },
                    "created_by": current_user["user_id"],
                    "workspace_id": workspace_id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            }
            
            await manager.broadcast_to_workspace(workspace_id, json.dumps(ticket_message))
            # Ticket creation broadcasted via WebSocket
            
        except Exception as e:
            logger.error("Failed to broadcast ticket creation", error=str(e), ticket_id=ticket.id)
        
        return ticket_response
    
    except HTTPException as e:
        logger.error(f"HTTP error in create_ticket: {e.detail} (status: {e.status_code})")
        raise
    except PrismaError as e:
        logger.error(f"Database error in create_ticket: {str(e)}", exc_info=True)
        # Check for specific Prisma errors and provide better error messages
        error_message = str(e).lower()
        if "foreign key constraint" in error_message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "detail": "Invalid reference in ticket data",
                    "error_code": "INVALID_REFERENCE",
                    "hint": "One of the referenced users or workspace does not exist."
                }
            )
        elif "unique constraint" in error_message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "detail": "Ticket with this data already exists",
                    "error_code": "DUPLICATE_TICKET",
                    "hint": "A ticket with similar data already exists."
                }
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "detail": "Failed to create ticket",
                    "error_code": "TICKET_CREATE_ERROR",
                    "hint": "Database connection or query failed. Check database status and try again."
                }
            )
    except Exception as e:
        logger.error(f"Unexpected error in create_ticket: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "detail": "Failed to create ticket",
                "error_code": "TICKET_CREATE_ERROR",
                "hint": "An unexpected error occurred. Please try again or contact support."
            }
        )


@router.get("/{ticket_id}", response_model=TicketResponse)
async def get_ticket(
    ticket_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get a specific ticket by ID."""
    try:
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={
                "createdBy": True,
                "assignees": {
                    "include": {
                        "user": True
                    }
                },
                "workspace": True,
                "comments": {
                    "include": {"user": True}
                },
                "attachments": True
            }
        )
        
        if not ticket:
            raise APIError(
                message="Ticket not found",
                error_code="TICKET_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
                hint="The ticket may have been deleted or the ID is invalid.",
                details={"ticket_id": ticket_id}
            )
        
        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise APIError(
                message="Access denied to this ticket",
                error_code="TICKET_ACCESS_DENIED",
                status_code=status.HTTP_403_FORBIDDEN,
                hint="You don't have permission to view this ticket. Contact your workspace administrator.",
                details={"ticket_id": ticket_id, "workspace_id": ticket.workspaceId}
            )
        
        # Build assignee data
        assignee_ids = [assignee.userId for assignee in ticket.assignees] if ticket.assignees else []
        assignee_names = [assignee.user.fullName or assignee.user.email for assignee in ticket.assignees] if ticket.assignees else []
        assignee_avatars = [assignee.user.avatarUrl or "" for assignee in ticket.assignees] if ticket.assignees else []
        
        ticket_data = TicketResponse(
            id=ticket.id,
            title=ticket.title,
            description=ticket.description,
            status=ticket.status,
            priority=ticket.priority,
            category=ticket.category,
            tags=ticket.tags,
            due_date=ticket.dueDate.isoformat() if ticket.dueDate else None,
            created_by=ticket.createdById,
            creator_name=ticket.createdBy.fullName or ticket.createdBy.email,
            creator_avatar=ticket.createdBy.avatarUrl or "",
            assigned_to=assignee_ids,
            assignee_names=assignee_names,
            assignee_avatars=assignee_avatars,
            workspace_id=ticket.workspaceId,
            workspace_name=ticket.workspace.name,
            completed_at=ticket.completedAt.isoformat() if ticket.completedAt else None,
            is_overdue=ticket.isOverdue,
            created_at=ticket.createdAt.isoformat(),
            updated_at=ticket.updatedAt.isoformat(),
            comments=[
                TicketCommentResponse(
                    id=comment.id,
                    ticket_id=comment.ticketId,
                    user_id=comment.userId,
                    user_name=comment.user.fullName or comment.user.email,
                    user_avatar=comment.user.avatarUrl or "",
                    content=comment.content,
                    is_internal=comment.isInternal,
                    created_at=comment.createdAt.isoformat(),
                    updated_at=comment.updatedAt.isoformat()
                )
                for comment in ticket.comments
            ],
            attachments=[
                {
                    "id": attachment.id,
                    "filename": attachment.filename,
                    "original_filename": attachment.originalFilename,
                    "file_size": attachment.fileSize,
                    "mime_type": attachment.mimeType,
                    "file_url": attachment.fileUrl,
                    "created_at": attachment.createdAt.isoformat()
                }
                for attachment in ticket.attachments
            ],
            history=[]
        )
        
        return ticket_data
    
    except APIError:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_ticket: {str(e)}", exc_info=True)
        # Check for specific Prisma errors and provide better error messages
        error_message = str(e).lower()
        if "foreign key constraint" in error_message:
            raise APIError(
                message="Invalid ticket reference",
                error_code="INVALID_TICKET_REFERENCE",
                status_code=status.HTTP_400_BAD_REQUEST,
                hint="The ticket ID or related references are invalid.",
                details={"ticket_id": ticket_id}
            )
        else:
            raise APIError(
                message="Database error occurred",
                error_code="TICKET_FETCH_ERROR",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                hint="Failed to retrieve ticket. Please try again.",
                details={"ticket_id": ticket_id}
            )
    except Exception as e:
        logger.error(f"Unexpected error in get_ticket: {str(e)}", exc_info=True)
        raise APIError(
            message="An unexpected error occurred",
            error_code="TICKET_FETCH_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again or contact support.",
            details={"ticket_id": ticket_id}
        )


@router.put("/{ticket_id}", response_model=TicketResponse)
async def update_ticket(
    ticket_id: str,
    ticket_data: TicketUpdate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Update a ticket."""
    try:
        # Get existing ticket
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={"workspace": True}
        )
        
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )
        
        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this ticket"
            )
        
        # Check if user is the creator or assignee
        is_creator = ticket.createdById == current_user["user_id"]
        is_assignee = await db.ticketassignee.find_first(
            where={
                "ticketId": ticket_id,
                "userId": current_user["user_id"]
            }
        )
        
        if not is_creator and not is_assignee:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the ticket creator or assigned users can edit this ticket"
            )

        # Build update data and track changes
        update_data = {}
        changes = []
        
        if ticket_data.title is not None and ticket_data.title != ticket.title:
            update_data["title"] = ticket_data.title
            changes.append(("title", ticket.title, ticket_data.title))
        
        if ticket_data.description is not None and ticket_data.description != ticket.description:
            update_data["description"] = ticket_data.description
            changes.append(("description", ticket.description[:50] + "..." if len(ticket.description) > 50 else ticket.description, ticket_data.description[:50] + "..." if len(ticket_data.description) > 50 else ticket_data.description))
        
        if ticket_data.status is not None and ticket_data.status != ticket.status:
            update_data["status"] = ticket_data.status
            changes.append(("status", ticket.status, ticket_data.status))
        
        if ticket_data.priority is not None and ticket_data.priority != ticket.priority:
            update_data["priority"] = ticket_data.priority
            changes.append(("priority", ticket.priority, ticket_data.priority))
        
        if ticket_data.category is not None and ticket_data.category != ticket.category:
            update_data["category"] = ticket_data.category
            changes.append(("category", ticket.category or "", ticket_data.category))
        
        if ticket_data.tags is not None and ticket_data.tags != ticket.tags:
            update_data["tags"] = ticket_data.tags
            changes.append(("tags", ticket.tags or "", ticket_data.tags))
        
        if ticket_data.due_date is not None:
            old_due = ticket.dueDate.isoformat() if ticket.dueDate else None
            new_due = ticket_data.due_date.isoformat() if ticket_data.due_date else None
            if old_due != new_due:
                update_data["dueDate"] = ticket_data.due_date
                changes.append(("due_date", old_due or "None", new_due or "None"))
        
        if ticket_data.assigned_to is not None:
            # Get current assignees
            current_assignees = await db.ticketassignee.find_many(where={"ticketId": ticket_id})
            current_assignee_ids = [assignee.userId for assignee in current_assignees]
            
            # Check if assignees have changed
            if set(ticket_data.assigned_to) != set(current_assignee_ids):
                # Remove all current assignees
                await db.ticketassignee.delete_many(where={"ticketId": ticket_id})
                
                # Add new assignees
                for user_id in ticket_data.assigned_to:
                    await db.ticketassignee.create(
                        data={
                            "ticketId": ticket_id,
                            "userId": user_id
                        }
                    )
                
                old_assignees = [assignee.user.fullName for assignee in current_assignees] if current_assignees else ["Unassigned"]
                new_assignees = [f"User {user_id}" for user_id in ticket_data.assigned_to]  # Simplified for now
                changes.append(("assigned_to", ", ".join(old_assignees), ", ".join(new_assignees)))
        
        # Update ticket
        updated_ticket = await db.ticket.update(
            where={"id": ticket_id},
            data=update_data,
            include={
                "createdBy": True,
                "assignees": {
                    "include": {
                        "user": True
                    }
                },
                "workspace": True,
                "comments": {
                    "include": {"user": True}
                },
                "attachments": True
            }
        )
        
        # Create history entries for all changes
        for field, old_value, new_value in changes:
            action = "field_changed"
            if field == "status":
                action = "status_changed"
            elif field == "priority":
                action = "priority_changed"
            elif field == "assigned_to":
                action = "assigned"
            
            description = f"{field.replace('_', ' ').title()} changed from '{old_value}' to '{new_value}'"
            if field == "assigned_to":
                description = f"Ticket assigned to new user"
            
            # History tracking disabled - tickethistory model not available
        
        # Build assignee data
        assignee_ids = [assignee.userId for assignee in updated_ticket.assignees]
        assignee_names = [assignee.user.fullName or assignee.user.email for assignee in updated_ticket.assignees]
        assignee_avatars = [assignee.user.avatarUrl or "" for assignee in updated_ticket.assignees]
        
        return TicketResponse(
            id=updated_ticket.id,
            title=updated_ticket.title,
            description=updated_ticket.description,
            status=updated_ticket.status,
            priority=updated_ticket.priority,
            category=updated_ticket.category,
            tags=updated_ticket.tags,
            due_date=updated_ticket.dueDate.isoformat() if updated_ticket.dueDate else None,
            created_by=updated_ticket.createdById,
            creator_name=updated_ticket.createdBy.fullName or updated_ticket.createdBy.email,
            creator_avatar=updated_ticket.createdBy.avatarUrl or "",
            assigned_to=assignee_ids,
            assignee_names=assignee_names,
            assignee_avatars=assignee_avatars,
            workspace_id=updated_ticket.workspaceId,
            workspace_name=updated_ticket.workspace.name,
            completed_at=updated_ticket.completedAt.isoformat() if updated_ticket.completedAt else None,
            is_overdue=updated_ticket.isOverdue,
            created_at=updated_ticket.createdAt.isoformat(),
            updated_at=updated_ticket.updatedAt.isoformat(),
            comments=[
                TicketCommentResponse(
                    id=comment.id,
                    ticket_id=comment.ticketId,
                    user_id=comment.userId,
                    user_name=comment.user.fullName or comment.user.email,
                    user_avatar=comment.user.avatarUrl or "",
                    content=comment.content,
                    is_internal=comment.isInternal,
                    created_at=comment.createdAt.isoformat(),
                    updated_at=comment.updatedAt.isoformat()
                )
                for comment in updated_ticket.comments
            ],
            attachments=[
                {
                    "id": attachment.id,
                    "filename": attachment.filename,
                    "original_filename": attachment.originalFilename,
                    "file_size": attachment.fileSize,
                    "mime_type": attachment.mimeType,
                    "file_url": attachment.fileUrl,
                    "created_at": attachment.createdAt.isoformat()
                }
                for attachment in updated_ticket.attachments
            ],
            history=[]
        )
        
        # Send system bot notification if status changed
        if ticket_data.status is not None and ticket_data.status != ticket.status:
            try:
                system_bot = SystemBotService(db)
                await system_bot.post_ticket_status_update(
                    ticket_id=ticket_id,
                    old_status=ticket.status,
                    new_status=ticket_data.status,
                    user_name=current_user.get("full_name", "Unknown User")
                )
            except Exception as e:
                logger.error(f"Failed to send system bot notification: {str(e)}")
    
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in update_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in update_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.delete("/{ticket_id}")
async def delete_ticket(
    ticket_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete a ticket."""
    try:
        # Get existing ticket
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={"workspace": True}
        )

        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )

        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this ticket"
            )

        # Check if user is the creator or assignee
        is_creator = ticket.createdById == current_user["user_id"]
        is_assignee = await db.ticketassignee.find_first(
            where={
                "ticketId": ticket_id,
                "userId": current_user["user_id"]
            }
        )
        
        if not is_creator and not is_assignee:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the ticket creator or assigned users can delete this ticket"
            )

        # Delete ticket (cascade will handle related records)
        await db.ticket.delete(where={"id": ticket_id})

        return {"message": "Ticket deleted successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in delete_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in delete_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{ticket_id}/comments", response_model=TicketCommentResponse)
async def add_ticket_comment(
    ticket_id: str,
    comment_data: TicketCommentCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Add a comment to a ticket."""
    try:
        # Get existing ticket
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={"workspace": True}
        )
        
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )
        
        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this ticket"
            )
        
        # Create comment
        comment = await db.ticketcomment.create(
            data={
                "ticketId": ticket_id,
                "userId": current_user["user_id"],
                "content": comment_data.content,
                "isInternal": comment_data.is_internal
            },
            include={"user": True}
        )
        
        # Send notification to ticket author
        try:
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            await notification_service.notify_ticket_comment(
                ticket_id=ticket_id,
                comment_author_id=current_user["user_id"],
                comment_content=comment_data.content
            )
        except Exception as e:
            logger.error("Failed to send ticket comment notification", error=str(e), ticket_id=ticket_id)
        
        return TicketCommentResponse(
            id=comment.id,
            ticket_id=comment.ticketId,
            user_id=comment.userId,
            user_name=comment.user.fullName or comment.user.email,
            user_avatar=comment.user.avatarUrl or "",
            content=comment.content,
            is_internal=comment.isInternal,
            created_at=comment.createdAt.isoformat(),
            updated_at=comment.updatedAt.isoformat()
        )
    
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in add_ticket_comment: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in add_ticket_comment: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{ticket_id}/acknowledge")
async def acknowledge_ticket(
    ticket_id: str,
    data: TicketAcknowledge,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Acknowledge a ticket (change status to in_progress)."""
    try:
        # Get existing ticket
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={"workspace": True}
        )
        
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )
        
        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this ticket"
            )
        
        # Check if user is the creator or an assignee
        is_creator = ticket.createdById == current_user["user_id"]
        is_assignee = await db.ticketassignee.find_first(
            where={
                "ticketId": ticket_id,
                "userId": current_user["user_id"]
            }
        )
        
        if not is_creator and not is_assignee:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the ticket creator or assigned users can acknowledge this ticket"
            )
        
        # Update ticket status
        await db.ticket.update(
            where={"id": ticket_id},
            data={"status": "in_progress"}
        )
        
        # Send notification to ticket author
        try:
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            await notification_service.notify_ticket_status_change(
                ticket_id=ticket_id,
                old_status="pending",
                new_status="in_progress",
                changed_by_id=current_user["user_id"]
            )
        except Exception as e:
            logger.error("Failed to send ticket status change notification", error=str(e), ticket_id=ticket_id)
        
        # History tracking disabled - tickethistory model not available
        
        # Add comment if provided
        if data.comment:
            await db.ticketcomment.create(
                data={
                    "ticketId": ticket_id,
                    "userId": current_user["user_id"],
                    "content": data.comment,
                    "isInternal": False
                }
            )
        
        return {"message": "Ticket acknowledged successfully"}
    
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in acknowledge_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in acknowledge_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{ticket_id}/submit")
async def submit_ticket(
    ticket_id: str,
    data: TicketSubmit,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Submit a ticket for approval."""
    try:
        # Get existing ticket
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={"workspace": True}
        )
        
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )
        
        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this ticket"
            )
        
        # Check if user is the creator or an assignee
        is_creator = ticket.createdById == current_user["user_id"]
        is_assignee = await db.ticketassignee.find_first(
            where={
                "ticketId": ticket_id,
                "userId": current_user["user_id"]
            }
        )
        
        if not is_creator and not is_assignee:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the ticket creator or assigned users can submit this ticket"
            )
        
        # Update ticket status
        await db.ticket.update(
            where={"id": ticket_id},
            data={"status": "submitted"}
        )
        
        # History tracking disabled - tickethistory model not available
        
        # Add comment if provided
        if data.comment:
            await db.ticketcomment.create(
                data={
                    "ticketId": ticket_id,
                    "userId": current_user["user_id"],
                    "content": data.comment,
                    "isInternal": False
                }
            )
        
        return {"message": "Ticket submitted successfully"}
    
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in submit_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in submit_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{ticket_id}/approve")
async def approve_ticket(
    ticket_id: str,
    data: TicketApprove,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Approve a ticket."""
    try:
        # Get existing ticket
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={"workspace": True}
        )
        
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )
        
        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this ticket"
            )
        

        # Update ticket status and completion date
        await db.ticket.update(
            where={"id": ticket_id},
            data={
                "status": "approved",
                "completedAt": datetime.utcnow()
            }
        )
        
        # Send notification to ticket author
        try:
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            await notification_service.notify_ticket_status_change(
                ticket_id=ticket_id,
                old_status=ticket.status,
                new_status="approved",
                changed_by_id=current_user["user_id"]
            )
        except Exception as e:
            logger.error("Failed to send ticket approval notification", error=str(e), ticket_id=ticket_id)
        
        # History tracking disabled - tickethistory model not available
        
        # Add comment if provided
        if data.comment:
            await db.ticketcomment.create(
                data={
                    "ticketId": ticket_id,
                    "userId": current_user["user_id"],
                    "content": data.comment,
                    "isInternal": False
                }
            )
        
        return {"message": "Ticket approved successfully"}
    
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in approve_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in approve_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{ticket_id}/reject")
async def reject_ticket(
    ticket_id: str,
    data: TicketReject,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Reject a ticket."""
    try:
        # Get existing ticket
        ticket = await db.ticket.find_unique(
            where={"id": ticket_id},
            include={"workspace": True}
        )
        
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )
        
        # Check if user has access to this ticket's workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": ticket.workspaceId,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this ticket"
            )
        
        # Update ticket status
        await db.ticket.update(
            where={"id": ticket_id},
            data={"status": "rejected"}
        )
        
        # Send notification to ticket author
        try:
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            await notification_service.notify_ticket_status_change(
                ticket_id=ticket_id,
                old_status=ticket.status,
                new_status="rejected",
                changed_by_id=current_user["user_id"]
            )
        except Exception as e:
            logger.error("Failed to send ticket rejection notification", error=str(e), ticket_id=ticket_id)
        
        # History tracking disabled - tickethistory model not available
        
        # Add rejection comment
        rejection_comment = f"Rejected: {data.reason}"
        if data.comment:
            rejection_comment += f"\n\nAdditional comment: {data.comment}"
        
        await db.ticketcomment.create(
            data={
                "ticketId": ticket_id,
                "userId": current_user["user_id"],
                "content": rejection_comment,
                "isInternal": False
            }
        )
        
        return {"message": "Ticket rejected successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in reject_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in reject_ticket: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/dashboard/{workspace_id}", response_model=TicketDashboardResponse)
async def get_ticket_dashboard(
    workspace_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get ticket dashboard data for a workspace."""
    try:
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": workspace_id,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )

        # Get ticket statistics
        total = await db.ticket.count(where={"workspaceId": workspace_id})
        pending = await db.ticket.count(where={"workspaceId": workspace_id, "status": "pending"})
        in_progress = await db.ticket.count(where={"workspaceId": workspace_id, "status": "in_progress"})
        submitted = await db.ticket.count(where={"workspaceId": workspace_id, "status": "submitted"})
        approved = await db.ticket.count(where={"workspaceId": workspace_id, "status": "approved"})
        rejected = await db.ticket.count(where={"workspaceId": workspace_id, "status": "rejected"})
        cancelled = await db.ticket.count(where={"workspaceId": workspace_id, "status": "cancelled"})
        overdue = await db.ticket.count(where={"workspaceId": workspace_id, "isOverdue": True})

        # Get priority breakdown
        by_priority = {}
        for priority in ["low", "medium", "high", "urgent"]:
            count = await db.ticket.count(where={"workspaceId": workspace_id, "priority": priority})
            by_priority[priority] = count

        # Get category breakdown
        categories = await db.ticket.find_many(
            where={"workspaceId": workspace_id, "category": {"not": None}},
            select={"category": True}
        )
        by_category = {}
        for ticket in categories:
            if ticket.category:
                by_category[ticket.category] = by_category.get(ticket.category, 0) + 1

        # Get recent tickets
        recent_tickets = await db.ticket.find_many(
            where={"workspaceId": workspace_id},
            include={"createdBy": True, "assignees": {"include": {"user": True}}},
            order={"createdAt": "desc"},
            take=10
        )

        # Get user's tickets
        my_tickets = await db.ticket.find_many(
            where={"workspaceId": workspace_id, "createdById": current_user["user_id"]},
            include={"createdBy": True, "assignees": {"include": {"user": True}}},
            order={"createdAt": "desc"},
            take=20
        )

        # Get overdue tickets
        overdue_tickets = await db.ticket.find_many(
            where={"workspaceId": workspace_id, "isOverdue": True},
            include={"createdBy": True, "assignees": {"include": {"user": True}}},
            order={"dueDate": "asc"}
        )

        return TicketDashboardResponse(
            stats={
                "total": total,
                "pending": pending,
                "in_progress": in_progress,
                "submitted": submitted,
                "approved": approved,
                "rejected": rejected,
                "cancelled": cancelled,
                "overdue": overdue,
                "by_priority": by_priority,
                "by_category": by_category
            },
            recent_tickets=[
                TicketResponse(
                    id=ticket.id,
                    title=ticket.title,
                    description=ticket.description,
                    status=ticket.status,
                    priority=ticket.priority,
                    category=ticket.category,
                    tags=ticket.tags,
                    due_date=ticket.dueDate.isoformat() if ticket.dueDate else None,
                    created_by=ticket.createdById,
                    creator_name=ticket.createdBy.fullName or ticket.createdBy.email,
                    creator_avatar=ticket.createdBy.avatarUrl or "",
                    assigned_to=[assignee.userId for assignee in ticket.assignees],
                    assignee_names=[assignee.user.fullName or assignee.user.email for assignee in ticket.assignees] if ticket.assignees else [],
                    assignee_avatars=[assignee.user.avatarUrl or "" for assignee in ticket.assignees] if ticket.assignees else [],
                    workspace_id=ticket.workspaceId,
                    workspace_name="",  # Would need to join workspace
                    completed_at=ticket.completedAt.isoformat() if ticket.completedAt else None,
                    is_overdue=ticket.isOverdue,
                    created_at=ticket.createdAt.isoformat(),
                    updated_at=ticket.updatedAt.isoformat(),
                    comments=[],
                    attachments=[],
                    history=[]
                )
                for ticket in recent_tickets
            ],
            my_tickets=[
                TicketResponse(
                    id=ticket.id,
                    title=ticket.title,
                    description=ticket.description,
                    status=ticket.status,
                    priority=ticket.priority,
                    category=ticket.category,
                    tags=ticket.tags,
                    due_date=ticket.dueDate.isoformat() if ticket.dueDate else None,
                    created_by=ticket.createdById,
                    creator_name=ticket.createdBy.fullName or ticket.createdBy.email,
                    creator_avatar=ticket.createdBy.avatarUrl or "",
                    assigned_to=[assignee.userId for assignee in ticket.assignees],
                    assignee_names=[assignee.user.fullName or assignee.user.email for assignee in ticket.assignees] if ticket.assignees else [],
                    assignee_avatars=[assignee.user.avatarUrl or "" for assignee in ticket.assignees] if ticket.assignees else [],
                    workspace_id=ticket.workspaceId,
                    workspace_name="",  # Would need to join workspace
                    completed_at=ticket.completedAt.isoformat() if ticket.completedAt else None,
                    is_overdue=ticket.isOverdue,
                    created_at=ticket.createdAt.isoformat(),
                    updated_at=ticket.updatedAt.isoformat(),
                    comments=[],
                    attachments=[],
                    history=[]
                )
                for ticket in my_tickets
            ],
            overdue_tickets=[
                TicketResponse(
                    id=ticket.id,
                    title=ticket.title,
                    description=ticket.description,
                    status=ticket.status,
                    priority=ticket.priority,
                    category=ticket.category,
                    tags=ticket.tags,
                    due_date=ticket.dueDate.isoformat() if ticket.dueDate else None,
                    created_by=ticket.createdById,
                    creator_name=ticket.createdBy.fullName or ticket.createdBy.email,
                    creator_avatar=ticket.createdBy.avatarUrl or "",
                    assigned_to=[assignee.userId for assignee in ticket.assignees],
                    assignee_names=[assignee.user.fullName or assignee.user.email for assignee in ticket.assignees] if ticket.assignees else [],
                    assignee_avatars=[assignee.user.avatarUrl or "" for assignee in ticket.assignees] if ticket.assignees else [],
                    workspace_id=ticket.workspaceId,
                    workspace_name="",  # Would need to join workspace
                    completed_at=ticket.completedAt.isoformat() if ticket.completedAt else None,
                    is_overdue=ticket.isOverdue,
                    created_at=ticket.createdAt.isoformat(),
                    updated_at=ticket.updatedAt.isoformat(),
                    comments=[],
                    attachments=[],
                    history=[]
                )
                for ticket in overdue_tickets
            ]
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_ticket_dashboard: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_ticket_dashboard: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
    )