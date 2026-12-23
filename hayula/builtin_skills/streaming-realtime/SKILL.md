---
name: streaming-realtime
description: Implement Server-Sent Events (SSE), WebSockets, and token-streaming UI/backend patterns.
---

# Streaming & Realtime Workflow

1. **Choose Protocol:** Use SSE for unidirectional token/event streams; WebSockets for bidirectional chat/control.
2. **Backpressure & Heartbeats:** Send periodic keep-alive pings, handle client disconnects cleanly, and flush buffers.
3. **Reconnects:** Support exponential backoff and `Last-Event-ID` / sequence numbers on the client.
