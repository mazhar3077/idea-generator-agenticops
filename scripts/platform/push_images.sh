#!/usr/bin/env bash
set -euo pipefail

GIT_SHA="${1:-$(git rev-parse --short HEAD)}"
REGISTRY="${REGISTRY:-localhost:5000}"
DRY_RUN="${DRY_RUN:-0}"

SERVICES=(
  gateway
  ui
  verdict-engine
  orchestrator
  profile-cache
  migrations
  tool-layer
  scouts
  knowledge-base
  ingestion
  niche-analyst
  ideation
  validators
  critic
  agenticops
  evaluation
  scoring-model
  finetune
)

for svc in "${SERVICES[@]}"; do
  src="idea-${svc}:${GIT_SHA}"
  dst="${REGISTRY}/idea-${svc}:${GIT_SHA}"
  if [[ "$DRY_RUN" == "1" ]]; then
    echo "[DRY_RUN] docker tag $src $dst && docker push $dst"
  else
    docker tag "$src" "$dst"
    docker push "$dst"
  fi
done
