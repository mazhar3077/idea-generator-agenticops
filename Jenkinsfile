pipeline {
    agent any

    triggers {
        pollSCM('H/5 * * * *')
    }

    environment {
        KUBE_NAMESPACE = 'idea-validator'
        REGISTRY = "${env.DOCKER_REGISTRY ?: 'localhost:5000'}"
        BASELINE_EVAL = 'eval/results/full_eval_report.json'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_SHA = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                }
                echo "Building immutable release tag: ${env.GIT_SHA}"
            }
        }

        stage('Build and Tag') {
            steps {
                sh '''
                    set -euo pipefail
                    for spec in \
                        gateway:services/gateway/Dockerfile \
                        ui:services/ui/Dockerfile \
                        verdict-engine:services/verdict_engine/Dockerfile \
                        orchestrator:services/orchestrator/Dockerfile \
                        profile-cache:services/profile_cache/Dockerfile \
                        migrations:jobs/migrations/Dockerfile \
                        tool-layer:services/tool_layer/Dockerfile \
                        scouts:services/scouts/Dockerfile \
                        knowledge-base:services/knowledge_base/Dockerfile \
                        ingestion:jobs/ingestion/Dockerfile \
                        niche-analyst:services/niche_analyst/Dockerfile \
                        ideation:services/ideation/Dockerfile \
                        validators:services/validators/Dockerfile \
                        critic:services/critic/Dockerfile \
                        agenticops:services/agenticops/Dockerfile \
                        evaluation:jobs/evaluation/Dockerfile \
                        scoring-model:services/scoring_model/Dockerfile \
                        finetune:jobs/finetune/Dockerfile
                    do
                        name="${spec%%:*}"
                        df="${spec#*:}"
                        docker build -f "$df" -t "idea-${name}:${GIT_SHA}" .
                    done
                '''
            }
        }

        stage('Push Images') {
            steps {
                sh 'bash scripts/platform/push_images.sh "${GIT_SHA}"'
            }
        }

        stage('Deploy to Kubernetes') {
            steps {
                sh '''
                    set -euo pipefail
                    kubectl apply -f k8s/namespace.yaml
                    kubectl apply -f k8s/configmaps/ -n "${KUBE_NAMESPACE}"
                    kubectl apply -f k8s/statefulsets/ -n "${KUBE_NAMESPACE}"
                    kubectl apply -f k8s/network-policies/ -n "${KUBE_NAMESPACE}"

                    tmp_dir=$(mktemp -d)
                    cp -r k8s/deployments k8s/jobs k8s/cronjobs "$tmp_dir/"
                    find "$tmp_dir" -type f -name '*.yaml' -exec sed -i "s/sha-placeholder/${GIT_SHA}/g" {} +

                    kubectl apply -f "$tmp_dir/deployments/" -n "${KUBE_NAMESPACE}"
                    kubectl apply -f k8s/ingress/ -n "${KUBE_NAMESPACE}"
                    kubectl apply -f k8s/hpa/ -n "${KUBE_NAMESPACE}"

                    kubectl rollout status deployment/verdict-engine -n "${KUBE_NAMESPACE}" --timeout=120s
                    kubectl rollout status deployment/gateway -n "${KUBE_NAMESPACE}" --timeout=120s
                    kubectl rollout status deployment/ui -n "${KUBE_NAMESPACE}" --timeout=120s
                    rm -rf "$tmp_dir"
                '''
            }
        }

        stage('Smoke Test') {
            steps {
                sh 'bash scripts/platform/smoke_test.sh'
            }
        }

        stage('Nightly Eval vs Baseline') {
            steps {
                sh 'bash scripts/platform/check_eval.sh'
            }
        }
    }

    post {
        success {
            echo "Pipeline succeeded and promoted sha=${env.GIT_SHA}"
        }
        failure {
            echo "Pipeline failed, nothing promoted (sha=${env.GIT_SHA ?: 'unknown'})"
        }
    }
}
