# Operations and recovery

## Access and credentials

Use PowerShell 7.4+, Azure CLI and kubectl. Verify the actual Azure AKS resource
and obtain user configuration with `az aks get-credentials`, never `--admin`.
The cluster must use managed Microsoft Entra integration; local-account
clusters are rejected before credentials are downloaded.
Authentication uses an AKS bearer token from the Azure CLI
sign-in, not `kubelogin`. The command removes its token from the isolated
kubeconfig on exit; the next preflight refreshes it. Default kubeconfig,
persistent PATH and Azure subscription settings are not changed.

The user must have active **Azure Kubernetes Service RBAC Cluster Admin** at
the AKS resource or an inherited scope, directly or through a group.
Namespace-only assignments and unactivated PIM eligibility are insufficient.
Credential-access roles or custom grants do not replace this explicit
requirement. Effective operation checks remain mandatory; role presence does
not override deny assignments or policies. No role is automatically granted.

For a first-time build, require an existing user-selected ACR and repository
before uploading source. Local Docker builds must also publish an image that
AKS can pull. An approved prebuilt image can skip the build path.
For ACR, build/push permissions and kubelet pull permissions are different.
Classic registries commonly use AcrPull; ABAC registries require applicable
Repository Reader permissions and build caller authentication. Do not blindly
use `--attach-acr` or create a new registry. If access is missing, stop and
have the administrator prepare it; AKS RBAC Cluster Admin is not ACR access.

## Commands

```powershell
pwsh -NoProfile -File <skill>\scripts\Invoke-NfsInjector.ps1 `
  -ConfigPath <private-config.json> -RunDirectory <private-run-directory> `
  -Operation <operation>
```

| Operation | Effect |
| --- | --- |
| `Plan` (default) | Read-only checks plus private local TLS/manifest generation. Show resolved defaults and exact resource actions; no cluster writes. |
| `Install -Approve` | Require the reviewed plan. Run preflight once, deploy/register storage and webhook, verify admission, activate `scorch`, and verify ordinary Pod admission. |
| `Deploy -Approve` | Register configured static storage, wait for a Bound PVC and ready backend, then enable only this run's labeled canary admission. |
| `Validate` | Server-side dry-runs verify sources/mounts, opt-outs, namespace selection and API-server TLS trust. Works before or after activation. Read-only for the `scorch` label: stops if this run's label was removed or disabled. No test Pods, NFS reads/writes or connectivity probes. |
| `Activate -Approve` | Require passing verification and unchanged resources. Remove only the canary-run selector, then dry-run an ordinary `scorch` Pod. Repeating unchanged activation is a no-op. |
| `Inspect` | Report current Pod-spec coverage; not proof of filesystem accessibility. |
| `Recreate -Approve -Workload scorch/deployment` | Restart one selected healthy RollingUpdate Deployment and wait for its rollout. Never restart a namespace, delete all Pods or rerun Jobs. |
| `Disable -Approve` | Restore the original `scorch` opt-in label, checking its UID/current value. Existing Pods retain mounts. |
| `Uninstall -Approve` | Disable and remove owned webhook resources, registration first. Preserve namespaces, StorageClasses, PVs, PVCs and NFS data. |

`scorch` is the only eligible namespace in both the API selector and Python
mutation. The backend runs elsewhere. `nfs-injection/skip: "true"` works as a
Pod label or annotation. During initial verification, an additional
`nfs-injection/canary-run=<run-id>` selector protects ordinary Pods.

## What verification proves

- Static storage resources are accepted by AKS and the selected PVC is Bound.
- The webhook Deployment is ready.
- A server-side Pod CREATE returns the configured NFS/PVC volume and mounts in
  regular and init containers. Opt-outs and other namespaces are unchanged.
- Successful injected output proves that the API server reached the webhook
  with valid HTTPS trust; an unmodified Pod admitted under Ignore is a failure.

It does **not** prove NFS reachability, mount success, POSIX permissions,
performance or application file I/O. These are deliberately outside scope.
Existing PVC metadata must describe an NFS filesystem with suitable shared
access; BlobFuse, SMB and disk claims are not interchangeable.

## Failure and resume

Keep the non-secret ledger and reviewed configuration. It records resource
UIDs, original labels and completed stages. Hashes are independent of JSON
object-key ordering. Foreign resources are not adopted or overwritten.
Material configuration changes require a fresh run and reviewed plan.

Plan records the `scorch` namespace UID and current injection label. Deploy
checks both before cluster writes and checks them again before first recording
or changing the label. If either changed, generate and approve a new plan.
Older ledgers without this snapshot also require a new plan. The preview's
manifest is for inspection, not direct application: use only the lifecycle
script commands to retain TLS, ownership, readiness and approval safeguards.

An Install failure stops subsequent stages. Inspect the ledger and real
resources; do not infer success from a ledger flag alone. In particular, a
post-activation verification failure can leave `scorch` enabled while marking
verification incomplete. Show the exact Disable command rather than silently
rolling back shared changes or weakening policy.

Admission denials return a fixed diagnostic message rather than exception
details. Use the AdmissionReview request UID to find the detailed denial in
the webhook logs. The HTTPS health probe requires TLS 1.2 or newer and verifies
both the CA and Service DNS hostname.

Generated private keys are deleted locally after Secret installation. The
private kubeconfig retains public connection metadata but no command-issued
bearer token. Never put credentials, Secret payloads or generated certificates
in the checkout or deployment report.

## Renewal

Renewal is a separately approved administrator operation, not an unattended
operator. Generate a new CA/server pair for the exact Service DNS SANs, update
the webhook to trust overlapping old/new CAs, install the new Secret and roll
the backend, then verify admission before removing old trust. Gunicorn does
not reload TLS solely because a Secret file changed. Never alter the host
certificate store or disable certificate checks.

Changing mounts in already-running Pods or removing their mounts requires
separately approved recreation. Disable/Uninstall alone cannot edit immutable
Pod volume specifications.
