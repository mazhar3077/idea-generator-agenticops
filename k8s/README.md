# Kubernetes Deployment Guide (idea-validator)

This directory contains the Kubernetes manifests for the Idea Generator with Go/No-Go system in namespace `idea-validator`.

## Cluster Prerequisites

- Kubernetes v1.30+ (e.g., `kind` with `--disable-default-cni` or `k3s`)
- Calico CNI installed (enforces `NetworkPolicy` egress isolation)
- `kubectl` v1.30+ and `kubeconform` v0.6.7+
- Container images built and tagged with the exact commit SHA (`scripts/platform/push_images.sh`)

## Quick Bring-Up

1. Validate all manifests statically:
   ```bash
   kubeconform -strict -summary k8s/
   ```

2. Create the namespace and non-committed Secret out-of-band:
   ```bash
   kubectl apply -f k8s/namespace.yaml
   kubectl -n idea-validator create secret generic app-secrets \
     --from-literal=DATABASE_URL="postgresql+psycopg://idea_user:devpass@postgres:5432/idea_validator" \
     --from-literal=POSTGRES_PASSWORD="devpass" \
     --from-literal=JWT_SECRET="replace-with-random-secret" \
     --from-literal=HOSTED_LLM_API_KEY=""
   ```

3. Apply ConfigMaps, StatefulSets, NetworkPolicies, and Services/Deployments:
   ```bash
   kubectl apply -f k8s/configmaps/
   kubectl apply -f k8s/statefulsets/
   kubectl apply -f k8s/network-policies/
   kubectl apply -f k8s/deployments/
   kubectl apply -f k8s/ingress/
   kubectl apply -f k8s/hpa/
   kubectl apply -f k8s/cronjobs/
   ```

4. Run the database migration Job and initial KB ingestion Job:
   ```bash
   kubectl apply -f k8s/jobs/db-migrate.yaml
   kubectl wait -n idea-validator --for=condition=complete job/db-migrate --timeout=120s
   kubectl apply -f k8s/jobs/kb-initial-ingest.yaml
   ```

## Network Isolation Verification

- Non-M5 pods (`gateway`, `orchestrator`, `verdict-engine`, etc.) are blocked from arbitrary internet egress by `default-deny-egress` and `allow-dns-and-internal`.
- Only `app: tool-layer` (M5) is permitted TCP/443 outbound to public IPs (`0.0.0.0/0` minus RFC1918) via `allow-tool-layer-egress`.
- Run `bash scripts/platform/test_network_policy.sh` against a Calico-enabled cluster to verify.

## Rollout and Rollback

All Deployments use `RollingUpdate` with `maxUnavailable: 0` and `maxSurge: 1`.
Run `bash scripts/platform/demo_rollout_rollback.sh` to verify zero-downtime rollout and `kubectl rollout undo`.
