class ImportError_(Exception):  # noqa: N818  (name fixed by the milestone plan)
    """Fatal import problem. The message is German and safe to show to the user."""

    def __init__(self, message_de: str):
        super().__init__(message_de)
        self.message_de = message_de
