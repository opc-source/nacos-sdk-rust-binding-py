#!/bin/bash

set -e

# Setup virtualenv:
python3 -m venv venv
# Activate venv:
source venv/bin/activate

# Install maturin:
pip install maturin

# Build bindings and install test dependencies:
maturin develop -E test

# Run e2e tests against a running Nacos server (default 127.0.0.1:8848):
pytest tests
