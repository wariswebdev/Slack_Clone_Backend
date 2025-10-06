# ─────────────────────────────────────────────────────────────
#  Inceptra™ / Abdullah007 — handcrafted component
#  Author: Abdullah (Abdullah007bajwa)
# ─────────────────────────────────────────────────────────────

"""WebSocket test script."""

import asyncio
import json
import websockets
import sys
import os

# Add the app directory to the Python path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from app.core.security import create_access_token
from app.core.config import settings


async def test_websocket():
    """Test WebSocket connection and messaging."""
    
    # Create a test token (in real scenario, you'd login first)
    test_token = create_access_token(
        data={"sub": "1", "email": "test@example.com", "role": "EMPLOYEE"}
    )
    
    # Get WebSocket URL from environment or use default
    backend_url = os.getenv("BACKEND_URL")
    backend_port = os.getenv("BACKEND_PORT")
    if not backend_port:
        raise ValueError("BACKEND_PORT environment variable is required")
    
    if not backend_url:
        raise ValueError("BACKEND_URL environment variable is required")
    
    # Convert http to ws, https to wss
    if backend_url.startswith("https://"):
        ws_url = backend_url.replace("https://", "wss://")
    else:
        ws_url = backend_url.replace("http://", "ws://")
    
    # Ensure we use the correct port from the backend URL
    if ":" not in ws_url.split("://")[1].split("/")[0]:
        # Extract host from backend_url instead of hardcoding localhost
        host = backend_url.replace("http://", "").replace("https://", "").split(":")[0]
        ws_url = ws_url.replace("://", f"://{host}:{backend_port}")
    
    uri = f"{ws_url}/ws/1?token={test_token}"
    
    try:
        async with websockets.connect(uri) as websocket:
            print("✅ Connected to WebSocket")
            
            # Test join channel
            join_message = {
                "type": "join_channel",
                "data": {"channel_id": 1}
            }
            await websocket.send(json.dumps(join_message))
            print("📤 Sent join channel message")
            
            # Listen for messages
            async for message in websocket:
                data = json.loads(message)
                print(f"📥 Received: {data}")
                
                if data.get("type") == "join_channel":
                    print("✅ Successfully joined channel")
                    
                    # Test sending a message
                    send_message = {
                        "type": "send_message",
                        "data": {
                            "channel_id": 1,
                            "content": "Hello from WebSocket test!",
                            "message_type": "text"
                        }
                    }
                    await websocket.send(json.dumps(send_message))
                    print("📤 Sent test message")
                
                elif data.get("type") == "new_message":
                    print("✅ Received new message event")
                    break
                
                elif data.get("type") == "error":
                    print(f"❌ Error: {data.get('message')}")
                    break
    
    except websockets.exceptions.ConnectionClosed:
        print("❌ WebSocket connection closed")
    except Exception as e:
        print(f"❌ Error: {e}")


if __name__ == "__main__":
    print("🧪 Testing WebSocket connection...")
    
    # Get backend URL from environment
    backend_url = os.getenv("BACKEND_URL")
    backend_port = os.getenv("BACKEND_PORT")
    if not backend_port:
        raise ValueError("BACKEND_PORT environment variable is required")
    
    if not backend_url:
        raise ValueError("BACKEND_URL environment variable is required")
    
    print(f"Make sure the backend is running on {backend_url}")
    print("And you have a channel with ID 1")
    print()
    
    asyncio.run(test_websocket())
