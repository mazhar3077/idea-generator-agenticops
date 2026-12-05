pipeline {
    agent any

    triggers {
        pollSCM('H/5 * * * *')
    }

    parameters {
        choice(name: 'BUILD_SCOPE', choices: ['all', 'core'], description: 'Build all 18 images or core runtime subset')
        choice(name: 'DEPLOY_TARGET', choices: ['kubernetes', 'compose-smoke'], description: 'Deploy target mode')
        choice(name: 'PUSH_DRY_RUN', choices: ['0', '1'], description: 'Set 1 when registry credentials are absent')
        string(name: 'EVAL_MIN_AGREEMENT', defaultValue: '0.70', description: 'Minimum agreement threshold for Nightly Eval gate')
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
                    if [ "${BUILD_SCOPE}" = "core" ]; then
                        specs="verdict-engine:services/verdict_engine/Dockerfile ui:services/ui/Dockerfile profile-cache:services/profile_cache/Dockerfile tool-layer:services/tool_layer/Dockerfile scouts:services/scouts/Dockerfile"
                    else
                        specs="gateway:services/gateway/Dockerfile ui:services/ui/Dockerfile verdict-engine:services/verdict_engine/Dockerfile orchestrator:services/orchestrator/Dockerfile profile-cache:services/profile_cache/Dockerfile migrations:jobs/migrations/Dockerfile tool-layer:services/tool_layer/Dockerfile scouts:services/scouts/Dockerfile knowledge-base:services/knowledge_base/Dockerfile ingestion:jobs/ingestion/Dockerfile niche-analyst:services/niche_analyst/Dockerfile ideation:services/ideation/Dockerfile validators:services/validators/Dockerfile critic:services/critic/Dockerfile agenticops:services/agenticops/Dockerfile evaluation:jobs/evaluation/Dockerfile scoring-model:services/scoring_model/Dockerfile finetune:jobs/finetune/Dockerfile"
                    fi
                    for spec in $specs; do
                        name="${spec%%:*}"
                        df="${spec#*:}"
                        docker build -f "$df" -t "idea-${name}:${GIT_SHA}" .
                    done
                '''
            }
        }

        stage('Push Images') {
            steps {
                sh 'DRY_RUN="${PUSH_DRY_RUN}" bash scripts/platform/push_images.sh "${GIT_SHA}"'
            }
        }

        stage('Deploy to Kubernetes') {
            steps {
                sh '''
                    set -euo pipefail
                    if [ "${DEPLOY_TARGET}" = "compose-smoke" ]; then
                        echo "Running pre-deploy Kubernetes YAML validation + live container check"
                        python3 -c "import glob, yaml; [list(yaml.safe_load_all(open(f))) for f in glob.glob('k8s/**/*.yaml', recursive=True)]"
                        docker rm -f jenkins-verdict-smoke || true
                        docker run -d --name jenkins-verdict-smoke -p 18011:8000 "idea-verdict-engine:${GIT_SHA}"
                    else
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
                    fi
                '''
            }
        }

        stage('Smoke Test') {
            steps {
                sh '''
                    set -euo pipefail
                    if [ "${DEPLOY_TARGET}" = "compose-smoke" ]; then
                        for i in $(seq 1 20); do
                            if curl -sf http://127.0.0.1:18011/health; then break; fi
                            sleep 1
                        done
                        curl -sf http://127.0.0.1:18011/ready
                        docker rm -f jenkins-verdict-smoke || true
                    else
                        bash scripts/platform/smoke_test.sh
                    fi
                '''
            }
        }

        stage('Nightly Eval vs Baseline') {
            steps {
                sh 'EVAL_MIN_AGREEMENT="${EVAL_MIN_AGREEMENT}" bash scripts/platform/check_eval.sh'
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
