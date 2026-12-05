# --- build: frontend + wheel ---
# Every Python package in the image is the exact version (and hash) in
# uv.lock, the same ones CI tests; --locked fails the build if uv.lock is
# out of date with pyproject.toml. Update them with `make update-constraints`.
FROM ghcr.io/astral-sh/uv:0.13.10 AS uv
FROM node:26-trixie-slim AS node
FROM python:3.15-slim-trixie AS build
# beancount has no Python 3.15 wheel yet, so it is compiled here: a C compiler
# and m4 (beancount's build brings its own flex and bison, which need m4).
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential m4 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm
WORKDIR /src
COPY . .
# .git isn't in the build context, so the version comes in as a build arg
# (PEP 440, without the leading v of the git tag), e.g. VERSION=0.1.0.
ARG VERSION=0.0.0+dev
ENV SETUPTOOLS_SCM_PRETEND_VERSION=${VERSION}
# Every download is checked against uv.lock's hashes here (--require-hashes);
# packages without a wheel for this Python (beancount) are built from their
# hash-checked source. The runtime image then installs these wheels offline.
RUN uv export --locked --no-dev --extra excel --extra ocr --no-emit-project \
      --output-file /tmp/requirements.txt \
 && pip wheel --no-cache-dir --require-hashes --no-deps \
      -r /tmp/requirements.txt --wheel-dir /wheels \
 && uv build --wheel --out-dir /wheels .

# --- runtime ---
# tesseract-ocr reads scanned tax forms (with the `ocr` extra's pypdfium2).
# `apt-get upgrade` takes Debian security fixes released since the base image
# was published (Trivy scans the image; see .github/workflows/image-scan.yml).
FROM python:3.15-slim-trixie
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends git tesseract-ocr \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /wheels /wheels
# The wheels were hash-checked (or built from hash-checked sources) above.
# pip is then removed: nothing at runtime uses it, and its vendored copies of
# urllib3, certifi, msgpack and setuptools were most of the image's Python CVEs.
RUN pip install --no-cache-dir --root-user-action ignore --no-index --no-deps \
      /wheels/*.whl \
 && pip check \
 && rm -rf /wheels \
 && pip uninstall -y --root-user-action ignore pip
RUN useradd --create-home --uid 1000 fava \
 && mkdir /books && chown fava:fava /books
# Starter books, copied on first run (see entrypoint.sh)
COPY ledger-starter /opt/favabooks/ledger-starter
COPY ledger-personal /opt/favabooks/ledger-personal
COPY ledger-template /opt/favabooks/ledger-template
COPY ledger-ai /opt/favabooks/ledger-ai
COPY docker/entrypoint.sh /usr/local/bin/favabooks-entrypoint
COPY docker/new-books.sh /usr/local/bin/favabooks-new
USER fava
RUN git config --global --add safe.directory '*'
WORKDIR /books
ENV FAVA_HOST=0.0.0.0 \
    FAVA_PORT=5000 \
    FAVABOOKS_DOCKER=1
EXPOSE 5000
# fava runs as PID 1 and has no SIGTERM handler; SIGINT stops it cleanly.
STOPSIGNAL SIGINT
CMD ["favabooks-entrypoint"]
