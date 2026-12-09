import base64
import copy
import json
import logging
import http.server
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import jsonpatch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "webhook" / "app"))
from server import Configuration, create_app, mutation
from healthcheck import verify


class InjectionTests(unittest.TestCase):
    def setUp(self):
        self.config = Configuration(
            "webhook", ("scorch", "science", "canary"), "inline", "shared", "/mnt/shared",
            False, "nfs.example.invalid", "/export",
        )
        self.pod = {
            "metadata": {"name": "example"},
            "spec": {
                "containers": [{"name": "one"}, {"name": "two", "volumeMounts": []}],
                "initContainers": [{"name": "init", "restartPolicy": "Always"}],
            },
        }

    def admit(self, pod=None, namespace="scorch"):
        review = {
            "apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview",
            "request": {
                "uid": "test-request", "namespace": namespace, "operation": "CREATE",
                "kind": {"group": "", "version": "v1", "kind": "Pod"},
                "object": self.pod if pod is None else pod,
            },
        }
        result = create_app(self.config).test_client().post("/mutate", json=review)
        self.assertEqual(result.status_code, 200)
        return result.get_json()["response"]

    def test_patch_applies_to_regular_and_init_containers_and_is_idempotent(self):
        original = copy.deepcopy(self.pod)
        response = self.admit()
        patch = json.loads(base64.b64decode(response["patch"]))
        admitted = jsonpatch.apply_patch(self.pod, patch)
        self.assertEqual(self.pod, original)
        self.assertEqual(response["uid"], "test-request")
        self.assertEqual(admitted["spec"]["volumes"][0]["nfs"]["server"], "nfs.example.invalid")
        for container in admitted["spec"]["containers"] + admitted["spec"]["initContainers"]:
            self.assertEqual(container["volumeMounts"], [
                {"name": "shared", "mountPath": "/mnt/shared", "readOnly": False}
            ])
        self.assertEqual(mutation(admitted, "scorch", self.config), [])

    def test_compatible_existing_volume_fills_missing_mounts_and_preserves_unrelated_fields(self):
        pod = copy.deepcopy(self.pod)
        pod["spec"]["volumes"] = [
            {"name": "other", "emptyDir": {}},
            {"name": "shared", "nfs": {"server": "nfs.example.invalid", "path": "/export"}},
        ]
        pod["spec"]["containers"][0]["volumeMounts"] = [
            {"name": "other", "mountPath": "/work"},
            {"name": "shared", "mountPath": "/mnt/shared"},
        ]
        pod["spec"]["nodeSelector"] = {"custom": "preserve"}
        patch = mutation(pod, "scorch", self.config)
        admitted = jsonpatch.apply_patch(pod, patch)
        self.assertEqual(admitted["spec"]["volumes"], pod["spec"]["volumes"])
        self.assertEqual(admitted["spec"]["containers"][0], pod["spec"]["containers"][0])
        self.assertEqual(admitted["spec"]["nodeSelector"], {"custom": "preserve"})
        self.assertEqual(mutation(admitted, "scorch", self.config), [])

    def test_pvc_uses_the_request_namespace_and_read_only_in_both_places(self):
        self.config = Configuration(
            "webhook", ("scorch", "canary"), "pvc", "shared", "/mnt/shared",
            True, claims={"scorch": "scorch-claim", "canary": "canary-claim"},
        )
        response = self.admit()
        admitted = jsonpatch.apply_patch(self.pod, json.loads(base64.b64decode(response["patch"])))
        self.assertEqual(admitted["spec"]["volumes"], [
            {"name": "shared", "persistentVolumeClaim": {"claimName": "scorch-claim", "readOnly": True}}
        ])
        self.assertTrue(admitted["spec"]["initContainers"][0]["volumeMounts"][0]["readOnly"])

    def test_kubernetes_default_fields_preserve_compatible_mounts(self):
        pod = jsonpatch.apply_patch(self.pod, mutation(self.pod, "scorch", self.config))
        pod["spec"]["volumes"][0]["nfs"].pop("readOnly")
        for container in pod["spec"]["containers"] + pod["spec"]["initContainers"]:
            mount = container["volumeMounts"][0]
            mount.pop("readOnly")
            mount.update(subPath="", subPathExpr="", mountPropagation="None")
        self.assertEqual(mutation(pod, "scorch", self.config), [])

    def test_valid_dotted_pvc_name_is_injected(self):
        self.config = Configuration(
            "webhook", ("scorch",), "pvc", "shared", "/mnt/shared",
            False, claims={"scorch": "research.shared"},
        )
        response = self.admit()
        admitted = jsonpatch.apply_patch(self.pod, json.loads(base64.b64decode(response["patch"])))
        self.assertEqual(admitted["spec"]["volumes"][0]["persistentVolumeClaim"]["claimName"], "research.shared")

    def test_only_scorch_is_mutated_even_when_other_namespaces_are_configured(self):
        for mode in ("inline", "pvc"):
            self.config = Configuration(
                "webhook", ("scorch", "science", "canary"), mode, "shared", "/mnt/shared",
                False, "nfs.example.invalid", "/export",
                claims={"scorch": "scorch-claim", "science": "science-claim", "canary": "canary-claim"},
            )
            self.assertIn("patch", self.admit())
            pod = copy.deepcopy(self.pod)
            pod["metadata"]["namespace"] = "scorch"
            for namespace in ("science", "canary", "scorch-other", "Scorch", "webhook", "kube-system"):
                with self.subTest(mode=mode, namespace=namespace):
                    response = self.admit(pod, namespace=namespace)
                    self.assertTrue(response["allowed"])
                    self.assertNotIn("patch", response)
            self.assertNotIn("volumes", pod["spec"])

    def test_opt_out_and_namespace_exclusions_do_not_patch(self):
        for namespace in ("elsewhere", "webhook", "kube-system"):
            with self.subTest(namespace=namespace):
                self.assertNotIn("patch", self.admit(namespace=namespace))
        for field in ("annotations", "labels"):
            pod = copy.deepcopy(self.pod)
            pod["metadata"][field] = {"nfs-injection/skip": "true"}
            with self.subTest(field=field):
                self.assertNotIn("patch", self.admit(pod))

    def test_conflicts_are_protocol_correct_denials_not_silent_skips(self):
        for conflict in ("volume", "path", "readOnly", "subPath"):
            pod = copy.deepcopy(self.pod)
            if conflict == "volume":
                pod["spec"]["volumes"] = [{"name": "shared", "emptyDir": {}}]
            else:
                mount = {"name": "shared", "mountPath": "/mnt/shared"}
                if conflict == "path":
                    mount["name"] = "other"
                else:
                    mount[conflict] = True if conflict == "readOnly" else "subset"
                pod["spec"]["containers"][0]["volumeMounts"] = [mount]
            with self.subTest(conflict=conflict), self.assertLogs(level=logging.ERROR):
                response = self.admit(pod)
                self.assertFalse(response["allowed"])
                self.assertNotIn("patch", response)
                self.assertIn("conflict", response["status"]["message"])

    def test_denials_keep_exception_details_in_logs_only(self):
        detail = "private webhook diagnostic"
        for error_type in (ValueError, TypeError, AttributeError):
            with self.subTest(error=error_type.__name__):
                with patch("server.mutation", side_effect=error_type(detail)), self.assertLogs(
                    "server", level=logging.ERROR
                ) as logs:
                    response = self.admit()
                self.assertFalse(response["allowed"])
                self.assertEqual(response["uid"], "test-request")
                self.assertEqual(response["status"]["code"], 422)
                self.assertNotIn("patch", response)
                self.assertIn(detail, "\n".join(logs.output))
                self.assertNotIn(detail, json.dumps(response))

    def test_malformed_envelopes_and_arrays_fail_explicitly(self):
        with self.assertLogs(level=logging.ERROR):
            response = create_app(self.config).test_client().post("/mutate", json={})
            self.assertEqual(response.status_code, 400)
        pod = copy.deepcopy(self.pod)
        pod["spec"]["initContainers"] = None
        with self.assertLogs(level=logging.ERROR):
            self.assertFalse(self.admit(pod)["allowed"])

    def test_mixed_os_requires_linux_selector_and_does_not_change_scheduling(self):
        self.config = Configuration(
            "webhook", ("scorch",), "inline", "shared", "/mnt/shared",
            False, "nfs.example.invalid", "/export", require_linux_selector=True,
        )
        with self.assertLogs(level=logging.ERROR):
            self.assertFalse(self.admit()["allowed"])
        pod = copy.deepcopy(self.pod)
        pod["spec"]["nodeSelector"] = {"kubernetes.io/os": "linux"}
        self.assertTrue(self.admit(pod)["allowed"])
        pod["spec"]["nodeSelector"]["kubernetes.io/os"] = "windows"
        with self.assertLogs(level=logging.ERROR):
            self.assertFalse(self.admit(pod)["allowed"])


@unittest.skipUnless(shutil.which("pwsh"), "TLS integration test requires PowerShell 7")
class HttpsProbeTests(unittest.TestCase):
    def test_https_probe_verifies_ca_hostname_and_status(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "New-WebhookTls.ps1"
        with tempfile.TemporaryDirectory(prefix="nfs-https-") as directory:
            result = subprocess.run(
                ["pwsh", "-NoProfile", "-File", str(script), "-Namespace", "webhook",
                 "-ServiceName", "injector-svc", "-Days", "1", "-CaDays", "2",
                 "-OutDirectory", directory],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            class Handler(http.server.BaseHTTPRequestHandler):
                status = 200

                def do_GET(self):
                    self.send_response(self.status)
                    self.end_headers()

                def log_message(self, *args):
                    pass

            server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.maximum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(str(Path(directory) / "tls.crt"), str(Path(directory) / "tls.key"))
            server.socket = context.wrap_socket(server.socket, server_side=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                ca_file = str(Path(directory) / "ca.crt")
                verify("injector-svc.webhook.svc", "127.0.0.1", server.server_port, ca_file)
                with self.assertRaises(ssl.SSLCertVerificationError):
                    verify("wrong.example.invalid", "127.0.0.1", server.server_port, ca_file)
                Handler.status = 500
                with self.assertRaisesRegex(RuntimeError, "did not return 200"):
                    verify("injector-svc.webhook.svc", "127.0.0.1", server.server_port, ca_file)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
