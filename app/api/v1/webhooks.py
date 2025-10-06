"""
Clerk Webhook Handler for User Profile Synchronization
Handles user.created, user.updated, and user.deleted events from Clerk
"""

import json
import hmac
import hashlib
from typing import Dict, Any
from fastapi import APIRouter, Request, HTTPException, status, Depends
from prisma import Prisma
from app.core.database import get_db
from app.core.config import settings
from app.core.logging import logger
from app.services.user_service import user_service

router = APIRouter()

def verify_clerk_webhook_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify Clerk webhook signature."""
    try:
        expected_signature = hmac.new(
            secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).hexdigest()
        
        # Use constant-time comparison to prevent timing attacks
        return hmac.compare_digest(f"v1={expected_signature}", signature)
    except Exception as e:
        logger.error("Webhook signature verification failed", error=str(e))
        return False

@router.post("/clerk/user-updated")
async def handle_user_updated(
    request: Request,
    db: Prisma = Depends(get_db)
):
    """Handle Clerk user.updated webhook."""
    try:
        # Get raw body
        body = await request.body()
        
        # Get signature from headers
        signature = request.headers.get("svix-signature")
        if not signature:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing webhook signature"
            )
        
        # Verify webhook signature
        webhook_secret = settings.CLERK_WEBHOOK_SECRET
        if not webhook_secret:
            logger.warning("CLERK_WEBHOOK_SECRET not configured, skipping signature verification")
        elif not verify_clerk_webhook_signature(body, signature, webhook_secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature"
            )
        
        # Parse webhook payload
        try:
            webhook_data = json.loads(body.decode('utf-8'))
        except json.JSONDecodeError as e:
            logger.error("Invalid JSON in webhook payload", error=str(e))
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON payload"
            )
        
        # Extract event data
        event_type = webhook_data.get("type")
        event_data = webhook_data.get("data", {})
        
        logger.info(f"Received Clerk webhook: {event_type}", 
                   user_id=event_data.get("id"),
                   event_type=event_type)
        
        if event_type == "user.updated":
            await handle_user_profile_update(db, event_data)
        elif event_type == "user.created":
            await handle_user_created(db, event_data)
        elif event_type == "user.deleted":
            await handle_user_deleted(db, event_data)
        else:
            logger.info(f"Unhandled webhook event type: {event_type}")
            return {"status": "ignored", "reason": f"Unhandled event type: {event_type}"}
        
        return {"status": "success", "event_type": event_type}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Webhook processing failed", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook processing failed"
        )

async def handle_user_profile_update(db: Prisma, user_data: Dict[str, Any]):
    """Handle user profile update from Clerk webhook."""
    try:
        clerk_id = user_data.get("id")
        if not clerk_id:
            logger.error("No user ID in webhook data")
            return
        
        # Extract updated user information
        email_addresses = user_data.get("email_addresses", [])
        primary_email_id = user_data.get("primary_email_address_id")
        
        # Find primary email
        primary_email = None
        if primary_email_id:
            primary_email = next(
                (email["email_address"] for email in email_addresses 
                 if email.get("id") == primary_email_id),
                None
            )
        
        if not primary_email and email_addresses:
            primary_email = email_addresses[0]["email_address"]
        
        if not primary_email:
            logger.error("No email found in user update data", clerk_id=clerk_id)
            return
        
        # Extract other profile data
        first_name = user_data.get("first_name", "")
        last_name = user_data.get("last_name", "")
        full_name = f"{first_name} {last_name}".strip() if first_name or last_name else None
        username = user_data.get("username")
        image_url = user_data.get("image_url")
        
        # Find existing user
        user = await db.user.find_unique(where={"clerkId": clerk_id})
        
        if not user:
            logger.warning("User not found for profile update", clerk_id=clerk_id)
            return
        
        # Update user profile
        updated_user = await db.user.update(
            where={"id": user.id},
            data={
                "email": primary_email,
                "fullName": full_name,
                "username": username,
                "avatarUrl": image_url,
            }
        )
        
        logger.info("User profile updated via webhook", 
                   user_id=updated_user.id,
                   clerk_id=clerk_id,
                   email=primary_email)
        
        # Invalidate user cache if it exists
        await user_service.invalidate_user_cache(clerk_id)
        
    except Exception as e:
        logger.error("Failed to handle user profile update", 
                    error=str(e), 
                    clerk_id=user_data.get("id"),
                    exc_info=True)

async def handle_user_created(db: Prisma, user_data: Dict[str, Any]):
    """Handle user creation from Clerk webhook."""
    try:
        clerk_id = user_data.get("id")
        if not clerk_id:
            logger.error("No user ID in user creation data")
            return
        
        # Use user service to create user (this will handle workspace assignment)
        user = await user_service.upsert_user(db, clerk_id)
        
        logger.info("User created via webhook", 
                   user_id=user.id,
                   clerk_id=clerk_id)
        
    except Exception as e:
        logger.error("Failed to handle user creation", 
                    error=str(e), 
                    clerk_id=user_data.get("id"),
                    exc_info=True)

async def handle_user_deleted(db: Prisma, user_data: Dict[str, Any]):
    """Handle user deletion from Clerk webhook."""
    try:
        clerk_id = user_data.get("id")
        if not clerk_id:
            logger.error("No user ID in user deletion data")
            return
        
        # Find and deactivate user
        user = await db.user.find_unique(where={"clerkId": clerk_id})
        
        if user:
            # Soft delete - mark as inactive instead of hard delete
            await db.user.update(
                where={"id": user.id},
                data={"status": "offline"}  # Mark as offline
            )
            
            logger.info("User deactivated via webhook", 
                       user_id=user.id,
                       clerk_id=clerk_id)
        else:
            logger.warning("User not found for deletion", clerk_id=clerk_id)
        
        # Invalidate user cache
        await user_service.invalidate_user_cache(clerk_id)
        
    except Exception as e:
        logger.error("Failed to handle user deletion", 
                    error=str(e), 
                    clerk_id=user_data.get("id"),
                    exc_info=True)
