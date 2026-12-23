#!/bin/bash
# Usage: ./dev.sh CRATE [FUNCTION-PREFIX]. Rechecks what changed, without a verdict.
cd "$(dirname "$0")" && timeout 280 bazel run "//$1:$1.dev" -- ${2:+--only "$2"} 2>&1 |
    grep -vE '^(INFO|Loading|Analyz|Comput|Target|  bazel-bin|\[|$)'
