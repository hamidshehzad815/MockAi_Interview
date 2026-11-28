"""Storage errors. Messages are safe to show to users and never contain file content."""


class StorageError(Exception):
    """Base for all storage problems."""


class InvalidSessionId(StorageError):
    """The id doesn't look like one of ours, so it isn't used as a file name."""


class SessionNotFound(StorageError):
    pass


class SessionUnreadable(StorageError):
    """The file exists but is broken, fails the model checks, or uses another format."""
