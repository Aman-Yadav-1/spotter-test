"""Test settings: an insecure dev key is fine here, never in production."""

import os

os.environ.setdefault("DJANGO_DEBUG", "1")

from .settings import *  # noqa: E402,F401,F403
