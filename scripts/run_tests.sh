#!/usr/bin/env bash
# Run the offline cleanroomsdk test suite from a /tmp copy of the repo.
#
# pytest directly on /Workspace hangs on bytecode/cache writes, so this script copies the repo
# (minus .git, docs, spikes, basic_clean_room, .build-status) to a fresh mktemp dir, installs the
# package editable with the dev extra, and runs pytest without bytecode or the cache provider.
# Only test directories that exist are passed to pytest, so it works in every build wave.
# Integration tests (marker `integration`) are excluded. Exits with pytest's exit code.
#
# Usage: scripts/run_tests.sh [extra pytest args...]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="$(mktemp -d /tmp/cleanroomsdk-tests.XXXXXX)"

EXCLUDES=(.git docs spikes basic_clean_room .build-status)

if command -v rsync >/dev/null 2>&1; then
  rsync_args=(-a)
  for e in "${EXCLUDES[@]}"; do rsync_args+=(--exclude "/${e}"); done
  rsync "${rsync_args[@]}" "${REPO_ROOT}/" "${WORK_DIR}/"
else
  # Fallback when rsync is not installed: tar with the same top-level excludes.
  tar_args=()
  for e in "${EXCLUDES[@]}"; do tar_args+=(--exclude "./${e}"); done
  (cd "${REPO_ROOT}" && tar -cf - "${tar_args[@]}" .) | (cd "${WORK_DIR}" && tar -xf -)
fi

cd "${WORK_DIR}"
echo "run_tests.sh: testing copy of ${REPO_ROOT} in ${WORK_DIR}"

export PYTHONDONTWRITEBYTECODE=1
# the customer-neutral guard (tests/contract/test_customer_neutral.py) scans the real repo, docs included
export CLEANROOMSDK_SCAN_ROOT="${CLEANROOMSDK_SCAN_ROOT:-${REPO_ROOT}}"
python -m pip install -q -e ".[dev]"

TEST_DIRS=()
for d in tests/unit tests/contract tests/golden tests/integration; do
  if [ -d "${d}" ]; then TEST_DIRS+=("${d}"); fi
done
if [ "${#TEST_DIRS[@]}" -eq 0 ]; then
  echo "run_tests.sh: no test directories found" >&2
  exit 5
fi

set +e
python -B -m pytest -q -p no:cacheprovider -m "not integration" "${TEST_DIRS[@]}" "$@"
rc=$?
set -e
echo "run_tests.sh: pytest exit code ${rc}"
exit "${rc}"
