"""connector.py without a network, a key or a model: what it sends."""
import time

import connector


class Reply:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def raise_for_status(self):
        assert self.status_code < 400
        return self

    def json(self):
        return self.body


def test_the_allowlist_switches_every_other_tool_off():
    ts = connector.toolset(None)
    assert ts["default_config"] == {"enabled": False}
    assert set(ts["configs"]) == {"list_tickets", "search_tickets", "get_ticket"}
    assert "tools" not in ts      # not pinned: Team Desk is asked


def test_a_pinned_list_is_sent_as_the_toolsets_tools():
    pinned = [{"name": "get_ticket", "input_schema": {"type": "object"}}]
    ts = connector.toolset(pinned)
    assert ts["tools"] == pinned
    assert ts["default_config"] == {"enabled": False}   # the allowlist still applies


def test_the_token_endpoint_is_found_through_team_desks_metadata(monkeypatch):
    asked = []

    def get(url):
        asked.append(url)
        if "protected-resource" in url:
            return Reply(200, {"authorization_servers": ["https://h/realms/r"]})
        return Reply(200, {"token_endpoint": "https://h/realms/r/token"})
    monkeypatch.setattr(connector, "TEAM_DESK", "https://h/mcp")
    monkeypatch.setattr(connector.httpx2, "get", get)
    assert connector.token_endpoint() == "https://h/realms/r/token"
    assert asked == ["https://h/.well-known/oauth-protected-resource/mcp",
                     "https://h/.well-known/oauth-authorization-server/realms/r"]


def test_a_server_without_sign_in_gets_no_token(monkeypatch):
    monkeypatch.setattr(connector.httpx2, "get", lambda url: Reply(404, {}))
    monkeypatch.setattr(connector, "_token", {"value": None, "until": 0.0})
    assert "authorization_token" not in connector.server()


def test_a_token_is_reused_until_a_minute_before_it_runs_out(monkeypatch):
    posts = []
    monkeypatch.setenv("TEAMDESK_CLIENT_ID", "id")
    monkeypatch.setenv("TEAMDESK_CLIENT_SECRET", "secret")
    monkeypatch.setattr(connector, "token_endpoint", lambda: "https://h/token")
    monkeypatch.setattr(connector, "_token", {"value": None, "until": 0.0})

    def post(url, data, auth):
        posts.append(data)
        return Reply(200, {"access_token": f"t{len(posts)}", "expires_in": 900})
    monkeypatch.setattr(connector.httpx2, "post", post)
    assert connector.token() == "t1"
    assert connector.token() == "t1"                     # still good: not asked again
    assert posts[0] == {"grant_type": "client_credentials", "scope": "mcp:tools"}
    connector._token["until"] = time.time() + 30         # under a minute left
    assert connector.token() == "t2"
