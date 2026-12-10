"""NFS injection for scorch Pods, adapted from microsoft/siphy-s2r (MIT)."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

from flask import Flask, jsonify, request
from werkzeug.exceptions import BadRequest, UnsupportedMediaType

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger(__name__)
LABEL = re.compile(r"^[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?$")


@dataclass(frozen=True)
class Configuration:
    namespace: str
    namespaces: tuple[str, ...]
    mode: str
    volume_name: str
    mount_path: str
    read_only: bool
    server: str = ""
    export: str = ""
    claims: dict[str, str] | None = None
    require_linux_selector: bool = False

    def __post_init__(self) -> None:
        names = (self.namespace, self.volume_name, *self.namespaces)
        if not self.namespaces or any(not LABEL.fullmatch(name) for name in names):
            raise ValueError("Namespace and volume names must be DNS labels")
        if self.namespace == "scorch":
            raise ValueError("Host the webhook outside scorch")
        if self.mode not in {"inline", "pvc"} or type(self.read_only) is not bool:
            raise ValueError("Explicit mode and Boolean readOnly are required")
        if not self.mount_path.startswith("/") or self.mount_path == "/":
            raise ValueError("An absolute, non-root mount path is required")
        if self.mode == "inline":
            if not self.server or not self.export.startswith("/"):
                raise ValueError("Direct NFS requires server and absolute export path")
        elif self.claims is None or any(
            not isinstance(self.claims.get(ns), str)
            or len(self.claims[ns]) > 253
            or not all(LABEL.fullmatch(part) for part in self.claims[ns].split("."))
            for ns in self.namespaces
        ):
            raise ValueError("Every allowed namespace requires an existing claim")

    @classmethod
    def from_environment(cls) -> Configuration:
        access = os.environ["READ_ONLY"]
        if access not in {"true", "false"}:
            raise ValueError("READ_ONLY must be true or false")
        namespaces = json.loads(os.environ["TARGET_NAMESPACES"])
        claims = json.loads(os.environ.get("PVC_CLAIMS", "{}"))
        if not isinstance(namespaces, list) or not all(
            isinstance(item, str) for item in namespaces
        ) or not isinstance(claims, dict):
            raise ValueError("Invalid namespace/claim configuration")
        return cls(
            namespace=os.environ["WEBHOOK_NAMESPACE"],
            namespaces=tuple(namespaces),
            mode=os.environ["VOLUME_MODE"],
            volume_name=os.environ["VOLUME_NAME"],
            mount_path=os.environ["MOUNT_PATH"],
            read_only=access == "true",
            server=os.environ.get("NFS_SERVER", ""),
            export=os.environ.get("NFS_PATH", ""),
            claims=claims,
            require_linux_selector=os.environ.get("REQUIRE_LINUX_SELECTOR", "false") == "true",
        )

    def volume(self, namespace: str) -> dict[str, Any]:
        if self.mode == "inline":
            source = {"server": self.server, "path": self.export}
            kind = "nfs"
        else:
            source = {"claimName": (self.claims or {})[namespace]}
            kind = "persistentVolumeClaim"
        return {"name": self.volume_name, kind: {**source, "readOnly": self.read_only}}


def mutation(pod: dict[str, Any], namespace: str, config: Configuration) -> list[dict[str, Any]]:
    if namespace != "scorch" or namespace not in config.namespaces:
        return []
    metadata = pod.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("Pod metadata must be an object")
    annotations = metadata.get("annotations", {})
    labels = metadata.get("labels", {})
    if not isinstance(annotations, dict) or not isinstance(labels, dict):
        raise ValueError("Pod annotations/labels must be objects")
    if (
        annotations.get("nfs-injection/skip") == "true"
        or labels.get("nfs-injection/skip") == "true"
    ):
        return []
    spec = pod.get("spec")
    if not isinstance(spec, dict):
        raise ValueError("Pod spec must be an object")
    if spec.get("os", {}).get("name") == "windows" or spec.get("nodeSelector", {}).get(
        "kubernetes.io/os"
    ) == "windows":
        raise ValueError("NFS injection supports Linux Pods only")
    if config.require_linux_selector and spec.get("nodeSelector", {}).get("kubernetes.io/os") != "linux":
        raise ValueError("Mixed-OS AKS requires an explicit Linux node selector")
    volumes = spec.get("volumes", [])
    if not isinstance(volumes, list):
        raise ValueError("Pod volumes must be an array")
    expected = config.volume(namespace)
    matching = [v for v in volumes if isinstance(v, dict) and v.get("name") == config.volume_name]
    if len(matching) > 1:
        raise ValueError("Duplicate injection volume")
    if matching:
        actual = matching[0].copy()
        source_kind = next(key for key in expected if key != "name")
        source = actual.get(source_kind)
        if isinstance(source, dict):
            actual[source_kind] = {"readOnly": False, **source}
        if actual != expected:
            raise ValueError("Injection volume name conflicts with an existing volume")
    patch: list[dict[str, Any]] = []
    if not matching:
        if "volumes" not in spec:
            patch.append({"op": "add", "path": "/spec/volumes", "value": []})
        patch.append({"op": "add", "path": "/spec/volumes/-", "value": expected})
    for category in ("containers", "initContainers"):
        containers = spec.get(category, [])
        if not isinstance(containers, list) or (category == "containers" and not containers):
            raise ValueError("Pod requires valid container arrays")
        for index, container in enumerate(containers):
            if not isinstance(container, dict):
                raise ValueError("Container must be an object")
            mounts = container.get("volumeMounts", [])
            if not isinstance(mounts, list):
                raise ValueError("Container volumeMounts must be an array")
            wanted = {
                "name": config.volume_name,
                "mountPath": config.mount_path,
                "readOnly": config.read_only,
            }
            existing = [
                m for m in mounts if isinstance(m, dict) and (
                    m.get("name") == config.volume_name or m.get("mountPath") == config.mount_path
                )
            ]
            if existing:
                actual = {"readOnly": False, **existing[0]}
                for key, default in (("subPath", ""), ("subPathExpr", ""), ("mountPropagation", "None")):
                    if actual.get(key) == default:
                        actual.pop(key)
                if len(existing) != 1 or actual != wanted:
                    raise ValueError("Injection mount conflicts with an existing container mount")
                continue
            path = f"/spec/{category}/{index}/volumeMounts"
            if "volumeMounts" not in container:
                patch.append({"op": "add", "path": path, "value": []})
            patch.append({"op": "add", "path": f"{path}/-", "value": wanted})
    return patch


def create_app(config: Configuration | None = None) -> Flask:
    settings = config if config is not None else Configuration.from_environment()
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

    @app.get("/healthz")
    def health() -> tuple[str, int]:
        return "ok", 200

    @app.post("/mutate")
    def mutate() -> Any:
        try:
            review = request.get_json()
        except (BadRequest, UnsupportedMediaType):
            LOG.error("Invalid AdmissionReview JSON")
            return jsonify({"error": "Invalid AdmissionReview JSON"}), 400
        incoming = review.get("request") if isinstance(review, dict) else None
        uid = incoming.get("uid") if isinstance(incoming, dict) else None
        if not isinstance(uid, str) or not uid:
            LOG.error("AdmissionReview UID missing")
            return jsonify({"error": "AdmissionReview UID required"}), 400
        response: dict[str, Any] = {"uid": uid, "allowed": True}
        try:
            if review.get("apiVersion") != "admission.k8s.io/v1" or review.get("kind") != "AdmissionReview":
                raise ValueError("Expected admission.k8s.io/v1 AdmissionReview")
            if incoming.get("operation") != "CREATE" or incoming.get("kind") != {
                "group": "", "version": "v1", "kind": "Pod"
            }:
                raise ValueError("Expected core/v1 Pod CREATE")
            pod = incoming.get("object")
            namespace = incoming.get("namespace")
            if not isinstance(pod, dict) or not isinstance(namespace, str):
                raise ValueError("Pod object and namespace required")
            patch = mutation(pod, namespace, settings)
            if patch:
                response.update(
                    patchType="JSONPatch",
                    patch=base64.b64encode(json.dumps(patch).encode()).decode(),
                )
            LOG.info("Admission uid=%s outcome=%s", uid, "mutated" if patch else "unchanged")
        except (ValueError, TypeError, AttributeError) as error:
            LOG.error("Admission uid=%s denied: %s", uid, error)
            response = {
                "uid": uid,
                "allowed": False,
                "status": {
                    "message": "NFS injection denied: invalid request or volume/mount conflict. See webhook logs for details.",
                    "code": 422,
                },
            }
        return jsonify({"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": response})

    return app
