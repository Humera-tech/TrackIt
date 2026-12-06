"""Base class for service errors (same style as auth_service.AuthError).

Each error has a stable, machine-readable `code` and optionally the `field`
it relates to. Extra details go in attributes. No UI text: the frontend maps
codes to messages.
"""
from __future__ import annotations


class ServiceError(Exception):
    code = "service_error"
    field: str | None = None

    def __init__(self, *args, **details):
        super().__init__(*(args or (self.code,)))
        for name, value in details.items():
            setattr(self, name, value)
        self.details = details
