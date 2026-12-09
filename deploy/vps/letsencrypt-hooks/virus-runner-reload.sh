#!/bin/sh
set -eu

if [ "${RENEWED_LINEAGE:-}" = "/etc/letsencrypt/live/runner.virusdev.uz" ]; then
    /usr/sbin/nginx -t
    /usr/bin/systemctl reload nginx
fi
