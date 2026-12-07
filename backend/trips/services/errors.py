class UpstreamError(Exception):
    """A third-party API failed in a way the user should hear about.

    `message` is safe to show in the UI; `status` is the HTTP status our API returns.
    """

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.message = message
        self.status = status
