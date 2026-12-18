# Lean Prometheus monitoring

Argo CD deploys the pinned Prometheus community Helm chart from
[`cluster/prometheus.yaml`](../cluster/prometheus.yaml) into `monitoring`.
The chart includes Prometheus, its configuration reloader, node-exporter, and
kube-state-metrics. A separate lean Grafana Application provides dashboards.
Alertmanager, Pushgateway, and Prometheus Operator are not installed.

## Resource and storage budget

| Container | CPU request / limit | Memory request / limit |
| --- | --- | --- |
| Prometheus | 100m / 500m | 256 MiB / 512 MiB |
| Configuration reloader | 5m / 50m | 16 MiB / 32 MiB |
| node-exporter, per node | 10m / 100m | 32 MiB / 64 MiB |
| kube-state-metrics | 10m / 100m | 32 MiB / 96 MiB |
| Grafana | 50m / 500m | 128 MiB / 512 MiB |

For the current single node, requests total 175m CPU and 464 MiB RAM; container
memory limits total 1,216 MiB. These are scheduling requests and ceilings, not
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

RangeLab uses the pinned official nginx exporter (1.5.4) as a sidecar. Prometheus
scrapes `/metrics` on `poker-gto-trainer-metrics.poker-gto-trainer.svc.cluster.local:9091`
every 60 seconds, with a 2,000-sample limit. nginx raw status listens only on
loopback port 8082. Neither endpoint is exposed through the app's public Ingress.
The exporter requests 5m CPU / 16 MiB and is limited to 50m / 64 MiB; it runs
without root, dropped capabilities and a read-only filesystem.

Card Wallet exports bounded Django HTTP request counts and latency by named view,
plus Python runtime metrics. Prometheus scrapes
`card-wallet.card-wallet.svc.cluster.local:80/metrics` every 60 seconds with a
2,000-sample limit. The endpoint requires a bearer token; anonymous requests receive
401, including through the public hostname. No usernames, card identifiers,
merchants, transaction amounts, balances, or financial records are collected.
The dashboard also reads scheduled backup/cleanup completion times from
kube-state-metrics. Those panels exclude manually invoked backups and show
"No scheduled success yet" before the first scheduled success.

Before first deployment, or after rotating the app's `METRICS_BEARER_TOKEN`, run:

```powershell
./scripts/sync-card-wallet-metrics-secret.ps1
```

This copies only the existing app metrics token into the
`monitoring/card-wallet-metrics` Secret. Prometheus mounts its `token` key read-only
at `/etc/prometheus/card-wallet/token`. The script uses memory and stdin; secret
values and manifests are never committed or written to local files. Recreate this
Secret before restoring Prometheus on a new cluster. The Django signing key and
account credentials are not copied. Card Wallet explicitly allows its internal
Service DNS name so this scrape does not depend on the public ingress.

re.fmt exports queue-owned inspection/conversion attempts, duration histograms,
accepted upload bytes, completed/interrupted download snapshots, expiration cleanup
freshness/errors, shared worker capacity and actual temporary storage bytes. Its dedicated
`reformat-metrics.reformat.svc.cluster.local:9091/metrics` endpoint is scraped every
60 seconds with a 2,000-sample limit. No sidecar is needed. The public app listener has no
metrics route, and its NetworkPolicy allows only the pinned Prometheus server pod labels
in `monitoring` to reach port 9091; app egress stays denied. Counters reset on app restart.
No image contents, filenames, job/session IDs, owners or IP addresses are exported.
Storage is measured from file metadata, including originals, outputs, previews, SQLite/WAL
and download snapshots, rather than interpreting local-path PVC capacity as app usage.
A failed SQLite/storage snapshot sets collection health to zero and omits usage gauges.

## Browser access

### Grafana dashboards

Open [VM Overview](https://grafana.uuchen.dev/d/vm-overview) for CPU, RAM,
root disk usage, network throughput, load average, and disk throughput. This is
the home dashboard. The [Mahjong Tracker](https://grafana.uuchen.dev/d/mahjong-app)
and [RangeLab Poker Trainer](https://grafana.uuchen.dev/d/poker-app) dashboards, plus
[Card Wallet](https://grafana.uuchen.dev/d/card-wallet-app) and
[re.fmt](https://grafana.uuchen.dev/d/reformat-app), share
the same layout, visual styling, units, six-hour default range and one-minute refresh.

### Application dashboard standard

Every app dashboard starts with these identical sections and panel positions:

1. **Application Health:** internal app status, origin requests and server errors
   in the selected range, and P95 origin response time.
2. **Traffic and Responsiveness:** request rate, P50/P95 response time, 4xx/5xx
   error rates and request/response body bandwidth.
3. **Application Resources:** memory as a percentage of configured limits,
   container CPU, current memory used/limit in bytes and current pod restarts.

Shared HTTP statistics come from Traefik's exact app Service for every app, so
their scopes are comparable. They include API and static-file requests at the
origin, excluding kubelet probes, exporter scrapes and cache hits served entirely
by Cloudflare or the browser. They are not users, hands or gameplay sessions.
Latency remains empty without observed traffic; missing telemetry is not shown
as healthy. Current pod restart counters reset when new pods replace old ones.
Resource totals include each app's containers and any metrics sidecars.

App-specific needs belong **after** this shared baseline. Mahjong keeps successful
and failed saves, backup freshness, actual stored-data/backup bytes, SQLite errors,
read/save latency, reads/writes, API-only errors and Node.js RSS. Its API-only
statistics exclude health checks and static files; they are distinct from the
common origin panels. Poker keeps nginx connections and exporter status. Its raw
nginx request counter includes internal requests and is not used as player traffic.
Client-side poker hands, decisions and scores are not collected, and connections
are not active players.

re.fmt adds successful conversions, failed inspection/conversion attempts, cleanup age,
queue depth, shared worker slots, attempt outcomes, successful conversion duration,
current storage breakdown, shared-filesystem headroom, transfer outcomes and file throughput.
A file can have both inspection and conversion attempts, and retries are separate attempts.
Duration excludes queue waiting, estimates and preview repair; worker slots include those tasks.
Completed downloads mean final server send, not proof of saving on the client. Upload byte
metrics exclude rejected/partial streams. The application health panel includes collector health;
missing telemetry is not converted into a healthy zero. Alert notifications remain disabled.

`scripts/build-app-dashboards.mjs` defines the shared panel titles, sizes, order,
queries and styling. It retains the app-specific native JSON panels by title.
After changing the baseline, regenerate **all** app dashboards and check for drift:

```sh
node scripts/build-app-dashboards.mjs
node scripts/build-app-dashboards.mjs --check
```

For a new app, add its namespace, deployment, container names, metrics job and
Traefik Service to this shared builder. Add only supported app-specific panels
below the baseline; do not invent database or scenario-access counters. Dashboard
links preserve the selected time range when moving between apps. VM Overview
remains an infrastructure dashboard rather than using the app template.

Cloudflare Access uses the same owner-only email/PIN policy and one-week session
as Prometheus. Grafana trusts the authenticated email header from the private
Traefik pod network; anonymous access is disabled. A NetworkPolicy restricts
Grafana ingress to Traefik. The origin still relies on the existing Cloudflare
tunnel and blocked public VPS web ports. No additional Grafana login is needed.
The Cloudflare `Grafana` Access application is dashboard-managed; keep it enabled
before deploying the hostname route. Do not add bypass policies or public paths.

`cluster/grafana.yaml` pins the Helm chart and configures the existing internal
Prometheus data source. Dashboard JSON and NetworkPolicy live under
`manifests/grafana/`. The dashboards refresh once per minute. One Grafana
container runs without sidecars, extra plugins, or an alerting engine. Its 1 GiB
local-path PVC stores users, preferences, and dashboards created in the UI;
Prometheus retains the actual metrics. The Go memory target is 384 MiB.

The provisioned dashboards use Grafana's v2 resource JSON format so panel titles
and captions can use native visible subtitles. Visible captions are kept to one short line
(at most 48 characters); full explanations remain in the info tooltips through each panel
`description`. `scripts/dashboard-captions.mjs` defines captions for every provisioned dashboard,
including VM Overview. Section headers use empty
text panels with native titles/subtitles, not Markdown content. All titles use
title capitalization. VM storage shows used GB, total filesystem capacity GB,
and percentage used together, plus historical disk usage. GB means decimal GB.
Mahjong storage is a current value, measured from actual data and backup files;
local-path PVC statistics can instead describe the shared VM filesystem and
must not be treated as the application's actual disk usage. Measurement runs
at scrape time; the backup mount is read-only. No storage history panel is added.

The provisioned dashboards are managed in Git. To customize them, edit their JSON
or save a copy in Grafana; the Cloudflare-authenticated user receives the Grafana
Editor role. UI-created dashboards persist on the PVC but are not automatically
written back to Git. The recovery admin password is generated once into the
`monitoring/grafana-admin` Secret and is not committed. To retrieve it for recovery:

```sh
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 --decode
```

### Prometheus query interface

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
