"""Turn a libpq-style DATABASE_URL into what SQLAlchemy + asyncpg can use.

The seed scripts used to rewrite ``sslmode=`` to ``ssl=``. With ``verify-full`` asyncpg then
loads ``~/.postgresql/root.crt``, which CI runners do not have, so seeding production failed
before connecting. Passing an SSL context instead verifies against the system trust store, as
``api/scripture/database.py::get_async_database_url`` does for the app.
"""

from __future__ import annotations

import ssl
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse


def asyncpg_engine_args(database_url: str) -> tuple[str, dict[str, Any]]:
    """Return ``(url, connect_args)`` for ``create_async_engine``."""
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    parsed = urlparse(database_url)
    params = parse_qs(parsed.query)
    sslmode = params.pop("sslmode", [None])[0]
    ssl_param = params.pop("ssl", [None])[0]
    sslmode = sslmode or ssl_param

    connect_args: dict[str, Any] = {}
    if sslmode in ("require", "verify-ca", "verify-full"):
        context = ssl.create_default_context()
        if sslmode == "require":  # encrypt without verifying, as libpq does
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        connect_args["ssl"] = context
    elif sslmode == "disable":
        connect_args["ssl"] = False

    return urlunparse(parsed._replace(query=urlencode(params, doseq=True))), connect_args
