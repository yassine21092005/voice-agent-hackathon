"""HTTP / WebSocket routes. Thin: parse the request, call the agent or a service, stream the result."""

from . import campaigns, chat, command, health, speech, studio, voice

routers = [health.router, chat.router, command.router, speech.router, voice.router, studio.router, campaigns.router]
