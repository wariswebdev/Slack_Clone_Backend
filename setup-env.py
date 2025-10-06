#!/usr/bin/env python3
"""
Environment setup script for Slack Clone Backend.
This script helps developers quickly set up their .env file.
"""

import os
import shutil
from pathlib import Path

def main():
    """Set up environment configuration."""
    print("🚀 Setting up Slack Clone Backend environment...")
    
    # Check if .env already exists
    env_file = Path(".env")
    env_example = Path(".env.example")
    
    if env_file.exists():
        print("⚠️  .env file already exists!")
        response = input("Do you want to overwrite it? (y/N): ").strip().lower()
        if response != 'y':
            print("✅ Keeping existing .env file")
            return
    
    # Copy .env.example to .env
    if env_example.exists():
        shutil.copy2(env_example, env_file)
        print("✅ Created .env file from .env.example")
    else:
        print("❌ .env.example file not found!")
        return
    
    print("\n📋 Next steps:")
    print("1. Review and update the .env file with your specific values")
    print("2. Get your Clerk keys from https://clerk.com")
    print("3. Update database credentials if needed")
    print("4. Run: docker compose up")
    print("\n🎉 Environment setup complete!")

if __name__ == "__main__":
    main()
