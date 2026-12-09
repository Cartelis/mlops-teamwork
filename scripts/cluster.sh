#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
mkdir -p .state/cluster
KUBECONFIG_FILE="$ROOT/.state/kubeconfig"
KUBECTL="$ROOT/.state/bin/kubectl"
if [ ! -x "$KUBECTL" ]; then
  bash scripts/install-tools.sh
fi
k() { "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n propaganda "$@"; }

case "${1:-status}" in
  up)
    docker info >/dev/null
    if ! kind get clusters 2>/dev/null | grep -qx propaganda; then
      kind create cluster --name propaganda --config k8s/kind-config.yaml --kubeconfig "$KUBECONFIG_FILE" --wait 120s
    else
      kind export kubeconfig --name propaganda --kubeconfig "$KUBECONFIG_FILE"
    fi
    docker build -f docker/Dockerfile.mlflow -t propaganda-mlflow:3.15.2 .
    kind load docker-image propaganda-mlflow:3.15.2 --name propaganda
    k apply -f k8s/namespace.yaml
    if ! k get secret postgres >/dev/null 2>&1; then
      if [ ! -f .state/cluster/postgres.env ]; then
        python3 - <<'PY'
import os
import secrets
from pathlib import Path
path = Path('.state/cluster/postgres.env')
path.write_text('POSTGRES_USER=mlflow\nPOSTGRES_DB=mlflow\nPOSTGRES_PASSWORD=' + secrets.token_urlsafe(32) + '\n')
os.chmod(path, 0o600)
PY
      fi
      k create secret generic postgres --from-env-file=.state/cluster/postgres.env
    fi
    if ! k get secret mlflow-auth >/dev/null 2>&1; then
      if [ ! -f .state/cluster/mlflow-auth.env ]; then
        python3 -c "import os,secrets,pathlib; p=pathlib.Path('.state/cluster/mlflow-auth.env'); p.write_text('MLFLOW_TRACKING_USERNAME=trainer\\nMLFLOW_TRACKING_PASSWORD='+secrets.token_urlsafe(24)+'\\n'); os.chmod(p,0o600)"
      fi
      k create secret generic mlflow-auth --from-env-file=.state/cluster/mlflow-auth.env
    fi
    k apply -f k8s/postgres.yaml
    k rollout status deployment/postgres --timeout=180s
    k apply -f k8s/mlflow.yaml
    k rollout restart deployment/mlflow
    k rollout status deployment/mlflow --timeout=180s
    # metrics-server (kube-system): HPA needs pod CPU; kind kubelet certs are self-signed
    "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml
    if ! "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n kube-system get deployment metrics-server -o jsonpath='{.spec.template.spec.containers[0].args}' | grep -q kubelet-insecure-tls; then
      "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n kube-system patch deployment metrics-server --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
    fi
    k get deployments,services,pvc
    ;;
  forward)
    trap 'exit 0' INT TERM
    while true; do
      k port-forward --address 127.0.0.1 service/mlflow 5002:5000 || true
      sleep 2
    done
    ;;
  train)
    # params.yaml (Git) -> ConfigMap train-params -> mounted into the Job as /app/params.yaml
    k create configmap train-params --from-file=params.yaml --dry-run=client -o yaml | k apply -f -
    k apply -f k8s/train-config.yaml
    k delete job propaganda-train --ignore-not-found
    k apply -f k8s/train-job.yaml
    for _ in $(seq 1 120); do
      state=$(k get job propaganda-train -o jsonpath='{.status.conditions[?(@.status=="True")].type}')
      case "$state" in *Complete*|*Failed*) break ;; esac
      sleep 5
    done
    k logs job/propaganda-train | grep -E '^(hpo|gate|register):' || true
    case "$state" in *Complete*) ;; *) echo "train job: ${state:-timeout}" >&2; exit 1 ;; esac
    ;;
  load)
    # Locust inside the cluster -> Service propaganda-api spreads requests over all HPA pods
    k create configmap locust-files --from-file=scripts/locustfile.py --from-file=examples/propaganda.json --dry-run=client -o yaml | k apply -f -
    k delete job propaganda-load --ignore-not-found
    k apply -f k8s/locust-job.yaml
    k wait --for=condition=complete job/propaganda-load --timeout=300s || true
    k logs job/propaganda-load | tail -12
    k get hpa propaganda-api
    ;;
  api)
    # Inference API: image -> kind node, Deployment/Service/HPA; the Pod loads models:/propaganda-classifier@champion at start
    docker build -f docker/Dockerfile -t propaganda-api:dev .
    kind load docker-image propaganda-api:dev --name propaganda
    k apply -f k8s/api.yaml -f k8s/hpa.yaml -f k8s/network-policy-api.yaml
    k rollout restart deployment/propaganda-api
    k rollout status deployment/propaganda-api --timeout=180s
    k get deployment,service,hpa propaganda-api
    ;;
  status)
    k get pods,deployments,services,pvc
    ;;
  monitoring)
    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
    helm repo update >/dev/null
    # Grafana slaptažodis — Secret, ne Git'e (.state/)
    if ! "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n monitoring get secret grafana-admin >/dev/null 2>&1; then
      "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" create namespace monitoring --dry-run=client -o yaml \
        | "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" apply -f -
      python3 -c "import secrets,pathlib,os; p=pathlib.Path('.state/cluster/grafana.env'); p.write_text('admin-user=admin\nadmin-password='+secrets.token_urlsafe(16)+'\n'); os.chmod(p,0o600)"
      "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n monitoring create secret generic grafana-admin --from-env-file=.state/cluster/grafana.env
    fi
    helm --kubeconfig "$KUBECONFIG_FILE" upgrade --install kps prometheus-community/kube-prometheus-stack \
      -n monitoring -f k8s/monitoring/values.yaml --wait --timeout 10m
    k apply -f k8s/monitoring/servicemonitor.yaml -f k8s/monitoring/prometheus-rules.yaml
    "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n monitoring apply -f k8s/monitoring/dashboard-configmap.yaml
    ;;
  forward-monitoring)
    "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n monitoring port-forward --address 127.0.0.1 svc/kps-grafana 3000:80 &
    "$KUBECTL" --kubeconfig "$KUBECONFIG_FILE" -n monitoring port-forward --address 127.0.0.1 svc/kps-kube-prometheus-stack-prometheus 9090:9090
    ;;
  *)
    echo 'Usage: bash scripts/cluster.sh {up|forward|train|api|load|status}' >&2
    exit 2
    ;;
esac
