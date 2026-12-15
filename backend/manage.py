#!/usr/bin/env python
"""Django's command line: `uv run python manage.py check`, `runserver`, ... (`make run` starts the real server)."""
import os
import sys

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tala.api.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
