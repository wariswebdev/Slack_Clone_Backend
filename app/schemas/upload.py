"""
File upload schemas.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

class FileUploadResponse(BaseModel):
    """Response schema for file upload."""
    id: str
    filename: str
    originalFilename: str
    fileSize: int
    mimeType: str
    fileUrl: str
    createdAt: datetime

    class Config:
        from_attributes = True

class FileUploadCreate(BaseModel):
    """Schema for creating a file upload."""
    messageId: Optional[str] = None
    filename: str = Field(..., min_length=1, max_length=255)
    originalFilename: str = Field(..., min_length=1, max_length=255)
    fileSize: int = Field(..., gt=0)
    mimeType: str = Field(..., min_length=1, max_length=100)
    fileUrl: str = Field(..., min_length=1)

class FileUploadUpdate(BaseModel):
    """Schema for updating a file upload."""
    filename: Optional[str] = Field(None, min_length=1, max_length=255)
    originalFilename: Optional[str] = Field(None, min_length=1, max_length=255)
    mimeType: Optional[str] = Field(None, min_length=1, max_length=100)

class FileUploadListResponse(BaseModel):
    """Response schema for file upload list."""
    files: list[FileUploadResponse]
    total: int
    page: int
    size: int
    pages: int

    class Config:
        from_attributes = True
