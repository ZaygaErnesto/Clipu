"""Shared job-control exceptions."""


class JobCancelled(Exception):
    """Raised when a render/analyze job is cancelled by the user."""
