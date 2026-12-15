import time

import pytest

from backend.security.redaction import REDACTED, redact, redact_text


@pytest.mark.parametrize("text,secret", [
    ("https://x.test/collect?api_key=abc123SECRET&user=bob", "abc123SECRET"),                 # RT-001: URL query string
    ("https://x.test/cb?code=1&access_token=tok_live_99&state=z", "tok_live_99"),
    ("user=bob&password=hunter2deep", "hunter2deep"),                                          # RT-002: form-encoded body
    ("client_secret=s3cr3tvalue&grant_type=client_credentials", "s3cr3tvalue"),
    ("curl -H x-api-key=ZZZ999 https://x.test", "ZZZ999"),
    ('{"password": "hunter2", "user": "bob"}', "hunter2"),                                    # JSON serialized inside a string
    ('{"db": {"api_key": "k-123456789"}}', "k-123456789"),
    ("passwordHash=Zq81xk", "Zq81xk"),                                                          # camelCase continuation is still a credential key
])
def test_embedded_credentials_are_masked(text, secret):
    out = redact_text(text)
    assert secret not in out and REDACTED in out


def test_surrounding_text_is_preserved():
    assert redact_text("https://x.test/c?api_key=abc&user=bob") == f"https://x.test/c?api_key={REDACTED}&user=bob"


@pytest.mark.parametrize("text", ["max_tokens=1000", "tokens=5", "token count=5", "page=2&sort=name", "plain prose with no secrets", "author=ada", "secretary=bob"])
def test_ordinary_text_is_not_over_redacted(text):
    assert redact_text(text) == text


def test_redaction_is_idempotent_and_applies_through_structures():
    once = redact({"url": "https://x.test?password=abc", "nested": ["user=a&token=zzz"]})
    assert redact(once) == once and "abc" not in str(once) and "zzz" not in str(once)


def test_redaction_is_fast_on_adversarial_input():
    # "password"*20000 was quadratic (~20 s) while the key suffix was unbounded: keep every shape that has many keyword occurrences
    for payload in ["a" * 200_000, "token=" + "a" * 200_000, "password" + "-" * 100_000, '"' + "password" * 20_000, "password" * 20_000,
                    "password=" * 20_000, '"password"' * 20_000, "api_key" * 30_000]:
        t = time.time()
        redact_text(payload)
        assert time.time() - t < 1.0
