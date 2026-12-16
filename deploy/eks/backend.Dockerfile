# Build from the existing backend image using just the committed tests and seed files.
ARG BASE=mara-backend:lab
FROM ${BASE}
COPY --chown=appuser:appuser backend/tests/*.py /app/tests/
COPY --chown=appuser:appuser helpers/seed.py helpers/check_local.py /app/helpers/
COPY --chown=appuser:appuser helpers/data/products.json helpers/data/users.json /app/helpers/data/
