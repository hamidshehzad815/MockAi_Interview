"""Storage errors. Messages are safe to show to users and never contain file content."""


class StorageError(Exception):
    """Base for all storage problems."""


class InvalidId(StorageError):
    """The id doesn't look like one of ours, so it isn't used as a file name."""


class NotFound(StorageError):
    pass


class Unreadable(StorageError):
    """The file exists but is broken, fails the model checks, or uses another format."""


class InvalidSessionId(InvalidId):
    pass


class SessionNotFound(NotFound):
    pass


class SessionUnreadable(Unreadable):
    pass


class DrillNotFound(NotFound):
    pass
