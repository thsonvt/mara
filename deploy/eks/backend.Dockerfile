# Build from the existing backend image using just the committed tests and seed files.
ARG BASE=mara-backend:lab
FROM ${BASE}
COPY backend/tests/*.py /app/tests/
COPY helpers/seed.py helpers/check_local.py /app/helpers/
COPY helpers/data/products.json helpers/data/users.json /app/helpers/data/
