"""Entry point for WSGI hosts such as PythonAnywhere.

Set the SHELFPACE_* environment variables before this import runs
(see docs/DEPLOY.md). Never put real values in this file.
"""

from shelfpace.web import create_app

application = create_app()
