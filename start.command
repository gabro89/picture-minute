#!/bin/sh
# Starts Picture Minute on macOS (double-click) and Linux (./start.command). On Windows use start.bat.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/python ]; then
  # 3.15 is too new: onnxruntime has no package for it yet. Change it in start.bat and install.yml too.
  for name in python3 python3.14 python3.13 python3.12 python3.11; do
    if "$name" -c "import sys; sys.exit(not (3, 11) <= sys.version_info < (3, 15))" 2>/dev/null; then
      python=$name
      break
    fi
  done
  if [ -z "$python" ]; then
    echo "Python 3.11, 3.12, 3.13 or 3.14 is needed. Get 3.14 from https://www.python.org/downloads/latest/python3.14/ or your system's package manager."
    exit 1
  fi
  echo "First start: preparing a private Python environment, this takes a few seconds..."
  if ! "$python" -m venv .venv; then
    rm -rf .venv  # half made: the next start has to try again
    echo "On Debian and Ubuntu, this may help: sudo apt install python3-venv"
    exit 1
  fi
fi

exec .venv/bin/python start.py "$@"
