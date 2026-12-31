from python.invoiceguard.models import config_from_env


def test_ollama_address_can_be_set_for_docker():
    config = config_from_env(environ={"INVOICEGUARD_OLLAMA_URL": "http://host.docker.internal:11434/"})
    assert config.provider == "ollama"
    assert config.base_url == "http://host.docker.internal:11434"


def test_the_ollama_address_is_never_used_for_the_claude_api():
    environ = {
        "INVOICEGUARD_PROVIDER": "anthropic",
        "ANTHROPIC_API_KEY": "k",
        "INVOICEGUARD_OLLAMA_URL": "http://host.docker.internal:11434",
    }
    assert config_from_env(environ=environ).base_url == "https://api.anthropic.com"


def test_an_explicit_base_url_beats_the_ollama_setting():
    environ = {"INVOICEGUARD_OLLAMA_URL": "http://host.docker.internal:11434"}
    assert config_from_env(base_url="http://localhost:9999", environ=environ).base_url == "http://localhost:9999"
