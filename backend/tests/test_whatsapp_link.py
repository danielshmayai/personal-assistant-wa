"""build_whatsapp_link: valid wa.me numbers, short label, WhatsApp-safe rendering."""
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _israel():
    with patch("app.config.MY_WHATSAPP_ID", "972501112222@c.us"):
        yield


def _link(**kw):
    from app.web.tools import build_whatsapp_link
    return build_whatsapp_link.invoke(kw)


@pytest.mark.parametrize("phone", ["0506096546", "050-609-6546", "+972-50-609-6546", "00972506096546"])
def test_local_and_international_numbers_become_wa_me_international(phone):
    assert "https://wa.me/972506096546)" in _link(phone=phone)


def test_message_is_encoded_and_label_uses_the_name():
    out = _link(phone="0506096546", message="נפגש ב-14:00?", name="מיטל")
    first = out.splitlines()[0]
    assert first.startswith("[💬 WhatsApp ל-מיטל](https://wa.me/972506096546?text=")
    assert " " not in first.split("](", 1)[1]


def test_garbage_number_is_rejected():
    assert _link(phone="abc").startswith("Could not parse phone number")
    assert _link(phone="12").startswith("Could not parse phone number")


def test_whatsapp_reply_turns_markdown_link_into_label_and_url():
    from app.graph.distiller import _to_whatsapp
    out = _to_whatsapp("הנה: [💬 WhatsApp ל-מיטל](https://wa.me/972506096546?text=hi)")
    assert out == "הנה: 💬 WhatsApp ל-מיטל: https://wa.me/972506096546?text=hi"


def test_parentheses_in_message_cannot_break_the_link():
    out = _link(phone="0506096546", message="ניפגש (14:00)")
    url = out.splitlines()[0].split("](", 1)[1][:-1]
    assert "(" not in url and ")" not in url
    assert url.endswith("%2814%3A00%29")
    from app.graph.distiller import _to_whatsapp
    assert _to_whatsapp("[x](https://wa.me/1?text=a(b))") == "x: https://wa.me/1?text=a(b)"
