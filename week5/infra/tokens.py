"""Local token estimates for input limits and model-call reservations."""

import tiktoken


def count_tokens(text: str) -> int:
    return len(tiktoken.get_encoding("cl100k_base").encode(text, disallowed_special=()))
