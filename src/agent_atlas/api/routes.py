# Routes are defined directly in app.py for simplicity.
# This file is reserved for future route modularization
# (e.g., split into /admin, /v1, /webhooks sub-routers).
from .app import app

__all__ = ["app"]
