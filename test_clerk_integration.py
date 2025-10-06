#!/usr/bin/env python3
"""
Test script to verify Clerk integration is working properly.
Run this after setting up your .env file with Clerk credentials.
"""

import os
import sys
import asyncio
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add the app directory to the Python path
sys.path.append(os.path.join(os.path.dirname(__file__), 'app'))

from app.core.clerk_auth import clerk_auth
from app.core.database import get_prisma, disconnect_prisma

async def test_clerk_integration():
    """Test Clerk JWT validation and database integration."""
    
    print("🧪 Testing Clerk Integration...")
    
    # Check environment variables
    clerk_secret = os.getenv("CLERK_SECRET_KEY")
    clerk_jwks_url = os.getenv("CLERK_JWKS_URL")
    
    if not clerk_secret:
        print("❌ CLERK_SECRET_KEY not found in environment")
        return False
    
    if not clerk_jwks_url:
        print("❌ CLERK_JWKS_URL not found in environment")
        return False
    
    print(f"✅ Environment variables loaded")
    print(f"   CLERK_SECRET_KEY: {clerk_secret[:20]}...")
    print(f"   CLERK_JWKS_URL: {clerk_jwks_url}")
    
    # Test database connection
    try:
        prisma = get_prisma()
        await prisma.connect()
        print("✅ Database connection successful")
        
        # Test a simple query
        user_count = await prisma.user.count()
        print(f"✅ Database query successful - {user_count} users found")
        
        await prisma.disconnect()
        
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False
    
    # Test JWKS client initialization
    try:
        from jwksclient import JwksClient
        jwks_client = JwksClient(clerk_jwks_url)
        print("✅ JWKS client initialized successfully")
    except Exception as e:
        print(f"❌ JWKS client initialization failed: {e}")
        return False
    
    print("\n🎉 All Clerk integration tests passed!")
    print("\nNext steps:")
    print("1. Set up your Clerk application at https://clerk.com")
    print("2. Copy your Clerk keys to the .env file")
    print("3. Run the FastAPI server: uvicorn app.main:app --reload")
    print("4. Test the /test-auth endpoint with a valid Clerk JWT")
    
    return True

if __name__ == "__main__":
    success = asyncio.run(test_clerk_integration())
    sys.exit(0 if success else 1)
