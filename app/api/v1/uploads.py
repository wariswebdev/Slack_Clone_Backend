"""
File upload API endpoints.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import JSONResponse
from prisma import Prisma
from ...core.database import get_db
from ...core.clerk_auth import get_current_user
from ...services.file_service import file_upload_service
from ...schemas.upload import FileUploadResponse, FileUploadCreate
import structlog
import boto3
from botocore.exceptions import ClientError
from ...core.config import settings
import uuid
import os

logger = structlog.get_logger(__name__)

router = APIRouter()

# S3 client for presigned URLs
s3_client = None
if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
    try:
        s3_client = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION
        )
        logger.info("S3 client initialized for presigned URLs")
    except Exception as e:
        logger.error("Failed to initialize S3 client for presigned URLs", error=str(e))

@router.post("/presigned-url")
async def get_presigned_url(
    filename: str,
    file_size: int,
    mime_type: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get presigned URL for file upload to S3."""
    try:
        if not s3_client or not settings.S3_BUCKET_NAME:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="File upload service not configured"
            )
        
        # Validate file size (10MB limit)
        if file_size > 10 * 1024 * 1024:  # 10MB
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File size exceeds 10MB limit"
            )
        
        # Generate unique filename
        file_extension = os.path.splitext(filename)[1]
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        s3_key = f"uploads/{unique_filename}"
        
        # Generate presigned URL for PUT request
        presigned_url = s3_client.generate_presigned_url(
            'put_object',
            Params={
                'Bucket': settings.S3_BUCKET_NAME,
                'Key': s3_key,
                'ContentType': mime_type,
                'Metadata': {
                    'original_filename': filename,
                    'uploaded_by': current_user["user_id"]
                }
            },
            ExpiresIn=3600  # 1 hour
        )
        
        logger.info("Presigned URL generated", 
                   filename=filename,
                   user_id=current_user["user_id"])
        
        return {
            "upload_url": presigned_url,
            "file_id": unique_filename,  # Use unique filename as temporary ID
            "filename": unique_filename,
            "original_filename": filename,
            "file_size": file_size,
            "mime_type": mime_type
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to generate presigned URL", error=str(e), filename=filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate presigned URL"
        )

@router.post("/", response_model=FileUploadResponse)
async def upload_file(
    file: UploadFile = File(...),
    message_id: str = Form(None),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Upload a file to S3."""
    try:
        # logger.info("File upload request", 
        #            filename=file.filename,
        #            content_type=file.content_type,
        #            user_id=current_user["user_id"],
        #            message_id=message_id)
        
        # Validate file
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No filename provided"
            )
        
        # Check file size (10MB limit)
        file_content = await file.read()
        if len(file_content) > 10 * 1024 * 1024:  # 10MB
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File size exceeds 10MB limit"
            )
        
        # Upload file to S3
        file_info = await file_upload_service.upload_file(
            file_content=file_content,
            original_filename=file.filename,
            content_type=file.content_type
        )
        
        # Save file record to database
        file_record = await db.messageattachment.create(
            data={
                "messageId": message_id,
                "filename": file_info["filename"],
                "originalFilename": file_info["original_filename"],
                "fileSize": file_info["file_size"],
                "mimeType": file_info["content_type"],
                "fileUrl": file_info["file_url"]
            }
        )
        
        # logger.info("File uploaded successfully", 
        #            file_id=file_record.id,
        #            file_url=file_info["file_url"])
        
        return FileUploadResponse(
            id=file_record.id,
            filename=file_record.filename,
            originalFilename=file_record.originalFilename,
            fileSize=file_record.fileSize,
            mimeType=file_record.mimeType,
            fileUrl=file_record.fileUrl,
            createdAt=file_record.createdAt
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("File upload failed", error=str(e), filename=file.filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="File upload failed"
        )

@router.get("/{file_id}", response_model=FileUploadResponse)
async def get_file(
    file_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get file information."""
    try:
        # logger.info("Getting file info", file_id=file_id)
        
        file_record = await db.messageattachment.find_unique(
            where={"id": file_id}
        )
        
        if not file_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found"
            )
        
        return FileUploadResponse(
            id=file_record.id,
            filename=file_record.filename,
            originalFilename=file_record.originalFilename,
            fileSize=file_record.fileSize,
            mimeType=file_record.mimeType,
            fileUrl=file_record.fileUrl,
            createdAt=file_record.createdAt
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get file info", error=str(e), file_id=file_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get file info"
        )

@router.delete("/{file_id}")
async def delete_file(
    file_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete a file."""
    try:
        # logger.info("Deleting file", file_id=file_id)
        
        # Get file record
        file_record = await db.messageattachment.find_unique(
            where={"id": file_id}
        )
        
        if not file_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found"
            )
        
        # Delete from S3
        s3_key = file_record.fileUrl.split('/')[-1]  # Extract key from URL
        await file_upload_service.delete_file(s3_key)
        
        # Delete from database
        await db.messageattachment.delete(where={"id": file_id})
        
        # logger.info("File deleted successfully", file_id=file_id)
        
        return {"message": "File deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to delete file", error=str(e), file_id=file_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete file"
        )

@router.get("/", response_model=List[FileUploadResponse])
async def list_files(
    message_id: str = None,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """List files, optionally filtered by message."""
    try:
        # logger.info("Listing files", message_id=message_id, user_id=current_user["user_id"])
        
        where_clause = {}
        if message_id:
            where_clause["messageId"] = message_id
        
        files = await db.messageattachment.find_many(
            where=where_clause,
            order_by={"createdAt": "desc"}
        )
        
        return [
            FileUploadResponse(
                id=file.id,
                filename=file.filename,
                originalFilename=file.originalFilename,
                fileSize=file.fileSize,
                mimeType=file.mimeType,
                fileUrl=file.fileUrl,
                createdAt=file.createdAt
            )
            for file in files
        ]
        
    except Exception as e:
        logger.error("Failed to list files", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list files"
        )
