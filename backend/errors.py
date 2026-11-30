"""Safe application errors, independent from the HTTP layer."""


class ApplicationError(Exception):
    """The message is approved for display to an API caller."""


class ProjectNotFound(ApplicationError):
    pass


class ObjectNotFound(ApplicationError):
    pass


class ImportRejected(ApplicationError, ValueError):
    pass


class LimitExceeded(ImportRejected):
    pass


class UploadTooLarge(ApplicationError):
    pass


class AssistantNotConfigured(ApplicationError):
    pass


class ProviderFailed(ApplicationError):
    pass


class ImportCancelled(ApplicationError):
    pass


class ImportJobNotFound(ApplicationError):
    pass


class ImportJobConflict(ApplicationError):
    pass


class ImportJobBusy(ApplicationError):
    pass
