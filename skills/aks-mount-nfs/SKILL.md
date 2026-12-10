---
name: aks-mount-nfs
description: >-
  Register an existing NFS export with Azure AKS and install a shared-volume
  injection webhook for new scorch Pods. Use for AKS NFS injection, configuring
  a Discovery supercomputer, or installing the siphy-s2r NFS webhook. Discover
  the target, verify active AKS RBAC Cluster Admin, propose a concise
  configuration, and perform one approved installation with admission checks.
  Not for VM host mounts, Azure storage provisioning, or network troubleshooting.
license: MIT
compatibility: Requires PowerShell 7.4+, Azure CLI, kubectl and an existing Azure AKS cluster/NFS export. Building the webhook requires a user-selected existing ACR with build/push access and AKS kubelet pull access. The AKS cluster must use managed Microsoft Entra integration; authentication uses Azure CLI without kubelogin.
metadata:
  author: Microsoft
  version: "1.1.0"
---

# AKS NFS mount injector

Install the webhook on **Azure AKS**, targeting **new Pods in `scorch` only**.
Regular and init containers receive the configured mount. Existing Pods and VM
hosts are unchanged.

**Before a first-time build:** the user must have an existing Azure Container
Registry (ACR), permission to build/publish there, and AKS kubelet permission
to pull its images. Ask the user to select the registry and repository before
uploading code; do not silently choose the first discovered registry or reuse
one from an earlier run. Local Docker builds still need to be pushed to that
registry. An approved prebuilt image from another AKS-accessible registry can
skip this build prerequisite.

Success means: the chosen PVC is registered and Bound, the webhook Deployment
is ready, and the API server returns the correct injected Pod specification.
**NFS connectivity, networking changes and filesystem I/O are out of scope.**

## 1. Discover and authenticate

1. Read [configuration](references/deployment-questions.md) and
   [operations](references/operations.md). Reuse answers already supplied;
   ask only for missing target, storage or build-registry information.
2. Discover the tenant/subscription and AKS resource with read-only Azure
   commands. For a Discovery supercomputer, follow its broker's
   `managedResourceGroupId`; do not guess a managed-group naming convention.
3. Verify `Microsoft.ContainerService/managedClusters` and the existing
   `scorch` namespace. Use a protected run directory outside every Git checkout.
4. Run the target preflight:

   ```powershell
   pwsh -NoProfile -File <skill>\scripts\Test-NfsInjectorPrerequisites.ps1 `
     -SubscriptionId <resolved-id> -ResourceGroup <aks-rg> `
     -ClusterName <aks-name> -RunDirectory <private-run-directory>
   ```

   It requires an active **Azure Kubernetes Service RBAC Cluster Admin**
   assignment at the cluster or an inherited scope, including group grants.
   Namespace-only grants, credential-access roles and unactivated PIM
   eligibility do not qualify. Effective Kubernetes permission checks must
   also pass. Never self-grant a role or use `--admin`.
5. The AKS cluster must use managed Microsoft Entra integration; preflight
   stops before downloading credentials for local-account clusters. Use
   `az aks get-credentials` for user configuration. Authentication uses the
   existing Azure CLI sign-in and an AKS bearer token;
   no `kubelogin` installation or invocation. Tokens are never printed or put
   in command-line arguments and are removed from the private kubeconfig when
   the command ends. Do not sign in on the user's behalf.

## 2. Propose the small set of necessary choices

6. Identify the existing NFS export or a suitable existing NFS PVC in `scorch`.
   BlobFuse/SMB claims are not NFS claims. If a claim is missing, `staticNfs`
   registers a StorageClass/PV/PVC for the existing export; it does not
   provision Azure storage. Otherwise reuse the existing Bound claim.
7. Present the [documented defaults](references/deployment-questions.md)
   together, rather than asking for each resource limit or certificate setting
   separately. Confirm the storage source, mount/access settings, image source,
   the user-selected ACR/repository when building,
   and installation scope. Never invent an NFS endpoint.
8. Use an approved compatible image digest or build the bundled `webhook`
   directory into the selected existing ACR. Verify caller build/push access
   separately from the AKS kubelet identity's pull access. AKS RBAC Cluster
   Admin does not grant ACR access. Explain the build context upload,
   destination and cost before publishing. If ACR or required access is
   missing, stop before building and ask the administrator to prepare it;
   do not create ACR or grant roles. For ABAC-enabled ACR, use the applicable caller/repository permissions
   instead of blindly running `--attach-acr`. Resolve the published digest.
9. Write the resolved JSON configuration in the private run directory, then
   invoke the runner's default `Plan` operation. Show exact resources and
   create/reuse decisions, claim source, mount, image digest, certificate
   settings, admission tests and the `scorch` activation change.

## 3. Install and verify

10. Obtain approval of that complete scope. Approval can cover installation,
    admission tests and activation together; do not ask again for the same
    approved stages. Native host permission prompts remain separate.
11. Run:

    ```powershell
    pwsh -NoProfile -File <skill>\scripts\Invoke-NfsInjector.ps1 `
      -ConfigPath <private-config.json> -RunDirectory <private-run-directory> `
      -Operation Install -Approve
    ```

    One invocation performs preflight once, registers configured static
    storage, waits for claim binding and backend readiness, tests admission
    while limited to labeled canaries, then activates ordinary `scorch` Pods
    and verifies an ordinary Pod with another server-side dry-run.
12. Inspect the actual results. Dry-runs verify volume/PVC references, regular
    and init mounts, opt-outs, namespace exclusion and API-server TLS trust.
    They create no storage-test Pods and perform no NFS reads or writes.
13. Stop on failure and report the failed stage and ledger state. Do not weaken
    TLS/RBAC, change networking, overwrite foreign resources, or claim success
    because `failurePolicy: Ignore` admitted an unmodified Pod.

## Finish and lifecycle

Report registered claims, ready webhook resources, image, enabled scope,
admission outcomes and explicitly **unverified NFS filesystem/network behavior**.
The staged `Deploy`, `Validate` and `Activate` operations remain available;
`Validate` also works after activation. It is read-only for the `scorch` label
and stops if that label was removed or disabled.

Restarting an existing workload requires separate, named approval. The helper
supports only a healthy RollingUpdate Deployment; never restart a namespace or
rerun Jobs automatically. `Disable` restores the original `scorch` label.
`Uninstall` removes owned webhook resources but preserves namespaces,
StorageClasses, PVs, PVCs and NFS data. See [recovery and renewal](references/operations.md).
