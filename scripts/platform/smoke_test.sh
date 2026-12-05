#!/usr/bin/env bash
set -euo pipefail

NS="${KUBE_NAMESPACE:-idea-validator}"
GATEWAY_DEPLOY="${GATEWAY_DEPLOY:-gateway}"
VERDICT_DEPLOY="${VERDICT_DEPLOY:-verdict-engine}"

echo "=== Smoke Test (namespace=$NS) ==="

for dep in "$VERDICT_DEPLOY" "$GATEWAY_DEPLOY" profile-cache tool-layer ui; do
  if kubectl get deployment "$dep" -n "$NS" >/dev/null 2>&1; then
    kubectl rollout status "deployment/$dep" -n "$NS" --timeout=120s
  fi
done

echo "--- Probing verdict-engine /health, /ready, and /verdict ---"
kubectl exec -n "$NS" "deployment/$VERDICT_DEPLOY" -- python -c "
import json, urllib.request
for path in ('/health', '/ready'):
    with urllib.request.urlopen('http://127.0.0.1:8000' + path, timeout=5) as r:
        assert r.status == 200, f'{path} status {r.status}'
        print(path, r.read().decode())

payload = {
    'idea_id': 'smoke_01',
    'version': 1,
    'run_id': 'smoke_run_01',
    'profile': {
        'user_id': 'smoke_user',
        'skills': ['python', 'fastapi'],
        'hours_per_week': 12,
        'weeks_available': 8,
        'team_size': 1,
        'compute': 'laptop',
        'goal': 'portfolio',
        'interests': ['devtools'],
        'preferred_niche': 'devtools'
    },
    'scores': [
        {'dimension': 'demand_pain', 'score': 4.2, 'confidence': 0.85, 'evidence_ids': ['c1#0'], 'reason': 'smoke', 'rubric_version': 'demand_pain@v1', 'model': 'smoke'},
        {'dimension': 'competition', 'score': 3.5, 'confidence': 0.8, 'evidence_ids': ['c2#0'], 'reason': 'smoke', 'rubric_version': 'competition@v1', 'model': 'smoke'},
        {'dimension': 'differentiation', 'score': 4.0, 'confidence': 0.8, 'evidence_ids': ['c3#0'], 'reason': 'smoke', 'rubric_version': 'differentiation@v1', 'model': 'smoke'},
        {'dimension': 'feasibility', 'score': 4.5, 'confidence': 0.9, 'evidence_ids': ['c1#0'], 'reason': 'smoke', 'rubric_version': 'feasibility@v1', 'model': 'smoke'},
        {'dimension': 'risk', 'score': 3.8, 'confidence': 0.8, 'evidence_ids': ['c2#0'], 'reason': 'smoke', 'rubric_version': 'risk@v1', 'model': 'smoke'},
        {'dimension': 'learning', 'score': 4.6, 'confidence': 0.9, 'evidence_ids': ['c3#0'], 'reason': 'smoke', 'rubric_version': 'learning@v1', 'model': 'smoke'}
    ],
    'unique_sources': 3,
    'unique_platforms': 2,
    'estimated_effort_hours': 40.0,
    'risk_blocker': None,
    'duplicate_product': None,
    'rubrics_bundle_version': 'r1-63f0eb'
}
req = urllib.request.Request(
    'http://127.0.0.1:8000/verdict',
    data=json.dumps(payload).encode(),
    headers={'Content-Type': 'application/json'},
    method='POST'
)
with urllib.request.urlopen(req, timeout=5) as r:
    assert r.status == 200
    body = json.loads(r.read().decode())
    assert body['verdict'] == 'GO', body
    print('POST /verdict ->', body['verdict'], body['score'], body['confidence'])
"

echo "--- Probing gateway /health and /ready ---"
kubectl exec -n "$NS" "deployment/$GATEWAY_DEPLOY" -- python -c "
import urllib.request
for path in ('/health', '/ready'):
    with urllib.request.urlopen('http://127.0.0.1:8000' + path, timeout=5) as r:
        assert r.status == 200, f'{path} status {r.status}'
        print(path, r.read().decode())
"

echo "--- Probing ui /health and /ready ---"
kubectl exec -n "$NS" deployment/ui -- wget -qO- http://127.0.0.1:8080/health
kubectl exec -n "$NS" deployment/ui -- wget -qO- http://127.0.0.1:8080/ready

echo "Smoke tests passed."
