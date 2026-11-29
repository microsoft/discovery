# Configuration and approvals

Azure AKS and the `scorch` application namespace are fixed requirements.
Discover resource identifiers rather than asking for tokens or pasted IDs.
Reuse the target and choices already supplied.

## Ask only what is missing

- Which Azure AKS resource, or Discovery supercomputer whose broker identifies it?
- Which existing NFS export or NFS PVC in `scorch`?
- Use the proposed mount/access settings and an existing image, or build the
  bundled source? For a build, which existing ACR and image repository should
  be used, and are builder/publisher and AKS kubelet pull permissions ready?
- Approve the complete installation preview, including any static claim
  registration, image publication, admission tests and `scorch` activation?

Verify active **Azure Kubernetes Service RBAC Cluster Admin** and effective
Kubernetes operations first. Missing access/PIM activation is administrator
work, not a role assignment performed by this skill.

## First-time build prerequisite

The build path requires an existing, user-selected ACR. Confirm:

1. The registry/repository and its Azure subscription.
2. The caller's ability to run the hosted build and publish, or build locally
   and push.
3. The AKS kubelet identity's ability to pull that image: AcrPull for a classic
   registry, or appropriate Repository Reader access for an ABAC registry.
4. Registry availability to AKS nodes.

Do not infer registry access from AKS RBAC Cluster Admin, silently select a
discovered registry, create ACR, enable admin credentials, or grant roles.
Missing ACR/access is a prerequisite for the administrator to resolve.
Local Docker builds still publish to the selected registry. Reusing an
approved prebuilt image avoids the build prerequisite.

## Required JSON inputs

`subscriptionId`, `resourceGroup`, `clusterName`, `volumeMode` and `image` are
required. `image` is an immutable `repository@sha256:<64 lowercase hex digits>`
reference, resolved after any approved build.

- `volumeMode: "inline"` additionally requires `nfsServer` and absolute
  `nfsPath`. This matches the original injector but does not use a PVC.
- `volumeMode: "pvc"` requires `claims: {"scorch": "<claim-name>"}`.
  Reuse an existing Bound NFS filesystem claim, or add `staticNfs` below to
  register a claim backed by an existing export.

```json
{
  "staticNfs": {
    "server": "<existing-NFS-server>",
    "path": "/<existing-export>",
    "capacity": "4Ti",
    "mountOptions": ["nfsvers=3", "proto=tcp"]
  }
}
```

Static registration creates a no-provisioner StorageClass with Immediate
binding, a Retain PV, and an explicitly bound ReadWriteMany filesystem PVC.
Capacity describes the existing export; no Azure storage allocation occurs.
Use the export's actual protocol/options, not the example blindly.
`pvName` and `storageClass` may override the derived names. These resources are
preserved by Uninstall.

## Visible defaults

Present these defaults in the preview and accept overrides. Do not require a
separate question for every setting.

| Setting | Default |
| --- | --- |
| `targetNamespaces` | `["scorch"]`; no other value is accepted. |
| `webhookNamespace`, `name` | `nfs-webhook`, `nfs-injector`; backend must be outside `scorch`. |
| `volumeName`, `mountPath` | `mount`, `/mount`, matching the upstream Python injector. |
| `readOnly` | `false`; Pod mounts are read/write, without testing file writes. |
| `failurePolicy`, `timeoutSeconds` | `Ignore`, 3. Ignore can admit Pods without mounts during webhook errors; explicit conflict denials still reject them. |
| `replicas` | 2. |
| `resources` | Requests: CPU `50m`, memory `64Mi`; limits: CPU `250m`, memory `256Mi`. |
| `testImage` | Same digest as `image`; admission-only tests do not run it. |
| `testNodeSelectors` | `[{"kubernetes.io/os":"linux"}]`; only used in dry-run Pod specifications. |
| `waitSeconds` | 300 per readiness/binding wait. |
| `tlsMode`, `certificateDays`, `caDays` | `generate`, 365, 730. |
| `nfsProtocol`, `nfsMountOptions`, `requireEncryptedNfs` | `node-default`, `[]`, `false`. |
| Static PV and class names | `<name>-pv`, `<name>-static`. |

Existing TLS uses `tlsMode: "existing"` and `caFile`, the public CA PEM matching
the existing `<name>-tls` Secret. Preflight verifies the certificate/key, SAN,
validity and chain; the Secret must include `tls.crt`, `tls.key`, and `ca.crt`.

Advanced protocol/options/encryption requirements are checked against existing
PVC metadata. Static registration cannot configure encrypted NFS; use a
compatible existing CSI claim when encryption is mandatory. No network,
export-policy, UID/GID or driver changes are made.

The former `canaryNamespace` input is no longer accepted. Legacy
`writeProbe: false` is accepted; `true` is rejected because filesystem and
network testing are outside this installation workflow.

## Consent boundaries

One approval may cover the exact image build/publication, static registration,
webhook installation, server-side admission checks and activation shown in the
preview. Configuration answers alone are not that approval. Changed scope or
resources require a new preview. Never treat an unavailable user or an example
as consent.

Existing workload recreation, role grants, infrastructure provisioning,
network changes, and destructive cleanup are not included. Recreation and
webhook removal need their own named approval; role/infrastructure/network
remediation is left to the administrator.
