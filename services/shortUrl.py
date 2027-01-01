from contextlib import closing
import hmac
from os import getenv
from pathlib import Path
import sqlite3

from dotenv import load_dotenv
import pyshorteners

load_dotenv()

SHORT_URL = getenv("SHORT_URL")
BITLY_TOKEN = getenv("BITLY_TOKEN")
CACHE_PATH = Path(__file__).resolve().parents[1] / ".cache" / "bitly.sqlite3"


def _cached_url(key: str):
    try:
        CACHE_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(CACHE_PATH, timeout=1)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS links (key TEXT PRIMARY KEY, short_url TEXT NOT NULL)")
            row = db.execute("SELECT short_url FROM links WHERE key = ?", (key,)).fetchone()
            return row[0] if row else None
    except (OSError, sqlite3.Error):
        # O cache é opcional. A tabela também deve funcionar sem acesso ao disco.
        return None


def _save_url(key: str, short_url: str) -> None:
    try:
        with closing(sqlite3.connect(CACHE_PATH, timeout=1)) as db, db:
            db.execute("INSERT OR REPLACE INTO links VALUES (?, ?)", (key, short_url))
    except sqlite3.Error:
        # O Bitly já respondeu. Não repetir a requisição se a gravação falhar.
        pass


def shorten_url(url: str) -> str:
    """Reutiliza a URL curta ou consulta o Bitly se houver um token."""
    if not BITLY_TOKEN or not BITLY_TOKEN.strip():
        return url

    # Cada conta tem seu próprio cache, sem gravar o token nem a URL original.
    key = hmac.digest(BITLY_TOKEN.encode(), url.encode(), "sha256").hex()
    cached = _cached_url(key)
    if cached:
        return cached

    try:
        bitly_shorten = pyshorteners.Shortener(api_key=BITLY_TOKEN)
        result = bitly_shorten.bitly.short(url)
    except ValueError as ve:
        raise ValueError("Erro! Token de acesso inválido.") from ve

    if result and result != url:
        _save_url(key, result)
    return result
