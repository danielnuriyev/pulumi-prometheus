import os

import pulumi
import pulumi_kubernetes as k8s

config = pulumi.Config()

base_dir = os.path.dirname(__file__)

kubeconfig_path = os.path.abspath(
    config.get("kubeconfig")
    or os.path.join(base_dir, "..", "pulumi-kind", ".kubeconfig")
)
mattermost_webhook_file = os.path.abspath(
    config.get("mattermostWebhookFile")
    or os.path.join(base_dir, "..", "opentofu-mattermost", "mattermost-webhook.url")
)

release = config.get("release") or "kube-prometheus"
namespace_name = config.get("namespace") or "monitoring"
chart = config.get("chart") or "kube-prometheus-stack"
chart_repo = config.get("chartRepo") or "https://prometheus-community.github.io/helm-charts"
chart_version = config.get("chartVersion") or "69.8.2"

if not os.path.isfile(kubeconfig_path):
    raise FileNotFoundError(
        f"Kubeconfig not found at {kubeconfig_path}. Run tofu apply in opentofu-kind first."
    )
if not os.path.isfile(mattermost_webhook_file):
    raise FileNotFoundError(
        f"Mattermost webhook not found at {mattermost_webhook_file}. "
        "Run tofu apply in opentofu-mattermost first."
    )

with open(mattermost_webhook_file, encoding="utf-8") as webhook_file:
    mattermost_webhook_url = webhook_file.read().strip()

alerting_template_path = os.path.join(base_dir, "grafana-alerting-values.yaml.tpl")
with open(alerting_template_path, encoding="utf-8") as template_file:
    alerting_values = template_file.read().replace(
        "${mattermost_webhook_url}",
        mattermost_webhook_url,
    )

values_path = os.path.join(base_dir, "values.yaml")

k8s_provider = k8s.Provider(
    "kind",
    kubeconfig=open(kubeconfig_path, encoding="utf-8").read(),
)

k8s_opts = pulumi.ResourceOptions(provider=k8s_provider)

namespace = k8s.core.v1.Namespace(
    "monitoring",
    metadata=k8s.meta.v1.ObjectMetaArgs(name=namespace_name),
    opts=k8s_opts,
)

mattermost_secret = k8s.core.v1.Secret(
    "mattermost-grafana-webhook",
    metadata=k8s.meta.v1.ObjectMetaArgs(
        name="mattermost-grafana-webhook",
        namespace=namespace_name,
    ),
    string_data={"url": mattermost_webhook_url},
    opts=pulumi.ResourceOptions.merge(
        k8s_opts,
        pulumi.ResourceOptions(depends_on=[namespace]),
    ),
)

prometheus_stack = k8s.helm.v3.Release(
    release,
    k8s.helm.v3.ReleaseArgs(
        name=release,
        chart=chart,
        version=chart_version,
        namespace=namespace_name,
        repository_opts=k8s.helm.v3.RepositoryOptsArgs(repo=chart_repo),
        value_yaml_files=[
            pulumi.FileAsset(values_path),
            pulumi.StringAsset(alerting_values),
        ],
        timeout=600,
        wait_for_jobs=True,
    ),
    opts=pulumi.ResourceOptions.merge(
        k8s_opts,
        pulumi.ResourceOptions(depends_on=[namespace, mattermost_secret]),
    ),
)

grafana_service = pulumi.Output.format("{release}-grafana", release=release)
prometheus_service = pulumi.Output.format("{release}-prometheus", release=release)

pulumi.export("kubeconfig", kubeconfig_path)
pulumi.export("namespace", namespace_name)
pulumi.export("release", release)
pulumi.export("grafana_url_local", "http://localhost:3000")
pulumi.export("prometheus_url_local", "http://localhost:9090")
pulumi.export(
    "grafana_credentials",
    pulumi.Output.secret({"username": "admin", "password": "admin"}),
)
pulumi.export(
    "verify",
    pulumi.Output.format(
        """export KUBECONFIG={kubeconfig}

kubectl get pods -n {ns}
kubectl port-forward -n {ns} svc/{grafana_svc} 3000:80
# open http://localhost:3000 (login: admin / admin)

kubectl port-forward -n {ns} svc/{prometheus_svc} 9090:9090
# open http://localhost:9090
""",
        kubeconfig=kubeconfig_path,
        ns=namespace_name,
        grafana_svc=grafana_service,
        prometheus_svc=prometheus_service,
    ),
)
