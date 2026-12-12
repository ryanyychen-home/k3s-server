import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch


# The target is Linux; let these unit tests also run on the Windows manager.
if sys.platform == "win32":
    sys.modules.setdefault("fcntl", MagicMock())
spec = importlib.util.spec_from_file_location(
    "bootstrap", Path(__file__).parents[1] / "scripts" / "bootstrap.py"
)
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.work = Path(self.directory.name)
        self.marker = self.work / "managed" / "identity"
        self.patch_marker = patch.object(bootstrap, "MARKER", self.marker)
        self.patch_marker.start()
        self.addCleanup(self.patch_marker.stop)
        self.patch_config = patch.object(bootstrap, "KUBECONFIG", self.work / "k3s.yaml")
        self.patch_config.start()
        self.addCleanup(self.patch_config.stop)

    def test_existing_unmanaged_cluster_is_rejected(self):
        bootstrap.KUBECONFIG.touch()
        with self.assertRaisesRegex(RuntimeError, "unmanaged"):
            bootstrap.claim_vm({"cluster_id": "new"})
        self.assertFalse(self.marker.exists())

    def test_managed_vm_identity_is_stable(self):
        bootstrap.claim_vm({"cluster_id": "mine"})
        bootstrap.claim_vm({"cluster_id": "mine"})
        with self.assertRaisesRegex(RuntimeError, "another cluster"):
            bootstrap.claim_vm({"cluster_id": "other"})

    def test_healthy_roots_alone_do_not_pass_readiness(self):
        apps = [{"metadata": {"name": name}, "status": {
            "sync": {"status": "Synced"}, "health": {"status": "Healthy"}
        }} for name in ("apps", "cluster")]
        with patch.object(bootstrap, "kubectl", return_value=json.dumps({"items": apps})), \
                patch.object(bootstrap.time, "monotonic", side_effect=[0, 0, 2]), \
                patch.object(bootstrap.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "mahjong-tracker: Missing/Missing"):
                bootstrap.wait_for_applications({"health_timeout_seconds": 1})

    def test_node_startup_retries_missing_api_and_node_until_ready(self):
        pending = json.dumps({"status": {"conditions": [{"type": "Ready", "status": "False"}]}})
        ready = json.dumps({"status": {"conditions": [{"type": "Ready", "status": "True"}]}})
        responses = [RuntimeError("API unavailable"), RuntimeError("Node not found"), pending, ready]
        with patch.object(bootstrap, "kubectl", side_effect=responses) as kubectl, \
                patch.object(bootstrap.time, "sleep"):
            bootstrap.wait_for_node("test-node")
        self.assertEqual(kubectl.call_count, 4)

    def test_firewall_initializes_empty_ruleset_before_inserting_rules(self):
        commands = []

        def run_command(*args, **kwargs):
            if args[:2] == ("ufw", "insert"):
                self.assertIn(("ufw", "allow", "22/tcp"), commands)
            commands.append(args)
            return "k3s version v1.34.3+k3s1" if args[-1] == "--version" else ""

        with patch.object(bootstrap, "run", side_effect=run_command), \
                patch.object(bootstrap, "write_private"), patch.object(bootstrap, "wait_for_node"):
            bootstrap.install_cluster({"ssh_port": 22, "cluster_id": "test-node",
                                       "k3s_version": "v1.34.3+k3s1", "traefik": {}}, self.work)

    def test_success_restarts_secret_consumers_and_waits_for_rollouts(self):
        names = ("apps", "cluster", "argocd", "cloudflared", "traefik-config",
                 "mahjong-tracker", "k3s-server-landing")
        apps = [{"metadata": {"name": name}, "status": {
            "sync": {"status": "Synced"}, "health": {"status": "Healthy"}
        }} for name in names]
        with patch.object(bootstrap, "kubectl", return_value=json.dumps({"items": apps})) as kubectl:
            bootstrap.wait_for_applications({"health_timeout_seconds": 60})
        restarts = [call for call in kubectl.call_args_list if "restart" in call.args]
        rollouts = [call for call in kubectl.call_args_list if "status" in call.args]
        self.assertEqual(len(restarts), 2)
        self.assertEqual(len(rollouts), 3)

    def test_delayed_scheduled_storage_is_bound_read_only_and_cleaned_up(self):
        claims = {"items": [{"metadata": {"name": "backups", "namespace": "example", "uid": "12345678-abcd"},
                             "spec": {"storageClassName": "local-path"}, "status": {"phase": "Pending"}}]}
        classes = {"items": [{"metadata": {"name": "local-path"}, "volumeBindingMode": "WaitForFirstConsumer"}]}
        with patch.object(bootstrap, "kubectl", side_effect=[json.dumps(claims), json.dumps(classes), "", ""]) as kubectl, \
                patch.object(bootstrap, "apply") as apply:
            bootstrap.bind_waiting_volumes()
        pod = apply.call_args.args[0]
        self.assertTrue(pod["spec"]["containers"][0]["volumeMounts"][0]["readOnly"])
        self.assertFalse(pod["spec"]["automountServiceAccountToken"])
        self.assertIn("delete", kubectl.call_args.args)

    def test_deployed_argocd_is_not_rolled_back_on_retry(self):
        config = {"argocd": {"helm": {"valuesObject": {}}}, "roots": {"apps": {}, "cluster": {}}}
        with patch.object(bootstrap, "run", return_value='[{"name":"argocd","status":"deployed"}]') as run, \
                patch.object(bootstrap, "kubectl"), patch.object(bootstrap, "apply") as apply:
            bootstrap.bootstrap_argocd(config, self.work, "helm")
        self.assertEqual(run.call_count, 1)
        self.assertEqual(apply.call_count, 2)

    def test_bootstrap_orders_credentials_before_gitops_and_readiness_last(self):
        configuration = self.work / "configuration.json"
        configuration.write_text(json.dumps({}))
        events = []
        with patch.object(bootstrap.os, "geteuid", return_value=0, create=True), \
                patch.object(bootstrap.fcntl, "flock"), \
                patch.object(bootstrap, "claim_vm"), \
                patch.object(bootstrap, "install_cluster", side_effect=lambda *a: events.append("k3s")), \
                patch.object(bootstrap, "install_helm", return_value="helm"), \
                patch.object(bootstrap, "install_credentials", side_effect=lambda *a: events.append("secrets")), \
                patch.object(bootstrap, "bootstrap_argocd", side_effect=lambda *a: events.append("gitops")), \
                patch.object(bootstrap, "wait_for_applications", side_effect=lambda *a: events.append("healthy")):
            bootstrap.main(configuration)
        self.assertEqual(events, ["k3s", "secrets", "gitops", "healthy"])


if __name__ == "__main__":
    unittest.main()
