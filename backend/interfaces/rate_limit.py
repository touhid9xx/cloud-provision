"""Rate limiting for the endpoints that check credentials.

One :class:`~slowapi.Limiter` for the process, keyed by the caller's address.
The composition root attaches it to ``app.state`` so anything can inspect it,
and tests reset it between cases with ``limiter.reset()``.

The default storage is in-process memory: correct for a single worker. When
the API runs with several workers the limiter needs shared storage, which a
later stage wires to Redis.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

#: Credential guessing budget per address. Five wrong attempts a minute is
#: generous for a human and useless for a script.
LOGIN_LIMIT = "5 per 1 minute"

#: Ingestion budget per address, mirroring ``RATE_LIMIT_INGEST`` in Settings.
INGEST_LIMIT = "100 per 1 minute"

#: Execution budget per address, mirroring ``RATE_LIMIT_PROVISIONING``.
PROVISIONING_LIMIT = "5 per 1 minute"

#: Advisory budget per address (LLM calls cost money and time).
ADVISORY_LIMIT = "10 per 1 minute"

limiter = Limiter(key_func=get_remote_address)
