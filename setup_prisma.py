#!/usr/bin/env python3
"""
Setup script for Prisma database migration and initialization.
"""

import os
import sys
import subprocess
import asyncio
from pathlib import Path
from dotenv import load_dotenv

def run_command(command, cwd=None):
    """Run a shell command and return the result."""
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True
        )
        print(f"✓ {command}")
        if result.stdout:
            print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ {command}")
        print(f"Error: {e.stderr}")
        return False

def setup_prisma():
    """Setup Prisma database."""
    print("🚀 Setting up Prisma database...")
    
    # Check if we're in the right directory
    if not Path("prisma/schema.prisma").exists():
        print("❌ prisma/schema.prisma not found. Make sure you're in the Backend directory.")
        return False
    
    # Install Prisma CLI if not already installed
    print("📦 Installing Prisma CLI...")
    if not run_command("pip install prisma"):
        return False
    
    # Load environment variables
    load_dotenv()
    database_url = os.getenv("DATABASE_URL", "")
    
    # Check if using Prisma Accelerate
    if database_url.startswith("prisma://"):
        print("🔗 Detected Prisma Accelerate URL")
        print("🔧 Generating Prisma client...")
        if not run_command("prisma generate"):
            return False
        print("✅ Prisma Accelerate setup complete!")
        print("ℹ️  Note: Prisma Accelerate handles migrations automatically")
        print("ℹ️  Your database is ready to use!")
        return True
    else:
        # Regular PostgreSQL setup
        print("🔧 Generating Prisma client...")
        if not run_command("prisma generate"):
            return False
        
        print("🗄️ Creating database migration...")
        if not run_command("prisma migrate dev --name init"):
            return False
        
        print("🌱 Seeding database...")
        if not run_command("prisma db seed"):
            print("⚠️  Seeding failed or no seed script found")
    
    return True

async def test_connection():
    """Test database connection."""
    print("🔍 Testing database connection...")
    try:
        from prisma import Prisma
        
        db = Prisma()
        await db.connect()
        
        # Test a simple query
        user_count = await db.user.count()
        print(f"✅ Database connection successful! Found {user_count} users.")
        
        await db.disconnect()
        return True
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False

def main():
    """Main setup function."""
    print("🔧 Slack Clone - Prisma Setup")
    print("=" * 40)
    
    # Setup Prisma
    if not setup_prisma():
        print("❌ Setup failed. Please check the errors above.")
        sys.exit(1)
    
    # Test connection
    if asyncio.run(test_connection()):
        print("🎉 Setup completed successfully!")
        print("🚀 You can now start the backend server with: uvicorn app.main:app --reload")
    else:
        print("⚠️  Setup completed but database connection test failed.")
        print("🔧 Please check your DATABASE_URL and try again.")

if __name__ == "__main__":
    main()