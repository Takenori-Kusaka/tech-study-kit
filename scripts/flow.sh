#!/usr/bin/env bash
# Run Lightflow at a pinned commit (it is young and not an officially supported Google product).
#   bash scripts/flow.sh start --lightflow=flows/publish --log_id=publish-<slug> --payload='{"slug":"<slug>"}'
#   bash scripts/flow.sh status|resume|rewind --log_id=publish-<slug>
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONUTF8=1 LIGHTFLOW_STATE_DIR="${FLOW_STATE:-$(pwd -W 2>/dev/null || pwd)/.loop/flows}"
exec uvx --quiet --from "lightflow-dag @ git+https://github.com/google/lightflow@6d364198d08a123625fc8056414bf79a9ec2047d" lightflow "$@"
