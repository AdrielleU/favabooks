#!/usr/bin/env bash
# Build contract PDFs from a templates folder. Self-contained: needs only `uv`,
# not Favabooks' virtualenv. Dependencies are pinned so a rebuild produces the
# same PDFs.
#   contracts/build.sh --root DIR --verify   rebuild everything; prove the
#                                            Standard Terms are verbatim
#   contracts/build.sh --root DIR nda cloud  rebuild only matching templates
#   contracts/build.sh --root DIR --docx     also write editable Word copies
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --no-project --quiet \
  --with reportlab==5.0.1 --with python-docx==1.2.0 --with pypdf==6.21.4 \
  python -I "$here/build.py" "$@"
