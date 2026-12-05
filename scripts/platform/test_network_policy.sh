#!/usr/bin/env bash
set -euo pipefail

NS="${KUBE_NAMESPACE:-idea-validator}"

echo "=== NetworkPolicy Egress Isolation Test (namespace=$NS) ==="

echo "[1/3] Non-M5 pod (verdict-engine) calling internal gateway/health -> MUST SUCCEED"
kubectl exec -n "$NS" deployment/verdict-engine -- python -c "
import urllib.request
with urllib.request.urlopen('http://gateway:8000/health', timeout=5) as r:
    assert r.status == 200
    print('Internal pod-to-pod OK:', r.status, r.read().decode())
"

echo "[2/3] Non-M5 pod (verdict-engine) attempting external HTTPS -> MUST FAIL/TIMEOUT"
set +e
kubectl exec -n "$NS" deployment/verdict-engine -- python -c "
import urllib.request
try:
    with urllib.request.urlopen('https://api.github.com/zen', timeout=4) as r:
        print('UNEXPECTED_ALLOW', r.status)
        raise SystemExit(2)
except Exception as exc:
    print('BLOCKED_AS_EXPECTED:', type(exc).__name__, exc)
"
rc=$?
set -e
if [[ "$rc" -ne 0 ]]; then
  echo "FAIL: Non-M5 pod reached public internet!"
  exit 1
fi

echo "[3/3] M5 tool-layer pod attempting external HTTPS -> MUST SUCCEED"
kubectl exec -n "$NS" deployment/tool-layer -- python -c "
import urllib.request
with urllib.request.urlopen('https://api.github.com/zen', timeout=10) as r:
    assert r.status == 200
    print('M5_EGRESS_ALLOWED:', r.status, r.read().decode().strip())
"

echo "NetworkPolicy isolation check PASSED."
