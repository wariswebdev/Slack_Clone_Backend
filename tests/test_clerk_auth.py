"""
Tests for Clerk authentication integration.
"""

import pytest
import os
from unittest.mock import Mock, patch, AsyncMock
from fastapi import HTTPException
from app.core.clerk_auth import ClerkAuth, get_current_user, get_or_create_user


class TestClerkAuth:
    """Test Clerk authentication functionality."""
    
    def setup_method(self):
        """Setup test environment."""
        self.clerk_auth = ClerkAuth()
        # Mock environment variables
        os.environ["CLERK_SECRET_KEY"] = "sk_test_mock_key"
        os.environ["CLERK_PUBLISHABLE_KEY"] = "pk_test_mock_key"
    
    @pytest.mark.asyncio
    async def test_get_jwks_success(self):
        """Test successful JWKS retrieval."""
        mock_jwks = {
            "keys": [
                {
                    "kid": "test_kid",
                    "kty": "RSA",
                    "use": "sig",
                    "n": "test_n",
                    "e": "AQAB"
                }
            ]
        }
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = Mock()
            mock_response.json.return_value = mock_jwks
            mock_response.raise_for_status.return_value = None
            mock_client.return_value.__aenter__.return_value.get.return_value = mock_response
            
            result = await self.clerk_auth.get_jwks()
            
            assert result == mock_jwks
            assert self.clerk_auth.jwks_cache == mock_jwks
    
    @pytest.mark.asyncio
    async def test_get_jwks_failure(self):
        """Test JWKS retrieval failure."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get.side_effect = Exception("Network error")
            
            with pytest.raises(HTTPException) as exc_info:
                await self.clerk_auth.get_jwks()
            
            assert exc_info.value.status_code == 503
            assert "Authentication service unavailable" in str(exc_info.value.detail)
    
    def test_get_public_key_success(self):
        """Test successful public key retrieval."""
        mock_jwks = {
            "keys": [
                {
                    "kid": "test_kid",
                    "kty": "RSA",
                    "use": "sig",
                    "n": "test_n",
                    "e": "AQAB"
                }
            ]
        }
        
        # Mock JWT token
        mock_token = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6InRlc3Rfa2lkIn0.eyJzdWIiOiJ1c2VyXzEyMyIsImVtYWlsIjoidGVzdEBleGFtcGxlLmNvbSJ9.signature"
        
        with patch("jwt.get_unverified_header") as mock_header:
            mock_header.return_value = {"kid": "test_kid"}
            
            result = self.clerk_auth.get_public_key(mock_token, mock_jwks)
            
            assert result is not None
    
    def test_get_public_key_missing_kid(self):
        """Test public key retrieval with missing key ID."""
        mock_jwks = {"keys": []}
        mock_token = "invalid.token.here"
        
        with patch("jwt.get_unverified_header") as mock_header:
            mock_header.return_value = {}
            
            with pytest.raises(HTTPException) as exc_info:
                self.clerk_auth.get_public_key(mock_token, mock_jwks)
            
            assert exc_info.value.status_code == 401
            assert "Token missing key ID" in str(exc_info.value.detail)
    
    def test_get_public_key_not_found(self):
        """Test public key retrieval when key not found."""
        mock_jwks = {"keys": []}
        mock_token = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6InRlc3Rfa2lkIn0.eyJzdWIiOiJ1c2VyXzEyMyJ9.signature"
        
        with patch("jwt.get_unverified_header") as mock_header:
            mock_header.return_value = {"kid": "nonexistent_kid"}
            
            with pytest.raises(HTTPException) as exc_info:
                self.clerk_auth.get_public_key(mock_token, mock_jwks)
            
            assert exc_info.value.status_code == 401
            assert "Key not found in JWKS" in str(exc_info.value.detail)


class TestGetOrCreateUser:
    """Test user creation and retrieval functionality."""
    
    @pytest.mark.asyncio
    async def test_get_existing_user(self):
        """Test retrieving existing user."""
        mock_user = Mock()
        mock_user.id = "user_123"
        mock_user.email = "test@example.com"
        mock_user.fullName = "Test User"
        mock_user.avatarUrl = None
        
        mock_db = AsyncMock()
        mock_db.user.find_unique.return_value = mock_user
        
        payload = {
            "sub": "user_123",
            "email": "test@example.com",
            "given_name": "Test",
            "family_name": "User"
        }
        
        result = await get_or_create_user(mock_db, payload)
        
        assert result == mock_user
        mock_db.user.find_unique.assert_called_once_with(where={"clerkId": "user_123"})
    
    @pytest.mark.asyncio
    async def test_create_new_user(self):
        """Test creating new user."""
        mock_user = Mock()
        mock_user.id = "user_456"
        mock_user.email = "new@example.com"
        mock_user.fullName = "New User"
        mock_user.avatarUrl = None
        
        mock_db = AsyncMock()
        mock_db.user.find_unique.return_value = None
        mock_db.user.create.return_value = mock_user
        
        payload = {
            "sub": "user_456",
            "email": "new@example.com",
            "given_name": "New",
            "family_name": "User",
            "picture": "https://example.com/avatar.jpg"
        }
        
        result = await get_or_create_user(mock_db, payload)
        
        assert result == mock_user
        mock_db.user.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_create_user_missing_data(self):
        """Test creating user with missing required data."""
        mock_db = AsyncMock()
        
        payload = {
            "sub": "user_789",
            # Missing email
        }
        
        with pytest.raises(HTTPException) as exc_info:
            await get_or_create_user(mock_db, payload)
        
        assert exc_info.value.status_code == 400
        assert "Invalid user data in token" in str(exc_info.value.detail)


class TestGetCurrentUser:
    """Test current user retrieval functionality."""
    
    @pytest.mark.asyncio
    async def test_get_current_user_success(self):
        """Test successful current user retrieval."""
        mock_user = Mock()
        mock_user.id = "user_123"
        mock_user.email = "test@example.com"
        mock_user.fullName = "Test User"
        mock_user.avatarUrl = None
        
        mock_db = AsyncMock()
        mock_db.user.find_unique.return_value = mock_user
        
        mock_credentials = Mock()
        mock_credentials.credentials = "valid.jwt.token"
        
        mock_payload = {
            "sub": "user_123",
            "email": "test@example.com",
            "given_name": "Test",
            "family_name": "User"
        }
        
        with patch("app.core.clerk_auth.clerk_auth.verify_token") as mock_verify:
            mock_verify.return_value = mock_payload
            
            with patch("app.core.clerk_auth.get_or_create_user") as mock_get_user:
                mock_get_user.return_value = mock_user
                
                result = await get_current_user(mock_credentials, mock_db)
                
                assert result["clerk_id"] == "user_123"
                assert result["user_id"] == "user_123"
                assert result["email"] == "test@example.com"
                assert result["full_name"] == "Test User"
    
    @pytest.mark.asyncio
    async def test_get_current_user_no_credentials(self):
        """Test current user retrieval without credentials."""
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(None, None)
        
        assert exc_info.value.status_code == 401
        assert "Authorization header required" in str(exc_info.value.detail)
    
    @pytest.mark.asyncio
    async def test_get_current_user_invalid_token(self):
        """Test current user retrieval with invalid token."""
        mock_credentials = Mock()
        mock_credentials.credentials = "invalid.token"
        
        mock_db = AsyncMock()
        
        with patch("app.core.clerk_auth.clerk_auth.verify_token") as mock_verify:
            mock_verify.side_effect = HTTPException(status_code=401, detail="Invalid token")
            
            with pytest.raises(HTTPException) as exc_info:
                await get_current_user(mock_credentials, mock_db)
            
            assert exc_info.value.status_code == 401
            assert "Invalid token" in str(exc_info.value.detail)
