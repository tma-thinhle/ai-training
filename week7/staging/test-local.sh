#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
project="week7-staging-tests-$$"
image="${1:-week7-reporting:staging-tests}"
compose=(docker compose -p "$project" -f week7/compose.local.yml)
trap '"${compose[@]}" down -v' EXIT
if [[ $# -eq 0 ]]; then
    docker build -f week7/Dockerfile -t "$image" .
fi
"${compose[@]}" up -d --wait db
"${compose[@]}" exec -T db createdb -U local_reporting week7_test
docker run --rm --network "${project}_default" -v "$PWD:/test:ro" -w /test \
    -e WEEK7_TEST_DATABASE_URL=postgresql://local_reporting:local_reporting@db:5432/week7_test \
    "$image" python -m pytest -q -p no:cacheprovider week7/tests
