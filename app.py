"""Team Desk as an ASGI app, for the container (Dockerfile):

    uvicorn app:app --host 0.0.0.0 --port 8000 \
        --proxy-headers --forwarded-allow-ips '*'

The proxy in front (Caddy, compose.yaml) ends HTTPS and
passes each request on over plain HTTP, saying in
X-Forwarded-Proto that it came in over https. Trusting
every address ('*') is right only because nothing but the
proxy can reach this port: compose.yaml publishes none.
"""
from server import SECURITY, guarded, mcp

# behind the service key, when TEAMDESK_SERVICE_KEY is set
app = guarded(mcp.streamable_http_app(transport_security=SECURITY))
