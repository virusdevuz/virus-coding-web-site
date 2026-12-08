from __future__ import annotations

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateDocumentStorage(FileSystemStorage):
    """Store sensitive documents outside the public media root.

    `base_location` is read dynamically so tests and deployments can override
    `PRIVATE_MEDIA_ROOT` without recreating the storage instance. The storage
    deliberately has no public base URL; documents are served through a
    permission-checked view.
    """

    def __init__(self, **kwargs):
        kwargs.pop("location", None)
        kwargs.pop("base_url", None)
        super().__init__(location=None, base_url=None, **kwargs)

    @property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @property
    def base_url(self):
        return None

    def deconstruct(self):
        return ("apps.accounts.storage.PrivateDocumentStorage", [], {})


def private_document_storage():
    return PrivateDocumentStorage()
