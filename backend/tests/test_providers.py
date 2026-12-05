import json

import httpx
from toolpilot.providers import Ollama
from toolpilot.tools import BUILTINS


async def test_ollama_tool_contract(monkeypatch):
    client_type = httpx.AsyncClient

    def respond(request):
        data = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert data["think"] is False
        assert data["tools"][0]["function"]["name"] == "calculate"
        assert data["messages"][-1]["role"] == "user"
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": "",
                    "thinking": "private provider field",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "function": {"name": "calculate", "arguments": {"expression": "2 + 3"}},
                        }
                    ],
                },
                "prompt_eval_count": 100,
                "eval_count": 20,
            },
        )

    def make_client(**kwargs):
        return client_type(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr("toolpilot.providers.httpx.AsyncClient", make_client)
    reply = await Ollama("fake").generate(
        {
            "context": [],
            "transcript": [],
            "objective": "Calculate 2 + 3",
            "output_cap": 512,
            "input_cap": 8192,
        },
        BUILTINS,
    )
    assert reply.calls == [
        {
            "tool": "local.calculate",
            "alias": "calculate",
            "provider_call_id": "call_1",
            "arguments": {"expression": "2 + 3"},
        }
    ]
    assert reply.text == ""
    assert (reply.input_tokens, reply.output_tokens) == (100, 20)
