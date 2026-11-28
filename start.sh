#!/bin/sh
# HTTPS on 5443 with a self-signed certificate (browser shows a one-time warning).
# HTTP on 5000 always starts, so the app opens even if the certificate step fails.
(python -c "from werkzeug.serving import make_ssl_devcert; make_ssl_devcert('/tmp/helpnow')" && \
 gunicorn -b 0.0.0.0:5443 --certfile /tmp/helpnow.crt --keyfile /tmp/helpnow.key app:app) &
exec gunicorn -b 0.0.0.0:5000 app:app
