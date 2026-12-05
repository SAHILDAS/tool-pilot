import time

from fastapi.testclient import TestClient
from toolpilot.api import create_app

BASE = "/api/v1"


def wait_for(client, run_id, status):
    for _ in range(150):
        response = client.get(f"{BASE}/runs/{run_id}").json()
        if response["status"] == status:
            return response
        time.sleep(0.03)
    raise AssertionError(response)


def test_graph_approval_across_application_lifespans(tmp_path):
    with TestClient(create_app(tmp_path, testing=True)) as client:
        session = client.post(BASE + "/sessions", json={"title": "Demo"}).json()
        run = client.post(
            f"{BASE}/sessions/{session['id']}/runs",
            json={"objective": "Create task: Confidential fixture", "mode": "graph"},
        ).json()
        pending = wait_for(client, run["id"], "waiting")
        assert client.delete(f"{BASE}/sessions/{session['id']}").status_code == 409
    with TestClient(create_app(tmp_path, testing=True)) as client:
        endpoint = f"{BASE}/approvals/{pending['pending']}/approve"
        assert client.post(endpoint).status_code == 202
        assert client.post(endpoint).status_code == 202
        complete = wait_for(client, run["id"], "completed")
        assert "Confidential fixture" in complete["result"]
        stream = client.get(f"{BASE}/runs/{run['id']}/events").text
        assert "approval_requested" in stream and "terminal" in stream
        cursor = next(line.split(": ")[1] for line in stream.splitlines() if line.startswith("id:"))
        replay = client.get(f"{BASE}/runs/{run['id']}/events", headers={"Last-Event-ID": cursor})
        assert f"id: {cursor}\n" not in replay.text
        sanitized = client.get(f"{BASE}/runs/{run['id']}/export")
        assert "Confidential fixture" not in sanitized.text
        assert client.delete(f"{BASE}/sessions/{session['id']}").status_code == 204


def test_local_request_boundaries(tmp_path):
    with TestClient(create_app(tmp_path, testing=True)) as client:
        assert (
            client.get(
                BASE + "/health",
                headers={"Host": "127.0.0.1:8767", "Origin": "http://127.0.0.1:8767"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                BASE + "/sessions",
                headers={"Origin": "https://foreign.invalid"},
                json={"title": "Demo"},
            ).status_code
            == 403
        )
        assert client.post(BASE + "/sessions", content=b"x" * 20000).status_code == 413
        assert client.get(BASE + "/health", headers={"Host": "foreign.invalid"}).status_code == 400
        assert client.post(BASE + "/approvals/made-up/approve").status_code == 404
        assert (
            client.post(
                BASE + "/tools/local.calculate/validate",
                json={"arguments": {"expression": "2+2", "extra": 1}},
            ).status_code
            == 422
        )


def test_limits_and_history_search(tmp_path):
    with TestClient(create_app(tmp_path, testing=True)) as client:
        session = client.post(BASE + "/sessions", json={"title": "Limits"}).json()
        endpoint = f"{BASE}/sessions/{session['id']}/runs"
        run = client.post(
            endpoint,
            json={
                "objective": "Calculate 2+3",
                "limits": {"token_cap": 512},
            },
        ).json()
        state = wait_for(client, run["id"], "limited")
        assert state["reason"] == "token_budget"
        assert len(client.get(BASE + "/runs", params={"search": "calculate"}).json()) == 1
        assert client.get(BASE + "/runs", params={"search": "products"}).json() == []
        assert (
            client.post(
                endpoint,
                json={
                    "objective": "Calculate 2+3",
                    "limits": {"iterations": 200},
                },
            ).status_code
            == 422
        )
