"""
Token refresh utilities for frontend integration.
This file contains the logic that should be implemented in your frontend.
"""

import asyncio
import time
from typing import Optional, Callable, Dict, Any
import json

class TokenRefreshManager:
    """Manages JWT token refresh for WebSocket connections."""
    
    def __init__(self, get_new_token_callback: Callable[[], str]):
        self.get_new_token_callback = get_new_token_callback
        self.current_token: Optional[str] = None
        self.token_expires_at: Optional[float] = None
        self.refresh_threshold = 300  # Refresh 5 minutes before expiration
        
    def set_token(self, token: str, expires_at: Optional[float] = None):
        """Set the current token and its expiration time."""
        self.current_token = token
        self.token_expires_at = expires_at
        
    def is_token_expired(self) -> bool:
        """Check if the current token is expired."""
        if not self.token_expires_at:
            return False
        return time.time() >= self.token_expires_at
    
    def should_refresh_token(self) -> bool:
        """Check if token should be refreshed soon."""
        if not self.token_expires_at:
            return False
        return time.time() >= (self.token_expires_at - self.refresh_threshold)
    
    async def get_valid_token(self) -> str:
        """Get a valid token, refreshing if necessary."""
        if not self.current_token or self.is_token_expired():
            # Token is expired, get a new one
            new_token = self.get_new_token_callback()
            self.set_token(new_token)
            return new_token
        
        if self.should_refresh_token():
            # Token is about to expire, refresh proactively
            try:
                new_token = self.get_new_token_callback()
                self.set_token(new_token)
                return new_token
            except Exception as e:
                # If refresh fails, use current token
                print(f"Token refresh failed: {e}")
                return self.current_token
        
        return self.current_token

class WebSocketTokenHandler:
    """Handles WebSocket connections with automatic token refresh."""
    
    def __init__(self, token_manager: TokenRefreshManager):
        self.token_manager = token_manager
        self.websocket = None
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 5
        self.reconnect_delay = 1  # Start with 1 second delay
        
    async def connect_with_token_refresh(self, websocket_url: str, channel_id: str):
        """Connect to WebSocket with automatic token refresh."""
        try:
            # Get a valid token
            token = await self.token_manager.get_valid_token()
            
            # Connect to WebSocket
            websocket_url_with_token = f"{websocket_url}/{channel_id}?token={token}"
            # In your frontend, you would use your WebSocket library here
            # self.websocket = new WebSocket(websocket_url_with_token)
            
            self.reconnect_attempts = 0
            self.reconnect_delay = 1
            
        except Exception as e:
            print(f"WebSocket connection failed: {e}")
            await self.handle_connection_failure()
    
    async def handle_connection_failure(self):
        """Handle WebSocket connection failures with exponential backoff."""
        if self.reconnect_attempts >= self.max_reconnect_attempts:
            print("Max reconnection attempts reached")
            return
        
        self.reconnect_attempts += 1
        delay = min(self.reconnect_delay * (2 ** self.reconnect_attempts), 30)
        
        print(f"Reconnecting in {delay} seconds (attempt {self.reconnect_attempts})")
        await asyncio.sleep(delay)
        
        # Try to reconnect
        # await self.connect_with_token_refresh(websocket_url, channel_id)
    
    async def handle_token_expired(self):
        """Handle token expiration by refreshing and reconnecting."""
        print("Token expired, refreshing...")
        try:
            # Get a new token
            new_token = await self.token_manager.get_valid_token()
            
            # Reconnect with new token
            # await self.connect_with_token_refresh(websocket_url, channel_id)
            
        except Exception as e:
            print(f"Token refresh failed: {e}")
            await self.handle_connection_failure()

# Frontend Integration Example
class FrontendTokenRefresh:
    """Example implementation for frontend token refresh."""
    
    def __init__(self, clerk_client):
        self.clerk_client = clerk_client
        self.token_manager = TokenRefreshManager(self.get_new_token_from_clerk)
        
    def get_new_token_from_clerk(self) -> str:
        """Get a new token from Clerk (implement in your frontend)."""
        # This is where you would call Clerk's token refresh
        # return this.clerk_client.getToken()
        pass
    
    async def setup_websocket_with_refresh(self, websocket_url: str, channel_id: str):
        """Set up WebSocket with automatic token refresh."""
        handler = WebSocketTokenHandler(self.token_manager)
        await handler.connect_with_token_refresh(websocket_url, channel_id)
    
    def start_token_monitoring(self):
        """Start monitoring token expiration and refresh proactively."""
        async def monitor_tokens():
            while True:
                if self.token_manager.should_refresh_token():
                    try:
                        new_token = await self.token_manager.get_valid_token()
                        print("Token refreshed proactively")
                    except Exception as e:
                        print(f"Proactive token refresh failed: {e}")
                
                # Check every minute
                await asyncio.sleep(60)
        
        # Start the monitoring task
        asyncio.create_task(monitor_tokens())

# Usage example for your frontend:
"""
// In your frontend JavaScript/TypeScript:

class WebSocketManager {
    constructor(clerkClient) {
        this.clerkClient = clerkClient;
        this.tokenManager = new TokenRefreshManager(() => this.getNewToken());
        this.websocket = null;
    }
    
    getNewToken() {
        // Get fresh token from Clerk
        return this.clerkClient.getToken();
    }
    
    async connectToWebSocket(channelId) {
        try {
            const token = await this.tokenManager.getValidToken();
            const wsUrl = `wss://your-backend.com/ws/${channelId}?token=${token}`;
            
            this.websocket = new WebSocket(wsUrl);
            
            this.websocket.onopen = () => {
                console.log('WebSocket connected');
                this.startTokenMonitoring();
            };
            
            this.websocket.onerror = (error) => {
                console.error('WebSocket error:', error);
                this.handleConnectionFailure();
            };
            
            this.websocket.onclose = (event) => {
                if (event.reason === 'Token expired') {
                    this.handleTokenExpired();
                } else {
                    this.handleConnectionFailure();
                }
            };
            
        } catch (error) {
            console.error('WebSocket connection failed:', error);
        }
    }
    
    async getValidToken() {
        if (!this.tokenManager.currentToken || this.tokenManager.isTokenExpired()) {
            const newToken = this.getNewToken();
            this.tokenManager.setToken(newToken);
            return newToken;
        }
        
        if (this.tokenManager.shouldRefreshToken()) {
            try {
                const newToken = this.getNewToken();
                this.tokenManager.setToken(newToken);
                return newToken;
            } catch (error) {
                console.error('Token refresh failed:', error);
                return this.tokenManager.currentToken;
            }
        }
        
        return this.tokenManager.currentToken;
    }
    
    handleTokenExpired() {
        console.log('Token expired, refreshing...');
        this.getValidToken().then(() => {
            this.connectToWebSocket(this.currentChannelId);
        });
    }
    
    handleConnectionFailure() {
        // Implement exponential backoff
        const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 30000);
        setTimeout(() => {
            this.connectToWebSocket(this.currentChannelId);
        }, delay);
    }
    
    startTokenMonitoring() {
        setInterval(() => {
            if (this.tokenManager.shouldRefreshToken()) {
                this.getValidToken();
            }
        }, 60000); // Check every minute
    }
}
"""



