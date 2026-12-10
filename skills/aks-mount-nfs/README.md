# Azure AKS NFS mount injector

Install a shared-volume webhook for **new `scorch` Pods only**. It covers
regular and init containers, not VM hosts or already-running Pods.

This skill uses an existing NFS export. It can register a static
StorageClass/PV/PVC in AKS, or reuse an existing Bound NFS claim. It does not
provision Azure storage, registries or networks, grant roles, or modify existing
application workloads.

## Before your first build: prepare ACR

Have an **existing Azure Container Registry (ACR) available to AKS** before
asking the skill to build the webhook:

- Choose the ACR and image repository explicitly; the skill does not create
  a registry or silently select one.
- Ensure you can run an ACR build and publish the image, or push an image
  built with local Docker.
- Ensure the AKS **kubelet identity** can pull from that registry: typically
  **AcrPull** for a classic registry, or **Container Registry Repository Reader**
  for an ABAC-enabled registry/repository.
- Ensure AKS nodes can access the registry. Kubernetes Cluster Admin access
  alone does not provide image-build or registry-pull permissions.

Local Docker is a build alternative, not a replacement for publishing the
image where AKS can pull it. If you already have an approved compatible image
digest in an AKS-accessible registry, you can skip building and do not need a
separate ACR for this skill.

## Use

Load this complete folder using your host's supported skill mechanism, with
[SKILL.md](SKILL.md) at the skill root. Where supported, copy the folder to
`.github/skills/aks-mount-nfs/` and start a new chat; verify activation rather
than assuming a file copy loaded the skill. Manual loading is also supported.

Example: "Configure my Discovery supercomputer with the NFS injection webhook
for scorch, using our existing NFS export."

The assistant discovers the target and verifies active **Azure Kubernetes
Service RBAC Cluster Admin**, proposes the documented defaults and exact
resources, and obtains approval. Only the target, NFS source/claim and image
or build ACR/repository must be supplied; overrides remain available.

```powershell
pwsh -NoProfile -File <skill>\scripts\Invoke-NfsInjector.ps1 `
  -ConfigPath <private-config.json> -RunDirectory <private-run-directory>

pwsh -NoProfile -File <skill>\scripts\Invoke-NfsInjector.ps1 `
  -ConfigPath <private-config.json> -RunDirectory <private-run-directory> `
  -Operation Install -Approve
```

Plan is read-only to the cluster. Install performs one preflight, registers
configured storage, waits for binding/backend readiness, checks admission while
limited to canaries, activates ordinary `scorch` Pods and verifies their
admission. Existing Pods are not restarted.

See [configuration and defaults](references/deployment-questions.md) and
[operations/recovery](references/operations.md).

## Verification scope

Success proves **Bound claims, ready webhook resources and correct
admission-time volume injection**, including API-server TLS trust, regular/init
mounts, opt-outs and namespace exclusion.

Network connectivity and NFS filesystem I/O are not tested or changed.
Server-side dry-runs do not create test Pods or read/write NFS files. Do not
describe installation as proof that an application can access the filesystem.

## Requirements

PowerShell 7.4+, Azure CLI, kubectl, an existing Azure AKS cluster with managed
Microsoft Entra integration and an NFS export,
and active AKS RBAC Cluster Admin at the cluster or an inherited scope.
Local-account clusters are rejected before any credential is downloaded.
Authentication uses `az aks get-credentials` and the Azure CLI
sign-in without installing or invoking kubelogin. Use a protected run directory
outside every Git checkout.

An immutable compatible image is required. For the build path, prepare the
ACR/access checklist above. Use `az acr build` or build locally with Docker and
push to the selected ACR; resolve the published digest before planning.

## Source and deliberate differences

Adapted from an MIT-licensed NFS admission webhook at source commit
`4d421509ba3536feca214c61ce499685e53b1af6`. The upstream repository requires
separate access; this skill includes the [adapted source](webhook/app/server.py)
and retained [MIT license](LICENSE).

Defaults follow the upstream Python injector's volume `mount` at `/mount`,
rather than the conflicting `/mnt/shared` README examples. Fresh CA/server
certificates replace demo keys; a production Gunicorn HTTPS server replaces
Flask's development server. The skill adds init-container coverage, compatible
volume reuse and explicit conflict denials. PVC mode actually references its
registered claim, unlike unused storage declarations beside an inline mount.

## Development checks

Use an isolated environment; restore requirements only when needed:

```powershell
python -m pip install -r .\skills\aks-mount-nfs\webhook\requirements.txt `
  -r .\skills\aks-mount-nfs\requirements-dev.txt
python -m unittest discover -s .\skills\aks-mount-nfs\tests -p "test_*.py"
pwsh -NoProfile -File .\skills\aks-mount-nfs\tests\Test-NfsInjector.ps1
agentskills validate .\skills\aks-mount-nfs
git --no-pager diff --check
```

The `agentskills` command comes from `skills-ref`. Tests independently apply
JSONPatch, verify TLS, compare rendering across processes, and mock Azure/AKS
for registration, admission, failure, activation and cleanup behavior. Offline
checks are not a substitute for the actual installation results.

Version 1.1.0 was validated with 11 Python tests, the PowerShell integration
harness (including cross-process rendering), skill metadata and catalog checks.
A live Azure AKS installation also completed: the static PVC became Bound,
both webhook replicas were ready on the published image digest, and admission
verification passed before and after activation. NFS networking and filesystem
I/O were deliberately not tested.
