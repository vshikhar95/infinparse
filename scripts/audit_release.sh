#!/usr/bin/env bash
# See docs/ci-cd.md. The scheduled audit remains unfiltered.
set -euo pipefail
uv audit --locked --preview-features audit-command \
  --ignore-until-fixed GHSA-rr9w-vmjp-9cg9
