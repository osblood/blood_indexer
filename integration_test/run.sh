#!/usr/bin/env bash
# The installed program as a real service, under hero_proc and with the real hero_router. First: make run.
# It works in indexes named test_integration* only, and deletes those at the end.
set -euo pipefail
exec python3 "$(dirname "$0")/service.py"
