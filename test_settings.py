#!/usr/bin/env python3
"""Test settings configuration."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    print("Testing settings configuration...")
    from app.core.config import settings
    print(f"✓ Settings loaded successfully")
    print(f"CLERK_SECRET_KEY configured: {bool(settings.CLERK_SECRET_KEY)}")
    print(f"CLERK_SECRET_KEY length: {len(settings.CLERK_SECRET_KEY) if settings.CLERK_SECRET_KEY else 0}")
    print(f"CLERK_PUBLISHABLE_KEY configured: {bool(settings.CLERK_PUBLISHABLE_KEY)}")
    print(f"DATABASE_URL configured: {bool(settings.DATABASE_URL)}")
    print(f"DEBUG: {settings.DEBUG}")
    print(f"ENVIRONMENT: {settings.ENVIRONMENT}")
except Exception as e:
    print(f"✗ Settings test failed: {e}")
    import traceback
    traceback.print_exc()
