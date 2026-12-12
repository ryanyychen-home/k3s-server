# Temporary Load Spike Recorder

This opt-in host service captures short bursts that one-minute Prometheus
scrapes can miss. It is independent of K3s, Terraform, and Argo CD; uninstalling
it does not cause GitOps to reinstall it. No application configuration changes
or additional packages are required. It uses Python's standard library and
Linux procfs, without a persistent process-metrics exporter.

## Collection and Triggers

- Every second: load average, runnable/blocked task counts, and CPU, I/O, and
  memory pressure. Pressure thresholds use the change in stall time over the
  actual sampling interval, rather than waiting for averaged load to rise.
- Every five seconds: process CPU, allocated RSS, disk I/O counters, process
  state, start time, and cgroup/container identity. Retain two minutes in RAM.
  Keep the CPU/I/O leaders, blocked processes, and newly observed processes.
- Trigger when runnable tasks exceed the CPU count for two consecutive checks,
  any blocked task is observed, CPU pressure reaches 20%, I/O pressure reaches
  5%, or memory pressure reaches 2%. One-minute load above the CPU count remains
  a fallback. Exclude the recorder's own running task from the queue threshold.
- On trigger: save the preceding buffer and sample process CPU/I/O every second.
  Inspect blocked-thread wait channels every five seconds, or immediately when
  blocked tasks or I/O pressure are observed. Continue for at least 30 seconds;
  ongoing triggers extend capture to at most two minutes. Then wait five
  minutes before another automatic capture. Only one capture can run at once.

CPU values are per core: 100% means one full CPU core. A new process can be
identified on its first sample using its counters and age; a process that starts
and exits entirely between samples can still escape capture. This is sampling,
not comprehensive process tracing. Peak CPU or I/O identifies candidates and
must be compared with trigger timing and blocked states before claiming causation.

## Limits and Privacy

The service uses `Nice=19`, idle I/O priority, a CPU ceiling of 5% of one core,
and a 64 MiB memory ceiling. Normal sampling has no capture-file writes.
Capture files are limited to 4 MiB each and 50 MiB in total, with seven-day
retention. Space is reserved before a new capture; hourly pruning also removes
expired captures when no spikes occur. Limits can truncate a diagnostic capture.

Only root can read `/var/log/spike-recorder/`. Process command names are included;
command arguments, environment variables, application data, and log contents are
not read. Kubernetes names come from container-log filenames, without Kubernetes
API requests. The service has no network access. Its small startup/completion
messages also appear in the system journal, under the journal's existing retention.

## Install and Inspect

Copy `scripts/spike-recorder/` to the VM and run its installer:

```sh
sudo sh /path/to/spike-recorder/install.sh
sudo systemctl status spike-recorder
sudo journalctl -u spike-recorder --since today
sudo ls -lh /var/log/spike-recorder/
```

Review the latest capture, including pre-trigger activity and process/workload
names for CPU and disk I/O leaders:

```sh
sudo python3 -B /opt/spike-recorder/recorder.py --summary latest
```

To review another capture, replace `latest` with its filename. Timestamps in
captures are UTC; Grafana displays them in the browser's timezone. A capture
ends with an `end` record. A service crash may leave a partial file, still useful
for inspection and subject to the same retention rules.

After allowing two minutes for the rolling buffer to fill, a manual diagnostic
capture can verify the recorder without generating CPU or disk stress:

```sh
sudo systemctl reload spike-recorder
```

This is explicitly labeled `manual_test` and bypasses the automatic cooldown.
It is a capture request, not a reload of the program or its settings.

## Stop or Uninstall

Stop collecting immediately, retaining the installed service and captures:

```sh
sudo systemctl stop spike-recorder
```

Remove the recorder and service, retaining captures for analysis:

```sh
sudo spike-recorder-uninstall
```

Remove the recorder, service, **and all of its saved captures**:

```sh
sudo spike-recorder-uninstall --purge
```

From the management computer, the equivalent uninstall command is:

```sh
ssh ovhcloud "sudo spike-recorder-uninstall"
```

The installer/uninstaller recognize their own files with an installation marker.
Uninstall removes `/opt/spike-recorder`, its unit in `/etc/systemd/system`, its
enablement link, and `/usr/local/sbin/spike-recorder-uninstall`. It does not alter
K3s or the existing applications. The tracked source and this guide remain in Git
for review or future reuse; merely keeping those files does not run the recorder.

## Validation

Run the Linux tests before installing a change:

```sh
python3 -B -m unittest discover -s scripts/spike-recorder -p 'test_*.py' -v
sh -n scripts/spike-recorder/install.sh
sh -n scripts/spike-recorder/uninstall.sh
sudo systemd-analyze verify scripts/spike-recorder/spike-recorder.service
```

Check observed CPU/memory use, the before/during capture intervals, root-only
permissions, and workload identification on the target host. The resource
ceilings bound impact but do not guarantee exact one-second timing under load.

On the OVH VM during validation, a 20-second watch-mode observation used about
0.66% of one core (0.33% of the two-core VM) and 13 MiB RAM. Detailed capture
used about 3.8% of one core and 14 MiB RAM, with a one-second median sample
interval. These are observations, not fixed usage guarantees.
