"""
File upload service for handling file uploads to AWS S3.
"""
import os
import uuid
import mimetypes
from typing import Optional, Dict, Any
import boto3
from botocore.exceptions import ClientError, NoCredentialsError
import structlog
from ..core.config import settings

logger = structlog.get_logger(__name__)

class FileUploadService:
    """Service for handling file uploads to AWS S3."""
    
    def __init__(self):
        self.s3_client = None
        self.bucket_name = settings.S3_BUCKET_NAME
        
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            try:
                self.s3_client = boto3.client(
                    's3',
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                    region_name=settings.AWS_REGION
                )
                logger.info("S3 client initialized successfully")
            except Exception as e:
                logger.error("Failed to initialize S3 client", error=str(e))
        else:
            logger.warning("AWS credentials not provided, file uploads will be disabled")
    
    async def upload_file(
        self, 
        file_content: bytes, 
        original_filename: str,
        content_type: Optional[str] = None,
        folder: str = "uploads"
    ) -> Dict[str, Any]:
        """
        Upload a file to S3 and return file information.
        
        Args:
            file_content: The file content as bytes
            original_filename: The original filename
            content_type: MIME type of the file
            folder: S3 folder to upload to
            
        Returns:
            Dict containing file information
        """
        if not self.s3_client or not self.bucket_name:
            raise ValueError("S3 client not configured or bucket name not set")
        
        try:
            # Generate unique filename
            file_extension = os.path.splitext(original_filename)[1]
            unique_filename = f"{uuid.uuid4()}{file_extension}"
            s3_key = f"{folder}/{unique_filename}"
            
            # Determine content type
            if not content_type:
                content_type, _ = mimetypes.guess_type(original_filename)
                if not content_type:
                    content_type = 'application/octet-stream'
            
            # Upload to S3
            logger.info("Uploading file to S3", 
                       original_filename=original_filename,
                       s3_key=s3_key,
                       content_type=content_type,
                       file_size=len(file_content))
            
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=s3_key,
                Body=file_content,
                ContentType=content_type,
                Metadata={
                    'original_filename': original_filename,
                    'uploaded_by': 'slack-clone'
                }
            )
            
            # Generate file URL
            file_url = f"https://{self.bucket_name}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}"
            
            file_info = {
                'filename': unique_filename,
                'original_filename': original_filename,
                'file_size': len(file_content),
                'content_type': content_type,
                'file_url': file_url,
                's3_key': s3_key
            }
            
            logger.info("File uploaded successfully", file_url=file_url)
            return file_info
            
        except NoCredentialsError:
            logger.error("AWS credentials not found")
            raise ValueError("AWS credentials not configured")
        except ClientError as e:
            logger.error("S3 upload failed", error=str(e), error_code=e.response['Error']['Code'])
            raise ValueError(f"S3 upload failed: {e.response['Error']['Message']}")
        except Exception as e:
            logger.error("Unexpected error during file upload", error=str(e))
            raise ValueError(f"File upload failed: {str(e)}")
    
    async def delete_file(self, s3_key: str) -> bool:
        """
        Delete a file from S3.
        
        Args:
            s3_key: The S3 key of the file to delete
            
        Returns:
            True if successful, False otherwise
        """
        if not self.s3_client or not self.bucket_name:
            logger.warning("S3 client not configured, cannot delete file")
            return False
        
        try:
            logger.info("Deleting file from S3", s3_key=s3_key)
            
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            
            logger.info("File deleted successfully", s3_key=s3_key)
            return True
            
        except ClientError as e:
            logger.error("S3 delete failed", error=str(e), s3_key=s3_key)
            return False
        except Exception as e:
            logger.error("Unexpected error during file deletion", error=str(e), s3_key=s3_key)
            return False
    
    async def get_file_info(self, s3_key: str) -> Optional[Dict[str, Any]]:
        """
        Get file information from S3.
        
        Args:
            s3_key: The S3 key of the file
            
        Returns:
            Dict containing file information or None if not found
        """
        if not self.s3_client or not self.bucket_name:
            return None
        
        try:
            response = self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            
            return {
                'file_size': response['ContentLength'],
                'content_type': response['ContentType'],
                'last_modified': response['LastModified'],
                'metadata': response.get('Metadata', {})
            }
            
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                logger.warning("File not found in S3", s3_key=s3_key)
                return None
            logger.error("Failed to get file info from S3", error=str(e), s3_key=s3_key)
            return None
        except Exception as e:
            logger.error("Unexpected error getting file info", error=str(e), s3_key=s3_key)
            return None

# Global file upload service instance
file_upload_service = FileUploadService()
