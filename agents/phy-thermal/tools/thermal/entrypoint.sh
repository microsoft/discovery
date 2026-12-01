#!/bin/sh
set -eu
# Trusted executor arguments only. Case JSON is never evaluated as shell code.
exec "$@"