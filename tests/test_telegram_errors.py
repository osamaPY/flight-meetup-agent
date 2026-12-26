from scripts import kick_vps
from src.core import notifier


TOKEN = "123456:TEST-SECRET-TOKEN"


def test_notifier_redacts_token_on_send_error(monkeypatch, capsys):
    client = notifier.Notifier(TOKEN, "42")

    def fail(url, json, timeout):
        raise notifier.requests.ConnectionError(
            f"Max retries exceeded with url: /bot{TOKEN}/sendMessage"
        )

    monkeypatch.setattr(notifier.requests, "post", fail)
    client.send_message("hello")

    out = capsys.readouterr().out
    assert TOKEN not in out
    assert "/bot<redacted>/sendMessage" in out


def test_kick_vps_redacts_token_on_request_error(monkeypatch, capsys):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setattr(kick_vps, "load_dotenv", lambda: None)

    def fail(url, timeout):
        raise kick_vps.requests.ConnectionError(
            f"Max retries exceeded with url: /bot{TOKEN}/deleteWebhook"
        )

    monkeypatch.setattr(kick_vps.requests, "get", fail)
    kick_vps.kick_vps()

    out = capsys.readouterr().out
    assert TOKEN not in out
    assert "/bot<redacted>/deleteWebhook" in out
