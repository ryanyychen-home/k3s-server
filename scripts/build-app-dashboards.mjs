import { readFile, writeFile } from 'node:fs/promises'
import assert from 'node:assert/strict'
import { applyConciseCaptions } from './dashboard-captions.mjs'

// Shared app panels are generated here. Native app-specific panels stay editable
// in each dashboard JSON and are retained by title when rebuilding the baseline.
const directory = new URL('../manifests/grafana/', import.meta.url)
const check = process.argv.includes('--check')
const apps = [
  {
    file: 'reformat-app.json', namespace: 'reformat', deployment: 'reformat', containers: 'app', job: 'reformat',
    service: 'reformat-reformat-80@kubernetes',
    details: 'Conversions and Temporary Storage',
    detailsSubtitle: 'Queue-owned processing attempts, shared worker slots, actual managed file bytes, cleanup and server-confirmed transfers. No filenames, job IDs or session labels.',
    extraHealth: ' * min(reformat_metrics_collection_success{job="reformat"})',
    extensions: [
      { title: 'Successful Conversions', subtitle: 'Successful conversion attempts in the selected range. Retries count separately; inspection is excluded.', type: 'stat', unit: 'short', rect: [0, 2, 6, 4], options: { decimals: 0 }, expressions: [
        ['sum(increase(reformat_job_attempts_total{job="reformat",phase="convert",result="succeeded"}[$__range]))', 'Conversions'],
      ] },
      { title: 'Failed Attempts', subtitle: 'Failed inspections/conversions and timed-out conversions in the selected range. Invalid uploads can produce inspection failures.', type: 'stat', unit: 'short', rect: [6, 2, 6, 4], options: { decimals: 0, errors: true }, expressions: [
        ['sum(increase(reformat_job_attempts_total{job="reformat",result=~"failed|timed_out"}[$__range]))', 'Failed Attempts'],
      ] },
      { title: 'Managed Storage Used', subtitle: 'Current actual original, output, preview, metadata, SQLite and download-snapshot file bytes. Not PVC capacity.', type: 'stat', unit: 'bytes', rect: [12, 2, 6, 4], expressions: [
        ['sum(reformat_storage_bytes{job="reformat"})', 'Managed Storage'],
      ] },
      { title: 'Cleanup Age', subtitle: 'Time since the last successful expiration sweep. Empty until a successful sweep; restarts reset this metric.', type: 'stat', unit: 's', rect: [18, 2, 6, 4], expressions: [
        ['time() - max(reformat_cleanup_last_success_timestamp_seconds{job="reformat"} > 0)', 'Cleanup Age'],
      ] },
      { title: 'Job Queue', subtitle: 'Current unexpired queued/running jobs by phase and status. Retained completed jobs and pending estimates are excluded.', type: 'timeseries', unit: 'short', rect: [0, 6, 12, 7], options: { decimals: 0 }, expressions: [
        ['sum by (phase, status) (reformat_jobs{job="reformat",status=~"queued|running"})', '{{phase}} · {{status}}'],
      ] },
      { title: 'Shared Worker Slots', subtitle: 'Claimed child-process slots include inspection, conversion, estimates and preview repair. Pending estimates use the same bounded concurrency.', type: 'timeseries', unit: 'short', rect: [12, 6, 12, 7], options: { decimals: 0 }, expressions: [
        ['sum(reformat_workers_active{job="reformat"})', 'Active Slots'],
        ['sum(reformat_worker_capacity{job="reformat"})', 'Capacity'],
        ['sum(reformat_estimates_pending{job="reformat"})', 'Pending Estimates'],
      ] },
      { title: 'Processing Attempts', subtitle: 'Completed attempts per minute by phase and outcome. A file normally has both inspection and conversion; these are not unique files or users.', type: 'timeseries', unit: 'short', rect: [0, 13, 12, 7], expressions: [
        ['60 * sum by (phase, result) (rate(reformat_job_attempts_total{job="reformat"}[$__rate_interval]))', '{{phase}} · {{result}}'],
      ] },
      { title: 'Conversion Duration', subtitle: 'Successful supervised conversion wall time, excluding queue wait, grouped by operation. No estimate or preview-repair timing.', type: 'timeseries', unit: 's', rect: [12, 13, 12, 7], expressions: [
        ['histogram_quantile(0.50, sum by (le, operation) (rate(reformat_job_duration_seconds_bucket{job="reformat",phase="convert",result="succeeded"}[$__rate_interval])))', '{{operation}} · P50'],
        ['histogram_quantile(0.95, sum by (le, operation) (rate(reformat_job_duration_seconds_bucket{job="reformat",phase="convert",result="succeeded"}[$__rate_interval])))', '{{operation}} · P95'],
      ] },
      { title: 'Current Storage Breakdown', subtitle: 'Actual managed file bytes by category at scrape time. Includes retained files awaiting expiration; no upload names are exported.', type: 'stat', unit: 'bytes', rect: [0, 20, 12, 5], options: { viz: { textMode: 'value_and_name' } }, expressions: [
        ['sum by (kind) (reformat_storage_bytes{job="reformat"})', '{{kind}}'],
      ] },
      { title: 'Data Filesystem Headroom', subtitle: 'Free space on the shared filesystem versus the configured admission reserve. This is not a dedicated per-app disk quota.', type: 'stat', unit: 'bytes', rect: [12, 20, 12, 5], options: { viz: { textMode: 'value_and_name' } }, expressions: [
        ['min(reformat_storage_free_bytes{job="reformat"})', 'Filesystem Free'],
        ['max(reformat_storage_reserve_bytes{job="reformat"})', 'Minimum Reserve'],
      ] },
      { title: 'Download Transfers', subtitle: 'Snapshot transfers per minute by kind and outcome. Completion means final server send, not proof of saving on the user device.', type: 'timeseries', unit: 'short', rect: [0, 25, 12, 7], expressions: [
        ['60 * sum by (kind, result) (rate(reformat_downloads_total{job="reformat"}[$__rate_interval]))', '{{kind}} · {{result}}'],
      ] },
      { title: 'Accepted File Throughput', subtitle: 'Accepted upload bytes and fully completed download-snapshot bytes per second. Rejected/partial uploads and interrupted-download bytes are excluded.', type: 'timeseries', unit: 'Bps', rect: [12, 25, 12, 7], expressions: [
        ['sum(rate(reformat_upload_bytes_total{job="reformat"}[$__rate_interval]))', 'Accepted Uploads'],
        ['sum(rate(reformat_download_bytes_total{job="reformat"}[$__rate_interval]))', 'Completed Downloads'],
      ] },
    ],
  },

  {
    file: 'card-wallet-app.json', namespace: 'card-wallet', deployment: 'card-wallet', containers: 'web', job: 'card-wallet',
    service: 'card-wallet-card-wallet-80@kubernetes',
    details: 'Django and Scheduled Maintenance',
    detailsSubtitle: 'Operational HTTP and Python metrics plus scheduled backup and cleanup status. No financial records are collected.',
    extraHealth: '',
    extensions: [
      { title: 'Django Request Rate', rect: [0, 2, 12, 7] },
      { title: 'Django Response Time', rect: [12, 2, 12, 7] },
      { title: 'Django Server Errors', rect: [0, 9, 12, 7] },
      { title: 'Python Process Memory', rect: [12, 9, 12, 7] },
      { title: 'Scheduled Backup Age', rect: [0, 16, 8, 4] },
      { title: 'Scheduled Cleanup Age', rect: [8, 16, 8, 4] },
      { title: 'Metrics Scrape Duration', rect: [16, 16, 8, 4] },
    ],
  },
  {
    file: 'mahjong-app.json', namespace: 'mahjong-tracker', deployment: 'mahjong-tracker', containers: 'app', job: 'mahjong-tracker',
    service: 'mahjong-tracker-mahjong-tracker-80@kubernetes',
    details: 'Database and Record Saving',
    detailsSubtitle: 'Application-specific saves, SQLite errors, backup freshness, actual stored data and Node.js memory.',
    extraHealth: '',
    extensions: [
      { title: 'Successful Saves', rect: [0, 2, 8, 4] },
      { title: 'Save Failures', rect: [8, 2, 8, 4] },
      { title: 'Backup Age', rect: [16, 2, 8, 4] },
      { title: 'Total Storage Used', rect: [0, 6, 12, 4] },
      { title: 'Node.js Process Memory', aliases: ['Process Memory'], rect: [12, 6, 12, 4] },
      { title: 'Save Outcomes', rect: [0, 10, 12, 7] },
      { title: 'Database Errors', rect: [12, 10, 12, 7] },
      { title: 'Data Loading Latency', rect: [0, 17, 12, 7] },
      { title: 'Score Saving Latency', rect: [12, 17, 12, 7] },
      { title: 'Reads and Writes', rect: [0, 24, 12, 7] },
      { title: 'API Errors', aliases: ['HTTP Errors'], rect: [12, 24, 12, 7] },
    ],
  },
  {
    file: 'poker-app.json', namespace: 'poker-gto-trainer', deployment: 'poker-gto-trainer', containers: 'web|metrics', job: 'poker-gto-trainer',
    service: 'poker-gto-trainer-poker-gto-trainer-80@kubernetes',
    details: 'Web Server Details',
    detailsSubtitle: 'nginx-specific connections and status. These are not player or hand counts.',
    extraHealth: ' * min(nginx_up{job="poker-gto-trainer"})',
    extensions: [
      { title: 'NGINX Connections', rect: [0, 2, 18, 7] },
      { title: 'NGINX Scrape Status', rect: [18, 2, 6, 7] },
    ],
  },
]

const version = '13.4.0'
const palette = { mode: 'palette-classic' }
function queries(expressions, instant) {
  return expressions.map(([expr, legendFormat], index) => ({
    kind: 'PanelQuery', spec: {
      refId: String.fromCharCode(65 + index), hidden: false,
      query: { kind: 'DataQuery', group: 'prometheus', version: 'v0', datasource: { name: 'prometheus' }, spec: { expr, legendFormat, instant, range: !instant } },
    },
  }))
}
function panel(id, title, subtitle, type, expressions = [], unit = 'short', options = {}) {
  const text = type === 'text', series = type === 'timeseries', health = type === 'health'
  const defaults = text ? {} : {
    unit, min: 0, decimals: options.decimals ?? 2, noValue: 'No Data',
    color: series ? palette : { mode: 'fixed', fixedColor: 'blue' },
    mappings: [],
  }
  if (series) defaults.custom = { drawStyle: 'line', lineWidth: 2, fillOpacity: 8, showPoints: 'never', spanNulls: false }
  if (unit === 'percent') defaults.max = 100
  if (health || options.errors) {
    defaults.color = { mode: 'thresholds', fixedColor: 'blue' }
    defaults.thresholds = { mode: 'absolute', steps: health ? [{ color: 'red', value: null }, { color: 'green', value: 1 }] : [{ color: 'green', value: null }, { color: 'red', value: 1 }] }
  }
  if (health) defaults.mappings = [{ type: 'value', options: { '0': { text: 'Unhealthy', color: 'red' }, '1': { text: 'Healthy', color: 'green' } } }]
  const vizOptions = text ? { mode: 'html', content: '' } : series ? {
    legend: { displayMode: 'list', placement: 'bottom', calcs: ['last'] }, tooltip: { mode: 'multi', sort: 'desc' },
  } : {
    reduceOptions: { calcs: ['last'], fields: '', values: false }, colorMode: 'value', graphMode: 'none', justifyMode: 'center', textMode: 'value', orientation: 'auto',
  }
  Object.assign(vizOptions, options.viz ?? {})
  return { kind: 'Panel', spec: {
    id, title, subtitle, description: subtitle, links: [], transparent: text,
    data: { kind: 'QueryGroup', spec: { queries: queries(expressions, !series), transformations: [], queryOptions: {} } },
    vizConfig: { kind: 'VizConfig', group: text ? 'text' : series ? 'timeseries' : 'stat', version, spec: { options: vizOptions, fieldConfig: { defaults, overrides: [] } } },
  } }
}

for (const app of apps) {
  const path = new URL(app.file, directory)
  const before = await readFile(path, 'utf8')
  const dashboard = JSON.parse(before)
  const original = Object.values(dashboard.spec.elements)
  const extensions = app.extensions.map(extension => {
    if (extension.expressions) return { extension, value: panel(0, extension.title, extension.subtitle, extension.type, extension.expressions, extension.unit, extension.options) }
    const matches = original.filter(value => value.spec.title === extension.title || extension.aliases?.includes(value.spec.title))
    // On initial migration, Mahjong's old API HTTP-errors panel shares a name
    // with the new common origin HTTP-errors panel. Prefer its API metric.
    const value = matches.find(value => value.spec.data.spec.queries.some(query => query.spec.query.spec.expr.includes('mahjong_http_requests_total'))) ?? matches[0]
    if (!value) throw new Error(`Missing app panel: ${app.file} / ${extension.title}`)
    return { extension, value: structuredClone(value) }
  })
  const elements = {}, items = []
  function place(value, rect) {
    const name = `panel-${value.spec.id}`
    elements[name] = value
    const [x, y, width, height] = rect
    items.push({ kind: 'GridLayoutItem', spec: { x, y, width, height, element: { kind: 'ElementReference', name } } })
  }
  function add(id, title, subtitle, type, expressions, unit, rect, options) {
    place(panel(id, title, subtitle, type, expressions, unit, options), rect)
  }
  const service = `job="traefik",service="${app.service}",protocol="http"`
  const pod = `namespace="${app.namespace}",pod=~"${app.deployment}-.*",container=~"${app.containers}"`
  const requests = `traefik_service_requests_total{${service}}`
  const histogram = `traefik_service_request_duration_seconds_bucket{${service}}`
  const memory = `sum(container_memory_working_set_bytes{${pod}})`
  const limit = `sum(kube_pod_container_resource_limits{${pod},resource="memory",unit="byte"})`
  const knownTraffic = `0 * sum(rate(${requests}[$__rate_interval]))`

  add(100, 'Application Health', 'Internal availability and origin requests. Traffic is not a count of users or application sessions.', 'text', [], '', [0, 0, 24, 2])
  add(1, 'Application Status', 'Deployment ready and app metrics reachable; this is internal health, not external uptime.', 'health', [[
    `min(up{job="${app.job}"}) * min(kube_deployment_status_replicas_available{namespace="${app.namespace}",deployment="${app.deployment}"} > bool 0)${app.extraHealth}`, '',
  ]], 'short', [0, 2, 6, 4], { decimals: 0 })
  add(2, 'Origin Requests', 'Requests reaching Traefik in the selected range, including assets. Excludes Kubernetes probes and internal scrapes.', 'stat', [[`sum(increase(${requests}[$__range]))`, 'Requests']], 'short', [6, 2, 6, 4], { decimals: 0 })
  add(3, 'Server Errors', 'HTTP 5xx responses from this app service in the selected time range.', 'stat', [[
    `sum(increase(traefik_service_requests_total{${service},code=~"5.."}[$__range])) or on() (0 * sum(increase(${requests}[$__range])))`, 'Server Errors',
  ]], 'short', [12, 2, 6, 4], { decimals: 0, errors: true })
  add(4, 'P95 Response Time', 'Origin-service latency in the selected range. Empty without observed requests; excludes edge latency and browser rendering.', 'stat', [[`histogram_quantile(0.95, sum by (le) (increase(${histogram}[$__range])))`, 'P95']], 's', [18, 2, 6, 4], { decimals: 3 })
  add(101, 'Traffic and Responsiveness', 'Comparable Traefik origin metrics: probes, scrapes, Cloudflare cache hits and browser cache hits are excluded.', 'text', [], '', [0, 6, 24, 2])
  add(5, 'Request Rate', 'Origin HTTP requests per minute, including API requests and static files.', 'timeseries', [[`60 * sum(rate(${requests}[$__rate_interval]))`, 'Requests']], 'reqpm', [0, 8, 12, 7])
  add(6, 'Response Time', 'Median and 95th percentile origin latency. Missing traffic is not shown as zero latency.', 'timeseries', [
    [`histogram_quantile(0.50, sum by (le) (rate(${histogram}[$__rate_interval])))`, 'P50'],
    [`histogram_quantile(0.95, sum by (le) (rate(${histogram}[$__rate_interval])))`, 'P95'],
  ], 's', [12, 8, 12, 7])
  add(7, 'HTTP Errors', '4xx rejected/missing requests and 5xx server failures per minute at the app origin.', 'timeseries', [
    [`60 * sum(rate(traefik_service_requests_total{${service},code=~"4.."}[$__rate_interval])) or on() (${knownTraffic})`, '4xx Client Errors'],
    [`60 * sum(rate(traefik_service_requests_total{${service},code=~"5.."}[$__rate_interval])) or on() (${knownTraffic})`, '5xx Server Errors'],
  ], 'reqpm', [0, 15, 12, 7])
  add(8, 'Origin Bandwidth', 'Request and response body bytes per second measured by Traefik, not total VM network traffic.', 'timeseries', [
    [`sum(rate(traefik_service_requests_bytes_total{${service}}[$__rate_interval]))`, 'Requests'],
    [`sum(rate(traefik_service_responses_bytes_total{${service}}[$__rate_interval]))`, 'Responses'],
  ], 'Bps', [12, 15, 12, 7])
  add(102, 'Application Resources', 'Working-set memory, configured memory budget, CPU and current pod restarts. Includes app containers and any metrics sidecars.', 'text', [], '', [0, 22, 24, 2])
  add(9, 'Memory Usage', 'Total app-container working-set memory as a percentage of their configured memory limits.', 'timeseries', [[`100 * ${memory} / ${limit}`, 'Memory Used']], 'percent', [0, 24, 12, 7], { decimals: 1 })
  add(10, 'Container CPU', 'CPU cores used by each app container. One core equals 1,000 millicores.', 'timeseries', [[`sum by (container) (rate(container_cpu_usage_seconds_total{${pod}}[$__rate_interval]))`, '{{container}}']], 'cores', [12, 24, 12, 7], { decimals: 4 })
  add(11, 'Memory Used', 'Current total working-set memory for this app, including any metrics sidecars.', 'stat', [[memory, 'Memory Used']], 'bytes', [0, 31, 8, 4])
  add(12, 'Memory Limit', 'Configured total memory limit for the current app containers; this is not reserved or used memory.', 'stat', [[limit, 'Memory Limit']], 'bytes', [8, 31, 8, 4])
  add(13, 'Current Pod Restarts', 'Current pod container restart counters. New deployments create new pods and counters.', 'stat', [[`sum(kube_pod_container_status_restarts_total{${pod}})`, 'Restarts']], 'short', [16, 31, 8, 4], { decimals: 0, errors: true })

  add(103, app.details, app.detailsSubtitle, 'text', [], '', [0, 35, 24, 2])
  for (const [index, { extension, value }] of extensions.entries()) {
    value.spec.id = 200 + index
    value.spec.title = extension.title
    if (extension.title === 'API Errors') value.spec.description = 'API-only errors per minute, excluding health probes and static files. Origin HTTP errors above use the common Traefik scope.'
    value.spec.description ||= value.spec.subtitle
    const [x, y, width, height] = extension.rect
    place(value, [x, y + 35, width, height])
  }
  Object.assign(dashboard.spec, {
    elements, layout: { kind: 'GridLayout', spec: { items } },
    description: `Shared app dashboard: internal availability, origin traffic/errors/latency/bandwidth, memory, CPU and restarts. ${app.detailsSubtitle} Origin metrics exclude edge/browser cache hits and do not count users or sessions.`,
    links: [...dashboard.spec.links.filter(link => link.url !== '/d/reformat-app'), {
      title: 're.fmt', type: 'link', icon: '', tooltip: '', url: '/d/reformat-app',
      tags: [], asDropdown: false, targetBlank: false, includeVars: false, keepTime: true,
    }].map(link => ({ ...link, keepTime: true })),
    timeSettings: { ...dashboard.spec.timeSettings, from: 'now-6h', to: 'now', autoRefresh: '1m' },
  })
  for (const [index, item] of items.entries()) {
    const a = item.spec
    assert.ok(a.x >= 0 && a.y >= 0 && a.width > 0 && a.height > 0 && a.x + a.width <= 24, `Invalid panel bounds: ${app.file} / ${a.element.name}`)
    for (const other of items.slice(index + 1)) {
      const b = other.spec
      assert.ok(!(a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height), `Overlapping panels: ${app.file} / ${a.element.name} / ${b.element.name}`)
    }
  }
  applyConciseCaptions(dashboard)
  const after = JSON.stringify(dashboard, null, 2) + '\n'
  if (check && after !== before) throw new Error(`Dashboard baseline is out of date: ${app.file}`)
  if (!check) await writeFile(path, after)
  console.log(`${check ? 'Checked' : 'Built'} ${app.file}: 16 shared panels and ${extensions.length + 1} app-specific panels`)
}

// VM Overview keeps its infrastructure layout while sharing caption conventions.
{
  const path = new URL('vm-overview.json', directory)
  const before = await readFile(path, 'utf8')
  const dashboard = JSON.parse(before)
  applyConciseCaptions(dashboard)
  const after = JSON.stringify(dashboard, null, 2) + '\n'
  if (check && after !== before) throw new Error('Dashboard captions are out of date: vm-overview.json')
  if (!check) await writeFile(path, after)
  console.log(`${check ? 'Checked' : 'Built'} vm-overview.json: concise captions`)
}
