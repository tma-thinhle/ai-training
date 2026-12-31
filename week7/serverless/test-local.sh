#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
project="week7-serverless-test-$$"
export WEEK7_SERVERLESS_IMAGE="${1:-week7-serverless:local}"
compose=(docker compose -p "$project" -f week7/serverless/compose.yml)
test_container="$project-pytest"
cleanup() {
    docker rm -f "$test_container" >/dev/null 2>&1 || true
    "${compose[@]}" down -v
}
trap cleanup EXIT
if [[ $# -eq 0 ]]; then
    docker build --provenance=false -f week7/serverless/Dockerfile -t "$WEEK7_SERVERLESS_IMAGE" .
fi
"${compose[@]}" up -d db
docker run --rm --network "${project}_default" --entrypoint python "$WEEK7_SERVERLESS_IMAGE" -c '
import time
import urllib.error
import urllib.request
for _ in range(40):
    try:
        urllib.request.urlopen("http://db:8000", timeout=2)
    except urllib.error.HTTPError:
        break
    except (OSError, urllib.error.URLError):
        time.sleep(1)
    else:
        break
else:
    raise SystemExit("DynamoDB Local did not start.")
'
status=0
docker run --name "$test_container" --network "${project}_default" --entrypoint python \
    -e WEEK7_DDB_TEST_ENDPOINT=http://db:8000 -v "$PWD:/test:ro" -w /test \
    "$WEEK7_SERVERLESS_IMAGE" -m pytest -q -p no:cacheprovider --junitxml=/tmp/week7-serverless-tests.xml week7/serverless/tests week7/tests/test_demo_fixture.py || status=$?
if [[ -n "${WEEK7_TEST_RESULTS_DIR:-}" ]]; then
    mkdir -p "$WEEK7_TEST_RESULTS_DIR"
    docker cp "$test_container:/tmp/week7-serverless-tests.xml" "$WEEK7_TEST_RESULTS_DIR/serverless-tests.xml"
fi
exit "$status"
