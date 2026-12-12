# Lean Prometheus monitoring

Argo CD deploys the pinned Prometheus community Helm chart from
[`cluster/prometheus.yaml`](../cluster/prometheus.yaml) into `monitoring`.
The chart includes Prometheus, its configuration reloader, node-exporter, and
kube-state-metrics. Grafana, Alertmanager, Pushgateway, and Prometheus Operator
are not installed.

## Resource and storage budget

| Container | CPU request / limit | Memory request / limit |
| --- | --- | --- |
| Prometheus | 100m / 500m | 256 MiB / 512 MiB |
| Configuration reloader | 5m / 50m | 16 MiB / 32 MiB |
| node-exporter, per node | 10m / 100m | 32 MiB / 64 MiB |
| kube-state-metrics | 10m / 100m | 32 MiB / 96 MiB |

For the current single node, requests total 125m CPU and 336 MiB RAM; container
memory limits total 704 MiB. These are scheduling requests and ceilings, not
expected steady usage. Prometheus has a 400 MiB Go memory target and
`GOMAXPROCS=1`, with at most two concurrent queries and a 500,000-sample query limit.

Scrapes and rule evaluation run every 60 seconds. A 5 GiB `local-path` PVC stores
the database. Retention is seven days or 4 GB of retained blocks, whichever is
reached first. The volume also needs room for the write-ahead log and current
head chunks. Retention is not a hard cap on total filesystem usage.

The PVC is local to the VPS, so monitoring history shares the server's failure
domain. Monitor actual memory, ingestion, and storage use before increasing the
number of targets or retention.

## What is collected

- Node CPU, RAM, filesystem, disk, and network metrics.
- Selected kubelet and container CPU, memory, filesystem, and network metrics.
- Pod, deployment, StatefulSet, DaemonSet, node, job, CronJob, and PVC state.
- Existing Traefik and Cloudflare connector metrics.
- Prometheus's own runtime and ingestion metrics.

Targets are explicit. General annotated-pod/service scraping and unnecessary
default jobs are disabled. Container/kubelet metrics are filtered, and exporter
jobs have per-scrape sample limits to bound growth. Kubelet scraping uses the
service-account token and cluster CA; TLS verification is enabled.

Mahjong also exports application request counts and latency, state response size,
SQLite errors, avatar upload outcomes, and Node.js runtime metrics. Prometheus
scrapes `/metrics` on `mahjong-tracker-metrics.mahjong-tracker.svc.cluster.local:9091`
every 60 seconds, with a 2,000-sample limit. This separate ClusterIP Service is
not routed through the app's public Ingress. Request labels use route templates,
not player/session IDs or query strings. No alert notifications are configured.

## Browser access

Open [prometheus.uuchen.dev](https://prometheus.uuchen.dev). Cloudflare Access
protects the entire hostname, including the UI and HTTP API, using the same
`Only Me` policy as Argo CD. Sign in as `ryan.yychen@gmail.com` using the emailed
one-time PIN. The application session duration is one week, matching Argo CD.
There is no separate Prometheus username or password.

The `Prometheus` Access application is configured in Cloudflare's dashboard;
Argo CD manages the hostname-specific Traefik Ingress in `cluster/prometheus.yaml`.
The existing wildcard DNS/tunnel route delivers requests to internal Traefik.
Keep the Access application enabled before enabling or restoring this Ingress.
Do not add public path overrides or bypass policies.

The Prometheus Service remains ClusterIP; no NodePort or VPS port is opened.
node-exporter does not use host networking or host ports. Mahjong's separate
metrics Service remains internal and is not routed by either public Ingress.

## SSH fallback

Run this from your management computer and leave it running:

```sh
ssh -L 127.0.0.1:9090:127.0.0.1:9090 ovhcloud "sudo k3s kubectl -n monitoring port-forward --address 127.0.0.1 svc/prometheus-server 9090:80"
```

Then open [localhost:9090](http://localhost:9090). The Targets page shows scrape
health, and the query page provides graphs. There is no Prometheus username or
password: your existing SSH key authenticates access to the tunnel. Keep the
local forward bound to `127.0.0.1`. Example PromQL expressions:

```promql
up
up{job="mahjong-tracker"}
sum by (route, status_class) (rate(mahjong_http_requests_total[5m]))
histogram_quantile(0.95, sum by (le, route) (rate(mahjong_http_request_duration_seconds_bucket[5m])))
100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)
sum by (namespace, pod) (rate(container_cpu_usage_seconds_total{container!="",container!="POD"}[5m]))
sum by (namespace, pod) (container_memory_working_set_bytes{container!="",container!="POD"})
kube_pod_container_status_restarts_total
prometheus_tsdb_head_series
```

## Operations

Use the production kubeconfig/context and keep the existing API SSH forward
running when issuing local kubectl commands:

```sh
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud -n argocd get application prometheus
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud -n monitoring get pods,pvc
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud -n monitoring top pods --containers
```

Make configuration changes in `cluster/prometheus.yaml` and let Argo CD reconcile
them. On chart upgrades, render the chart and verify disabled default jobs remain
disabled. Revisit limits if a scrape exceeds its sample limit or Prometheus is
OOM-killed; do not assume missing metrics mean the monitored app is down.

Monitoring cannot report a complete VPS outage while running on that same VPS;
use an external uptime check if whole-server availability alerts are needed.
