import base64
import json

import httpx
import pytest

from python.invoiceguard.extract import extract_invoice
from python.invoiceguard.models import (
    BadModelOutput,
    ConfigError,
    ModelUnavailable,
    build_prompt,
    config_from_env,
    get_provider,
    media_type_for,
    parse_json_reply,
)

INVOICE = {
    "invoice_number": "INV-015",
    "invoice_date": "2026-03-04",
    "supplier": {"name": "Acme Traders", "address": "1 Road", "state": "Delhi", "gstin": "07AABCU9603R1ZX"},
    "buyer": {"name": "Beta Retail", "address": "2 Lane", "state": "Delhi", "gstin": "07AAPFU0939F1ZP"},
    "line_items": [
        {"description": "Widget", "quantity": 2, "rate": 100.0, "tax_rate": 18, "amount": 200.0},
        {"description": "Gadget", "quantity": 1, "rate": 50.0, "tax_rate": 5, "amount": 50.0},
    ],
    "taxable_value": 250.0,
    "cgst": 19.25,
    "sgst": 19.25,
    "igst": 0.0,
    "total": 288.5,
}
IMAGE = b"fake-image-bytes"
KEY = "secret-key"


def claude_reply(text):
    return httpx.Response(200, json={"content": [{"type": "text", "text": text}]})


def run(provider, handler, tmp_path, **overrides):
    environ = {
        "INVOICEGUARD_PROVIDER": provider,
        "INVOICEGUARD_MODEL": "test-model",
        "ANTHROPIC_API_KEY": KEY,
        "OPENAI_API_KEY": KEY,
    }
    config = config_from_env(environ=environ)
    config.backoff = 0
    for name, value in overrides.items():
        setattr(config, name, value)
    image = tmp_path / "invoice.png"
    image.write_bytes(IMAGE)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return extract_invoice(image, provider=get_provider(config, client))


# ---- configuration ----

def test_default_provider_is_local_ollama():
    config = config_from_env(environ={})
    assert config.provider == "ollama"
    assert config.model == "qwen2.5vl:7b"
    assert config.base_url == "http://localhost:11434"
    assert config.retries == 1 and config.attempts == 1


def test_environment_selects_claude_and_reads_the_key():
    config = config_from_env(environ={"INVOICEGUARD_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "k"})
    assert config.provider == "anthropic"
    assert config.api_key == "k"
    assert config.model


def test_a_model_from_the_environment_is_not_used_for_another_provider():
    environ = {"INVOICEGUARD_PROVIDER": "ollama", "INVOICEGUARD_MODEL": "qwen-special"}
    config = config_from_env(provider="anthropic", environ=environ)
    assert config.model != "qwen-special"


def test_unknown_provider_is_rejected():
    with pytest.raises(ConfigError):
        config_from_env(provider="carrier-pigeon", environ={})


def test_claude_without_a_key_is_rejected():
    with pytest.raises(ConfigError):
        get_provider(config_from_env(provider="anthropic", environ={}))


def test_openai_compatible_needs_a_model_name():
    with pytest.raises(ConfigError):
        get_provider(config_from_env(provider="openai", environ={}))


# ---- helpers ----

def test_json_inside_a_code_fence_is_found():
    assert parse_json_reply('```json\n{"a": 1}\n```') == {"a": 1}


def test_json_surrounded_by_prose_is_found():
    assert parse_json_reply('Here you go: {"a": 1} Done.') == {"a": 1}


def test_reply_without_json_is_rejected():
    with pytest.raises(BadModelOutput):
        parse_json_reply("sorry, I cannot read that")


def test_media_types():
    assert media_type_for("scan.JPG") == "image/jpeg"
    with pytest.raises(ValueError):
        media_type_for("invoice.pdf")


def test_schema_is_added_to_the_prompt_only_when_asked():
    schema = {"type": "object"}
    assert "JSON Schema" not in build_prompt(schema, False)
    assert "JSON Schema" in build_prompt(schema, True)


# ---- providers ----

def test_claude_request_and_reply(tmp_path):
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), headers=request.headers, body=json.loads(request.content))
        return claude_reply(json.dumps(INVOICE))

    invoice = run("anthropic", handler, tmp_path)
    assert invoice.invoice_number == "INV-015"
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == KEY
    assert seen["headers"]["anthropic-version"]
    assert seen["body"]["model"] == "test-model"
    image_block, text_block = seen["body"]["messages"][0]["content"]
    assert image_block["source"]["data"] == base64.b64encode(IMAGE).decode()
    assert image_block["source"]["media_type"] == "image/png"
    assert "JSON Schema" in text_block["text"]


def test_openai_compatible_request_and_reply(tmp_path):
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), headers=request.headers, body=json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(INVOICE)}}]})

    invoice = run("openai", handler, tmp_path)
    assert invoice.total == 288.5
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen["headers"]["authorization"] == f"Bearer {KEY}"
    image_part = seen["body"]["messages"][0]["content"][1]
    assert image_part["image_url"]["url"].startswith("data:image/png;base64,")


def test_ollama_request_and_reply(tmp_path):
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), body=json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": json.dumps(INVOICE)}})

    invoice = run("ollama", handler, tmp_path)
    assert invoice.supplier.name == "Acme Traders"
    assert seen["url"] == "http://localhost:11434/api/chat"
    assert seen["body"]["stream"] is False
    assert seen["body"]["format"]["type"] == "object"
    assert len(seen["body"]["messages"][0]["images"]) == 1
    assert "JSON Schema" not in seen["body"]["messages"][0]["content"]


# ---- failure handling ----

def test_bad_credentials_stop_at_once_and_do_not_leak_the_key(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, json={"error": "no"})

    with pytest.raises(ModelUnavailable) as error:
        run("anthropic", handler, tmp_path)
    assert len(calls) == 1
    assert KEY not in str(error.value)


def test_temporary_server_errors_are_retried(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) == 1 else claude_reply(json.dumps(INVOICE))

    assert run("anthropic", handler, tmp_path).invoice_number == "INV-015"
    assert len(calls) == 2


def test_unreachable_service_raises_model_unavailable(tmp_path):
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ModelUnavailable):
        run("ollama", handler, tmp_path)


def test_invalid_json_is_asked_again_without_echoing_the_bad_reply(tmp_path):
    prompts = []

    def handler(request):
        prompts.append(json.loads(request.content)["messages"][0]["content"][1]["text"])
        return claude_reply("not json at all" if len(prompts) == 1 else json.dumps(INVOICE))

    assert run("anthropic", handler, tmp_path).invoice_number == "INV-015"
    assert len(prompts) == 2
    assert prompts[1] != prompts[0]
    assert "not json at all" not in prompts[1]


def test_two_unusable_replies_raise_bad_output(tmp_path):
    with pytest.raises(BadModelOutput):
        run("anthropic", lambda request: claude_reply("nope"), tmp_path)


def test_a_reply_with_the_wrong_shape_is_rejected(tmp_path):
    with pytest.raises(BadModelOutput):
        run("anthropic", lambda request: claude_reply('{"invoice_number": "X"}'), tmp_path)
