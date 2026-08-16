# Kubernetes monitoring on Kind (Pulumi)

Deploys [kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack) for Kind cluster monitoring and app `ServiceMonitor` scraping (e.g. MinIO).

## What it does

- Installs Prometheus, Grafana, Prometheus Operator, node-exporter, and kube-state-metrics in the `monitoring` namespace
- Scrapes cluster metrics and any labeled `ServiceMonitor` resources (e.g. MinIO in `opentofu-minio`)
- Disables Alertmanager and Kind-inaccessible control-plane scrapes (etcd, scheduler, controller-manager)
- Uses reduced CPU/memory limits suitable for a local Kind cluster
- Provisions Grafana unified alerting with a **mattermost** contact point (when [opentofu-mattermost](https://github.com/danielnuriyev/opentofu-mattermost) is deployed)

## Prerequisites

- [opentofu-kind](https://github.com/danielnuriyev/opentofu-kind) — Kind cluster with `./.kubeconfig`
- [opentofu-mattermost](https://github.com/danielnuriyev/opentofu-mattermost) — `mattermost-webhook.url` is required
- [Homebrew](https://brew.sh/) (recommended on macOS)

### Install Python, uv, and Pulumi

```bash
brew install uv pulumi
uv python install 3.14
```

Without Homebrew:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://get.pulumi.com | sh
```

This project uses a uv-managed virtual environment (`.venv`) and Python **3.14+** (see `pyproject.toml`). Pulumi uses a local file backend; set an empty passphrase for local dev:

```bash
export PULUMI_CONFIG_PASSPHRASE=""
```

Deploy **before** [opentofu-minio](https://github.com/danielnuriyev/opentofu-minio) when using MinIO Prometheus scraping (ServiceMonitor CRD must exist).

## Deploy

```bash
export PULUMI_CONFIG_PASSPHRASE=""
uv sync
pulumi stack select dev
pulumi up
```

## Access Grafana

```bash
export KUBECONFIG=../opentofu-kind/.kubeconfig
kubectl port-forward -n monitoring svc/kube-prometheus-grafana 3000:80
```

Open [http://localhost:3000](http://localhost:3000) — login `admin` / `admin`.

Useful built-in dashboards:

- **Kubernetes / Compute Resources / Cluster**
- **Kubernetes / Compute Resources / Namespace (Pods)**
- **Node Exporter / Nodes**

## Access Prometheus

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-prometheus 9090:9090
```

Open [http://localhost:9090](http://localhost:9090).

## Grafana alerts to Mattermost

When [opentofu-mattermost](https://github.com/danielnuriyev/opentofu-mattermost) is deployed, `pulumi up` here:

1. Reads the Mattermost incoming webhook URL from `../opentofu-mattermost/mattermost-webhook.url`
2. Provisions a Grafana contact point **mattermost** (Slack-compatible notifier → Mattermost webhook)
3. Sets the default notification policy to deliver Grafana-managed alerts to Mattermost

Alerts land in the Mattermost **Alerts** team → **Grafana Alerts** channel.

### Send a test alert

**From Grafana UI:** **Alerting** → **Contact points** → **mattermost** → **Test**.

**From the cluster** (uses provisioned contact point URL from Grafana):

```bash
export KUBECONFIG=../opentofu-kind/.kubeconfig

kubectl exec -n monitoring deploy/kube-prometheus-grafana -c grafana -- sh -c '
CP=$(wget -qO- --header="Authorization: Basic YWRtaW46YWRtaW4=" http://localhost:3000/api/v1/provisioning/contact-points)
URL=$(echo "$CP" | grep -o "http://mattermost[^\"]*")
wget -S -O- --header="Content-Type: application/json" --header="Authorization: Basic YWRtaW46YWRtaW4=" \
  --post-data="{\"alert\":{\"annotations\":{\"summary\":\"Test alert\"},\"labels\":{\"alertname\":\"Test\"}},\"receivers\":[{\"name\":\"mattermost\",\"grafana_managed_receiver_configs\":[{\"uid\":\"mattermost\",\"name\":\"mattermost\",\"type\":\"slack\",\"settings\":{\"url\":\"$URL\"}}]}]}" \
  http://localhost:3000/api/alertmanager/grafana/config/api/v1/receivers/test
'
```

Look for `"status":"ok"` in the response.

## Cleanup

```bash
export PULUMI_CONFIG_PASSPHRASE=""
pulumi destroy
```

## Files

| File | Purpose |
|------|---------|
| `__main__.py` | Pulumi program (namespace, secret, Helm release) |
| `values.yaml` | Kind-tuned Helm values |
| `grafana-alerting-values.yaml.tpl` | Templated Mattermost contact point and policy |
| `Pulumi.yaml` | Project metadata |
| `Pulumi.dev.yaml` | Dev stack config |
| `pyproject.toml` | Python dependencies (uv) |
