"""Extract a structured invoice from an image with the configured model."""
import sys
from pathlib import Path

from pydantic import ValidationError

from python.invoiceguard.models import (
    RETRY_NOTE,
    BadModelOutput,
    ConfigError,
    ModelUnavailable,
    build_prompt,
    config_from_env,
    get_provider,
    media_type_for,
    parse_json_reply,
)
from python.invoiceguard.schema import Invoice


def extract_invoice(image_path, config=None, provider=None):
    """Send one invoice image to the model and return a validated Invoice.

    Raises ModelUnavailable if the service cannot be used, and BadModelOutput if
    the model never produced a reply that fits the schema.
    """
    provider = provider or get_provider(config or config_from_env())
    config = provider.config
    image = Path(image_path).read_bytes()
    media_type = media_type_for(image_path)
    schema = Invoice.model_json_schema()
    prompt = build_prompt(schema, provider.schema_in_prompt)

    last_error = "no attempt was made"
    for attempt in range(max(1, config.attempts)):
        text = prompt if attempt == 0 else prompt + RETRY_NOTE
        try:
            reply = provider.complete(image, media_type, text, schema)
            return Invoice.model_validate(parse_json_reply(reply))
        except (BadModelOutput, ValidationError) as error:
            last_error = str(error).splitlines()[0]
    raise BadModelOutput(last_error)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Extract one invoice image and print the JSON.")
    parser.add_argument("image")
    parser.add_argument("--provider", help="ollama, openai or anthropic")
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    args = parser.parse_args()

    try:
        settings = config_from_env(args.provider, args.model, args.base_url)
        print(extract_invoice(args.image, settings).model_dump_json(indent=2))
    except (ConfigError, ModelUnavailable, BadModelOutput) as error:
        sys.exit(f"Error: {error}")
