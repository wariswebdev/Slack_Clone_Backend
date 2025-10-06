"""
Notifications API endpoints.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user
from app.core.error_handlers import create_success_response, APIError
from app.schemas.notification import (
    NotificationResponse, 
    NotificationListResponse, 
    MarkAsReadRequest,
    NotificationStats
)

router = APIRouter()


@router.get("/", response_model=NotificationListResponse)
async def get_notifications(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    unread_only: bool = Query(False),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get user notifications with pagination."""
    try:
        user_id = current_user["user_id"]
        
        # Build where clause
        where_clause = {"userId": user_id}
        if unread_only:
            where_clause["isRead"] = False
        
        # Get total count
        total = await db.notification.count(where=where_clause)
        
        # Get unread count
        unread_count = await db.notification.count(where={"userId": user_id, "isRead": False})
        
        # Get notifications
        notifications = await db.notification.find_many(
            where=where_clause,
            order={"createdAt": "desc"},
            skip=(page - 1) * size,
            take=size
        )
        
        notification_responses = [
            NotificationResponse(
                id=notification.id,
                userId=notification.userId,
                type=notification.type,
                title=notification.title,
                message=notification.message,
                isRead=notification.isRead,
                entityId=notification.entityId,
                entityType=notification.entityType,
                createdAt=notification.createdAt,
                readAt=notification.readAt
            )
            for notification in notifications
        ]
        
        return NotificationListResponse(
            notifications=notification_responses,
            total=total,
            unread_count=unread_count,
            page=page,
            size=size
        )
        
    except PrismaError as e:
        logger.error("Database error getting notifications", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="Failed to retrieve notifications",
            error_code="NOTIFICATION_RETRIEVAL_FAILED",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )
    except Exception as e:
        logger.error("Unexpected error getting notifications", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="An unexpected error occurred",
            error_code="UNEXPECTED_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )


@router.get("/stats", response_model=NotificationStats)
async def get_notification_stats(
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get notification statistics for user."""
    try:
        user_id = current_user["user_id"]
        
        # Get total count
        total = await db.notification.count(where={"userId": user_id})
        
        # Get unread count
        unread = await db.notification.count(where={"userId": user_id, "isRead": False})
        
        # Get count by type - simplified approach
        by_type = {}
        try:
            # Get all notifications and count by type manually
            all_notifications = await db.notification.find_many(
                where={"userId": user_id}
            )
            
            for notification in all_notifications:
                notification_type = notification.type
                by_type[notification_type] = by_type.get(notification_type, 0) + 1
        except Exception as e:
            logger.warning("Failed to get notification counts by type", error=str(e))
            by_type = {}
        
        return NotificationStats(
            total=total,
            unread=unread,
            by_type=by_type
        )
        
    except PrismaError as e:
        logger.error("Database error getting notification stats", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="Failed to retrieve notification statistics",
            error_code="NOTIFICATION_STATS_FAILED",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )
    except Exception as e:
        logger.error("Unexpected error getting notification stats", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="An unexpected error occurred",
            error_code="UNEXPECTED_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )


@router.post("/mark-read")
async def mark_notifications_read(
    request: MarkAsReadRequest,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Mark specific notifications as read."""
    try:
        user_id = current_user["user_id"]
        
        # Verify all notifications belong to the user
        notifications = await db.notification.find_many(
            where={
                "id": {"in": request.notification_ids},
                "userId": user_id
            }
        )
        
        if len(notifications) != len(request.notification_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more notifications not found"
            )
        
        # Mark as read
        from datetime import datetime
        await db.notification.update_many(
            where={
                "id": {"in": request.notification_ids},
                "userId": user_id
            },
            data={
                "isRead": True,
                "readAt": datetime.utcnow()
            }
        )
        
        return create_success_response(
            message="Notifications marked as read",
            data={"marked_count": len(request.notification_ids)}
        )
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error("Database error marking notifications as read", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="Failed to mark notifications as read",
            error_code="NOTIFICATION_MARK_READ_FAILED",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )
    except Exception as e:
        logger.error("Unexpected error marking notifications as read", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="An unexpected error occurred",
            error_code="UNEXPECTED_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )


@router.post("/mark-all-read")
async def mark_all_notifications_read(
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Mark all user notifications as read."""
    try:
        user_id = current_user["user_id"]
        
        from datetime import datetime
        result = await db.notification.update_many(
            where={
                "userId": user_id,
                "isRead": False
            },
            data={
                "isRead": True,
                "readAt": datetime.utcnow()
            }
        )
        
        return create_success_response(
            message="All notifications marked as read",
            data={"marked_count": result}
        )
        
    except PrismaError as e:
        logger.error("Database error marking all notifications as read", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="Failed to mark all notifications as read",
            error_code="NOTIFICATION_MARK_ALL_READ_FAILED",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )
    except Exception as e:
        logger.error("Unexpected error marking all notifications as read", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="An unexpected error occurred",
            error_code="UNEXPECTED_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )


@router.delete("/{notification_id}")
async def delete_notification(
    notification_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete a specific notification."""
    try:
        user_id = current_user["user_id"]
        
        # Verify notification belongs to user
        notification = await db.notification.find_first(
            where={
                "id": notification_id,
                "userId": user_id
            }
        )
        
        if not notification:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notification not found"
            )
        
        # Delete notification
        await db.notification.delete(where={"id": notification_id})
        
        return create_success_response(
            message="Notification deleted successfully"
        )
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error("Database error deleting notification", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="Failed to delete notification",
            error_code="NOTIFICATION_DELETE_FAILED",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )
    except Exception as e:
        logger.error("Unexpected error deleting notification", error=str(e), user_id=current_user["user_id"])
        raise APIError(
            message="An unexpected error occurred",
            error_code="UNEXPECTED_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again later"
        )
