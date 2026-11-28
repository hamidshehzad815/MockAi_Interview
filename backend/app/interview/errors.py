"""Interview errors. Messages are safe to show to users and never contain answers."""


class InterviewError(Exception):
    """Base for interview problems."""


class PlanningError(InterviewError):
    """Questions for a section could not be prepared."""


class InvalidMove(InterviewError):
    """The interview can't do that in its current state (e.g. answer after closing)."""
