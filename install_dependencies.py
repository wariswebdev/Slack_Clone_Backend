#!/usr/bin/env python3
"""
Install required dependencies for the Clerk migration.
Run this script to install all necessary packages.
"""

import subprocess
import sys
import os

def run_command(command, description):
    """Run a command and handle errors."""
    print(f"🔄 {description}...")
    try:
        result = subprocess.run(command, shell=True, check=True, capture_output=True, text=True)
        print(f"✅ {description} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ {description} failed:")
        print(f"   Error: {e.stderr}")
        return False

def main():
    """Install all required dependencies."""
    print("🚀 Installing Clerk Migration Dependencies")
    print("=" * 50)
    
    # Check if we're in the Backend directory
    if not os.path.exists("requirements.txt"):
        print("❌ requirements.txt not found. Please run this script from the Backend directory.")
        sys.exit(1)
    
    # Install Python dependencies
    if not run_command("pip install -r requirements.txt", "Installing Python dependencies"):
        print("❌ Failed to install Python dependencies")
        sys.exit(1)
    
    # Install Prisma CLI (if not already installed)
    if not run_command("npm install -g prisma", "Installing Prisma CLI"):
        print("⚠️  Failed to install Prisma CLI globally. You may need to install it manually.")
        print("   Run: npm install -g prisma")
    
    print("\n🎉 Dependencies installation completed!")
    print("\nNext steps:")
    print("1. Copy env.example to .env and configure your credentials")
    print("2. Run: python setup_prisma.py")
    print("3. Run: python scripts/seed_prisma.py")
    print("4. Start the server: uvicorn app.main:app --reload")

if __name__ == "__main__":
    main()
