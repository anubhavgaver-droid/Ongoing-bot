"""Message styling: small-caps text + (expandable) block quotes. Every bot message is built with these helpers."""
import re

_LOW = "abcdefghijklmnopqrstuvwxyz"
_SMALL = "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ"
_TABLE = str.maketrans(_LOW + _LOW.upper(), _SMALL + _SMALL)
# parts that must stay untouched: <code>..</code>, any tag, HTML entities, links, {placeholders}
_KEEP = re.compile(r"(<code>.*?</code>|<[^>]+>|&#?\w+;|https?://\S+|/\w+|\{\w+\})", re.S)

def sc(text):
    """'Hello World' -> 'ʜᴇʟʟᴏ ᴡᴏʀʟᴅ' (tags, <code>, links, /commands and {placeholders} are kept as they are)"""
    return "".join(p if i % 2 else p.translate(_TABLE) for i, p in enumerate(_KEEP.split(text)))

def T(tpl, **kw):
    """small-caps template; the {values} you pass in (names, numbers, times) are inserted as they are"""
    return sc(tpl).format(**kw) if kw else sc(tpl)

def bq(text, expand=False):
    return f"<blockquote{' expandable' if expand else ''}>{text}</blockquote>"

def panel(title, body="", foot="", expand=False):
    """<b>TITLE</b> + block-quote body + small footer line"""
    out = f"<b>{sc(title)}</b>"
    if body: out += "\n\n" + bq(body, expand)
    if foot: out += "\n\n" + foot
    return out
