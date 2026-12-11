"""Small, dependency-free markup for WellNexa transactional messages."""

from html import escape
from urllib.parse import urlsplit


def email_html(title, copy, *, url=None, label=None, token=None, details=None, note=None):
    # All markup is ours; even configured origins and generated tokens are escaped.
    action = ""
    if url and urlsplit(url).scheme in ("http", "https"):
        action = (
            '<p style="margin:24px 0"><a style="display:inline-block;background:#155caa;color:#fff;'
            'padding:13px 20px;border-radius:8px;text-decoration:none;font-weight:bold" '
            f'href="{escape(url, quote=True)}">{escape(label or "Open WellNexa")}</a></p>'
        )
    code = (
        '<p style="background:#e8f4ff;padding:14px;border-radius:8px;font-family:monospace;'
        f'overflow-wrap:anywhere;word-break:break-all">{escape(token)}</p>' if token else ""
    )
    instructions = f'<p>{escape(details)}</p>' if details else ""
    footer = f'<p style="color:#46647b;font-size:14px">{escape(note)}</p>' if note else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width, initial-scale=1"></head><body style="margin:0;padding:24px 12px;'
        'background:#f3f8fd;color:#102e49;font-family:Arial,sans-serif">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;'
        'background:#fff;border:1px solid #cdddf0;border-radius:12px"><tr>'
        '<td style="padding:26px;text-align:left;line-height:1.55">'
        '<p style="margin:0;color:#155caa;font-size:18px;font-weight:bold">WellNexa</p>'
        f'<h1 style="font-size:25px;line-height:1.2">{escape(title)}</h1><p>{escape(copy)}</p>'
        f'{action}{code}{instructions}{footer}</td></tr></table></td></tr></table></body></html>'
    )
