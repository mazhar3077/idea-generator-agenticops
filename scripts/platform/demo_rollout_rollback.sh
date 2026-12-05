#!/usr/bin/env bash
set -euo pipefail

NS="${KUBE_NAMESPACE:-idea-validator}"
DEPLOY="${1:-verdict-engine}"

echo "=== Rollout and Rollback Demo ($NS/deployment/$DEPLOY) ==="

ORIG_IMAGE=$(kubectl get deployment "$DEPLOY" -n "$NS" -o jsonpath='{.spec.template.spec.containers[0].image}')
echo "Original image: $ORIG_IMAGE"
kubectl rollout history "deployment/$DEPLOY" -n "$NS"

echo "--- Triggering faulty release (bad-release-tag) ---"
kubectl set image "deployment/$DEPLOY" "${DEPLOY}=idea-${DEPLOY}:bad-release-tag" -n "$NS"

sleep 10
echo "--- Pods during failed rollout (maxUnavailable=0 preserves ready replica) ---"
kubectl get pods -n "$NS" -l "app=$DEPLOY" -o wide

READY_COUNT=$(kubectl get deployment "$DEPLOY" -n "$NS" -o jsonpath='{.status.readyReplicas}')
if [[ "${READY_COUNT:-0}" -lt 1 ]]; then
  echo "FAIL: Ready replicas dropped below 1 during bad rollout!"
  exit 1
fi

echo "--- Rolling back via kubectl rollout undo ---"
kubectl rollout undo "deployment/$DEPLOY" -n "$NS"
kubectl rollout status "deployment/$DEPLOY" -n "$NS" --timeout=90s

CURRENT_IMAGE=$(kubectl get deployment "$DEPLOY" -n "$NS" -o jsonpath='{.spec.template.spec.containers[0].image}')
echo "Restored image: $CURRENT_IMAGE"
kubectl get pods -n "$NS" -l "app=$DEPLOY" -o wide
kubectl exec -n "$NS" "deployment/$DEPLOY" -- python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5).read().decode())"

echo "Rollout and rollback verification PASSED."
