"""ASGI entry point: ``uvicorn apps.api.main:app``.

The application itself lives in ``cirrus.api.app`` so it ships with the
package; this module exists to match the blueprint's repository layout.
"""

from cirrus.api.app import create_app

app = create_app()
