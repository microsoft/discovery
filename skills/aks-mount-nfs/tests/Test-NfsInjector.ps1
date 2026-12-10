#Requires -Version 7.4
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$temp=Join-Path ([IO.Path]::GetTempPath()) "nfs-tests-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $temp | Out-Null
. (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath 'unused.json' -RunDirectory $temp

function Assert-True {
    param([bool]$Condition,[string]$Message)
    if (-not $Condition) { throw "FAIL: $Message" }
}
function Assert-Throws {
    param([scriptblock]$Action,[string]$Pattern)
    $caught=$false
    try { & $Action } catch {
        $caught=$true
        if ($_.Exception.Message -notmatch $Pattern) { throw }
    }
    Assert-True $caught "Expected error matching $Pattern"
}

$global:NfsTestCalls=[Collections.Generic.List[object]]::new()
$global:NfsTestDenied=$false
$global:NfsTestResourceType='Microsoft.ContainerService/managedClusters'
$global:NfsTestNamespaceLabel=$null
$global:NfsTestNamespaceUid='ns-uid'
$global:NfsTestNamespaceLabels=@{}
$global:NfsTestObjects=@{}
$global:NfsTestProbeHistory=[Collections.Generic.List[object]]::new()
$global:NfsTestDryRunPods=[Collections.Generic.List[object]]::new()
$global:NfsTestRoleAssignments=@(@{roleDefinitionName='Azure Kubernetes Service RBAC Cluster Admin';
    scope='/subscriptions/test/resourceGroups/test';principalType='Group'})
$global:NfsTestVolumeMode='inline'
$global:NfsTestFailInjection=$false
$global:NfsTestAadProfile=@{managed=$true;tenantId='test-tenant'}
function Get-TestAdmittedPod {
    param($Pod)
    if ($global:NfsTestFailInjection) { return $Pod }
    $registration=$global:NfsTestObjects['MutatingWebhookConfiguration/injector.webhook']
    $ns=$Pod.metadata.namespace
    if ($registration -and $global:NfsTestNamespaceLabels[$ns] -eq 'true') {
        $hook=$registration.webhooks[0]
        $namespaceNames=$hook.namespaceSelector.matchExpressions |
            Where-Object { $_.key -eq 'kubernetes.io/metadata.name' }
        $labels=$Pod.metadata.labels
        $annotations=$Pod.metadata.annotations
        $canaryMatches=-not $hook.objectSelector.Contains('matchLabels') -or
            -not $hook.objectSelector.matchLabels.Contains('nfs-injection/canary-run') -or
            $hook.objectSelector.matchLabels['nfs-injection/canary-run'] -eq $labels['nfs-injection/canary-run']
        if ($ns -in $namespaceNames.values -and $canaryMatches -and $labels['nfs-injection/skip'] -ne 'true' -and
            $annotations['nfs-injection/skip'] -ne 'true') {
            $volume=@{name='shared'}
            if ($global:NfsTestVolumeMode -eq 'pvc') { $volume.persistentVolumeClaim=@{claimName='registered-claim'} }
            else { $volume.nfs=@{server='nfs.example.invalid';path='/export'} }
            $Pod.spec.volumes=@($volume)
            foreach ($container in @($Pod.spec.containers)+@($Pod.spec.initContainers)) {
                $container.volumeMounts=@(@{name='shared';mountPath='/mnt/shared'})
            }
        }
    }
    return $Pod
}
function az {
    $global:NfsTestCalls.Add(@($args)); $global:LASTEXITCODE=0
    if ($args -contains 'account' -and $args -contains 'show') {
        return '{"tenantId":"test-tenant","user":{"type":"user","name":"test-user"}}'
    }
    if ($args -contains 'signed-in-user') { return '00000000-0000-0000-0000-000000000001' }
    if ($args -contains 'assignment' -and $args -contains 'list') {
        return (ConvertTo-Json -InputObject @($global:NfsTestRoleAssignments) -Depth 10)
    }
    if ($args -contains 'show') {
        return (@{type=$global:NfsTestResourceType;provisioningState='Succeeded';id='/subscriptions/test/resourceGroups/test/providers/Microsoft.ContainerService/managedClusters/test';
            fqdn='aks.example.invalid';privateFqdn=$null;kubernetesVersion='1.34.0';aadProfile=$global:NfsTestAadProfile} | ConvertTo-Json)
    }
    if ($args -contains 'get-credentials') { return '' }
    if ($args -contains 'get-access-token') {
        return '{"accessToken":"test-only-placeholder","expiresOn":"2030-01-01 00:00:00","tenant":"test-tenant"}'
    }
    throw 'Unexpected Azure command in offline tests'
}
function kubectl {
    $global:NfsTestCalls.Add(@($args)); $global:LASTEXITCODE=0
    if ($args -contains 'can-i') {
        if ($global:NfsTestDenied) { $global:LASTEXITCODE=1; return 'no' }; return 'yes'
    }
    if ($args -contains 'view') { return '{"clusters":[{"cluster":{"server":"https://aks.example.invalid"}}],"users":[{"name":"caller","user":{}}]}' }
    if ($args -contains 'get') {
        $index=[array]::IndexOf($args,'get'); $kind=$args[$index+1]
        if ($kind -eq 'nodes') { return '{"items":[{"metadata":{"name":"node","labels":{"kubernetes.io/os":"linux","agentpool":"research"}}}]}' }
        if ($kind -eq 'namespace') {
            $name=$args[$index+2]
            $labels=@{}
            $value=if ($global:NfsTestNamespaceLabels.Contains($name)) { $global:NfsTestNamespaceLabels[$name] } else { $global:NfsTestNamespaceLabel }
            if ($null -ne $value) { $labels['nfs-injection/enabled']=$value }
            return (@{apiVersion='v1';kind='Namespace';metadata=@{name=$name;uid=$global:NfsTestNamespaceUid;resourceVersion='1';labels=$labels}} | ConvertTo-Json -Depth 10)
        }
        if ($kind -in @('mutatingwebhookconfigurations','pods','deployments')) { return '{"items":[]}' }
        $name=$args[$index+2]
        if ($kind -eq 'pvc') { $kind='PersistentVolumeClaim' }
        if ($kind -eq 'pv') { $kind='PersistentVolume' }
        if ($global:NfsTestObjects.Contains("$kind/$name")) { return ($global:NfsTestObjects["$kind/$name"] | ConvertTo-Json -Depth 100) }
        return ''
    }
    if ($args -contains '--dry-run=client') { return 'validated' }
    if ($args -contains '--dry-run=server') {
        if ($args -contains 'create') {
            $pod=($input | Out-String) | ConvertFrom-Json -AsHashtable
            $admitted=Get-TestAdmittedPod $pod
            $global:NfsTestDryRunPods.Add($admitted)
            return ($admitted | ConvertTo-Json -Depth 100)
        }
        return 'validated'
    }
    if ($args -contains 'apply') {
        $object=($input | Out-String) | ConvertFrom-Json -AsHashtable
        if ($object.kind -eq 'Pod') {
            $object=Get-TestAdmittedPod $object
            $object.status=@{phase='Succeeded'}
            $global:NfsTestProbeHistory.Add($object)
        }
        $object.metadata.uid="$($object.kind)-$($object.metadata.name)"
        $object.metadata.resourceVersion='1'; $object.metadata.generation=1
        if ($object.kind -eq 'PersistentVolumeClaim') { $object.status=@{phase='Bound'} }
        $global:NfsTestObjects["$($object.kind)/$($object.metadata.name)"]=$object
        return ($object | ConvertTo-Json -Depth 100)
    }
    if ($args -contains 'patch') {
        $index=[array]::IndexOf($args,'patch'); $kind=$args[$index+1]; $name=$args[$index+2]
        $index=[array]::IndexOf($args,'-p')
        $patch=$args[$index+1] | ConvertFrom-Json -AsHashtable
        $last=$patch[-1]
        if ($kind -eq 'MutatingWebhookConfiguration') {
            $object=$global:NfsTestObjects["$kind/$name"]
            Assert-True ($patch[0].value -eq $object.metadata.resourceVersion) 'Activation patch uses resourceVersion precondition'
            Assert-True ($patch[1].value -eq $object.webhooks[0].objectSelector.matchLabels['nfs-injection/canary-run']) 'Activation removes only this run''s canary gate'
            $object.webhooks[0].objectSelector.matchLabels.Remove('nfs-injection/canary-run')
            $object.metadata.resourceVersion=([int]$object.metadata.resourceVersion+1).ToString()
            return ($object | ConvertTo-Json -Depth 100)
        }
        $global:NfsTestNamespaceLabels[$name]=if ($last.op -eq 'remove') { $null } else { $last.value }
        return 'patched'
    }
    if ($args -contains 'delete') {
        $index=[array]::IndexOf($args,'delete')
        $global:NfsTestObjects.Remove("$($args[$index+1])/$($args[$index+2])")
        return 'deleted'
    }
    if ($args -contains 'wait' -or $args -contains 'logs') { return 'probe succeeded' }
    if ($args -contains 'rollout') { return 'ready' }
    throw 'Unexpected Kubernetes mutation in offline tests'
}

$config=@{
    subscriptionId='00000000-0000-0000-0000-000000000000';resourceGroup='test';clusterName='test'
    webhookNamespace='webhook';name='injector';targetNamespaces=@('scorch')
    volumeMode='inline';volumeName='shared';mountPath='/mnt/shared';readOnly=$false
    nfsServer='nfs.example.invalid';nfsPath='/export';nfsProtocol='node-default';requireEncryptedNfs=$false;nfsMountOptions=@()
    failurePolicy='Ignore';timeoutSeconds=3;replicas=2
    resources=@{requests=@{cpu='50m';memory='64Mi'};limits=@{cpu='250m';memory='256Mi'}}
    image="example.invalid/webhook@sha256:$('a'*64)";testImage="example.invalid/probe@sha256:$('b'*64)"
    testNodeSelectors=@(@{'kubernetes.io/os'='linux';agentpool='research'})
    writeProbe=$false;waitSeconds=60;tlsMode='generate';certificateDays=30;caDays=60
}
$path=Join-Path $temp 'config.json'
try {
    foreach ($file in Get-ChildItem -LiteralPath (Join-Path $root 'scripts') -Filter '*.ps1') {
        $errors=$null; $tokens=$null
        [Management.Automation.Language.Parser]::ParseFile($file.FullName,[ref]$tokens,[ref]$errors) | Out-Null
        Assert-True ($errors.Count -eq 0) "PowerShell syntax: $($file.Name)"
    }
    Write-JsonFile $path $config
    $parsed=Read-Configuration $path
    Assert-True ($parsed.volumeMode -eq 'inline') 'Answered config validates'
    $minimal=@{subscriptionId=$config.subscriptionId;resourceGroup='test';clusterName='test';volumeMode='inline';
        image=$config.image;nfsServer='nfs.example.invalid';nfsPath='/export'}
    Write-JsonFile $path $minimal
    $proposed=Read-Configuration $path
    Assert-True ($proposed.mountPath -eq '/mount' -and $proposed.volumeName -eq 'mount' -and
        $proposed.testImage -eq $config.image -and $proposed.failurePolicy -eq 'Ignore') 'Visible defaults match upstream mounts and avoid a separate test image'
    Write-JsonFile $path $config
    foreach ($namespaces in @(@('science'),@('scorch','science'),@('scorch','scorch'))) {
        $config.targetNamespaces=$namespaces; Write-JsonFile $path $config
        Assert-Throws { Read-Configuration $path } 'only scorch Pods'
    }
    $config.targetNamespaces=@('scorch'); $config.webhookNamespace='scorch'; Write-JsonFile $path $config
    Assert-Throws { Read-Configuration $path } 'Host the webhook outside scorch'
    $config.webhookNamespace='webhook'
    $config.requireEncryptedNfs=$true; Write-JsonFile $path $config
    Assert-Throws { Read-Configuration $path } 'Direct inline NFS cannot enforce'
    $config.requireEncryptedNfs=$false; $config.failurePolicy='invalid'; Write-JsonFile $path $config
    Assert-Throws { Read-Configuration $path } 'Select Ignore or Fail'
    $config.failurePolicy='Ignore'; Write-JsonFile $path $config

    $run=Initialize-Run (Join-Path $temp 'run')
    $credentialFixture=@{
        users=@(@{name='caller';user=@{exec=@{command='kubelogin';args=@('get-token')}}})
        clusters=@(@{name='aks';cluster=@{server='https://aks.example.invalid';'certificate-authority-data'='test-public-ca'}})
    }
    $aksFixture=@{aadProfile=@{managed=$true;tenantId='test-tenant'}}
    $authentication=Set-AksAzureCliAuthentication $run $credentialFixture $aksFixture $config.subscriptionId
    $saved=Get-Content -LiteralPath $run.kubeconfig -Raw | ConvertFrom-Json -AsHashtable
    Assert-True (-not $saved.users[0].user.Contains('exec') -and $saved.users[0].user.token -eq 'test-only-placeholder') 'Azure CLI token replaces the plugin without invoking it'
    Assert-True ($saved.clusters[0].cluster['certificate-authority-data'] -eq 'test-public-ca') 'Authentication preserves the selected server CA'
    Assert-True ($authentication.method -eq 'Azure CLI bearer token' -and -not $authentication.Contains('accessToken')) 'Authentication report never includes the token'
    Set-AksAzureCliAuthentication $run $saved $aksFixture $config.subscriptionId | Out-Null
    $tokenCalls=@($global:NfsTestCalls | Where-Object { $_ -contains 'get-access-token' })
    Assert-True ($tokenCalls.Count -eq 2 -and $tokenCalls[0] -contains '6dae42f8-4368-4678-94ff-3960e28e3630') 'Repeat preflight refreshes the token for the AKS audience'
    Assert-True ($tokenCalls[0] -contains '--subscription' -and $tokenCalls[0] -notcontains '--tenant') 'Azure CLI uses one explicit subscription selector'
    Assert-Throws { Set-AksAzureCliAuthentication $run $saved @{aadProfile=@{managed=$true;tenantId='wrong-tenant'}} $config.subscriptionId } 'token tenant does not match'
    Assert-Throws { Set-AksAzureCliAuthentication $run $saved @{aadProfile=@{managed=$false}} $config.subscriptionId } 'managed Microsoft Entra'
    $clusterId='/subscriptions/test/resourceGroups/test/providers/Microsoft.ContainerService/managedClusters/test'
    $roleResult=Assert-AksRbacClusterAdminRole $config.subscriptionId $clusterId
    Assert-True ($roleResult.grants[0].principalType -eq 'Group') 'Active inherited group Cluster Admin grant is accepted'
    $roleCall=@($global:NfsTestCalls | Where-Object { $_ -contains 'assignment' })[-1]
    Assert-True ($roleCall -contains '--include-groups' -and $roleCall -contains '--include-inherited') 'Role lookup includes active group and inherited grants'
    foreach ($grants in @(
        @(),
        @(@{roleDefinitionName='Azure Kubernetes Service RBAC Cluster Admin';scope="$clusterId/namespaces/scorch";principalType='User'}),
        @(@{roleDefinitionName='Azure Kubernetes Service Cluster Admin Role';scope=$clusterId;principalType='User'})
    )) {
        $global:NfsTestRoleAssignments=$grants
        $before=$global:NfsTestCalls.Count
        Assert-Throws { Test-NfsPrerequisites $run $config.subscriptionId $config.resourceGroup $config.clusterName $null } 'requires an active'
        $after=@($global:NfsTestCalls.ToArray() | Select-Object -Skip $before)
        Assert-True (@($after | Where-Object { $_ -contains 'get-credentials' -or $_ -contains 'can-i' }).Count -eq 0) 'Missing, namespace-only or credential-only role stops preflight before Kubernetes access'
    }
    $global:NfsTestRoleAssignments=@(@{roleDefinitionName='Azure Kubernetes Service RBAC Cluster Admin';scope=$clusterId;principalType='User'})
    Assert-AksRbacClusterAdminRole $config.subscriptionId $clusterId | Out-Null
    $global:NfsTestRoleAssignments=@(@{roleDefinitionName='Azure Kubernetes Service RBAC Cluster Admin';
        scope='/providers/Microsoft.Management/managementGroups/inherited-parent';principalType='Group'})
    Assert-AksRbacClusterAdminRole $config.subscriptionId $clusterId | Out-Null
    $global:NfsTestDenied=$true
    Assert-Throws { Test-NfsPrerequisites $run $config.subscriptionId $config.resourceGroup $config.clusterName $null } 'permissions are denied or unknown'
    $global:NfsTestDenied=$false; $global:NfsTestResourceType='Other.Cloud/cluster'
    Assert-Throws { Test-NfsPrerequisites $run $config.subscriptionId $config.resourceGroup $config.clusterName $null } 'Azure AKS'
    $global:NfsTestResourceType='Microsoft.ContainerService/managedClusters'
    foreach ($aadProfile in @($null,@{managed=$false})) {
        $global:NfsTestAadProfile=$aadProfile
        $localRun=Initialize-Run (Join-Path $temp "local-account-$([guid]::NewGuid().ToString('N'))")
        $before=$global:NfsTestCalls.Count
        Assert-Throws { Test-NfsPrerequisites $localRun $config.subscriptionId $config.resourceGroup $config.clusterName $null } 'managed Microsoft Entra'
        $after=@($global:NfsTestCalls.ToArray() | Select-Object -Skip $before)
        Assert-True (@($after | Where-Object { $_ -contains 'get-credentials' -or $_ -contains '--kubeconfig' }).Count -eq 0) 'Non-Entra clusters stop before any local-account credential is downloaded or used'
        Assert-True (-not (Test-Path -LiteralPath $localRun.kubeconfig)) 'No local-account kubeconfig is left in the run directory'
    }
    $global:NfsTestAadProfile=@{managed=$true;tenantId='test-tenant'}
    Assert-Throws { Invoke-Native pwsh @('-NoProfile','-Command','exit 7') } 'exit code 7'

    $bundle=New-WebhookCertificate 'webhook' 'injector-svc' 30 60
    Assert-Throws { Test-WebhookCertificate $bundle.certificate $bundle.key $bundle.ca 'wrong.webhook.svc' } 'SAN'
    $other=New-WebhookCertificate 'webhook' 'other-svc' 30 60
    Assert-Throws { Test-WebhookCertificate $bundle.certificate $bundle.key $other.ca 'injector-svc.webhook.svc' } 'chain did not validate'
    $formattedSecret=@{type='kubernetes.io/tls';data=@{
        'tls.crt'=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($bundle.certificate))
        'tls.key'=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($bundle.key))
        'ca.crt'=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($bundle.ca.Replace("`n","`r`n")))}}
    Test-WebhookSecret $formattedSecret $bundle.ca 'injector-svc.webhook.svc' | Out-Null
    $leaf=[Security.Cryptography.X509Certificates.X509Certificate2]::CreateFromPem($bundle.certificate,$bundle.key)
    try {
        Assert-True $leaf.HasPrivateKey 'Certificate/key match'
        $sans=$leaf.Extensions | Where-Object { $_.Oid.Value -eq '2.5.29.17' }
        Assert-True ($sans.Format($false) -match 'injector-svc.webhook.svc') 'Required Service DNS SAN'
    } finally { $leaf.Dispose() }
    $objects=Get-ResourceObjects $run $config $bundle.ca $false
    $deployment=$objects.items | Where-Object kind -eq 'Deployment'
    Assert-True ($deployment.spec.replicas -eq 2) 'Explicit replica count rendered'
    $env=$deployment.spec.template.spec.containers[0].env
    Assert-True (($env | Where-Object name -eq 'TARGET_NAMESPACES').value -eq '["scorch"]') 'Runtime target is only scorch'
    Assert-True (-not $deployment.spec.template.spec.automountServiceAccountToken) 'No Kubernetes API credential mounted'
    $hook=($objects.items | Where-Object kind -eq 'MutatingWebhookConfiguration').webhooks[0]
    $nameSelector=$hook.namespaceSelector.matchExpressions | Where-Object key -eq 'kubernetes.io/metadata.name'
    Assert-True ($nameSelector.operator -eq 'In' -and $nameSelector.values.Count -eq 1 -and $nameSelector.values[0] -eq 'scorch') 'API selector never includes another namespace'
    Assert-True ($hook.objectSelector.matchLabels['nfs-injection/canary-run'] -eq $run.runId) 'Initial scope matches only this run''s canary Pods'
    Assert-True ((Get-ObjectHash @{a=1;b=@(2,3)}) -eq (Get-ObjectHash ([ordered]@{b=@(2,3);a=1}))) 'Approval hash ignores object key ordering'
    Assert-True ((Get-ObjectHash @{a=1;b=@(2,3)}) -ne (Get-ObjectHash @{a=1;b=@(3,2)})) 'Approval hash preserves array ordering'
    $renderScript=@"
. '$root\scripts\NfsInjector.Common.ps1'
`$c=Read-Configuration '$path'
Get-ObjectHash (Get-ResourceObjects @{runId='render-fixture'} `$c 'public-ca-fixture' `$false)
"@
    $first=Invoke-Native pwsh @('-NoProfile','-Command',$renderScript)
    $second=Invoke-Native pwsh @('-NoProfile','-Command',$renderScript)
    Assert-True ($first -eq $second) 'Separate PowerShell processes produce the same reviewed manifest hash'
    $config.volumeMode='pvc'; $config.claims=@{scorch='existing-claim'}; Write-JsonFile $path $config
    $pvcConfig=Read-Configuration $path
    $pvcObjects=Get-ResourceObjects $run $pvcConfig $bundle.ca $false
    $pvcEnv=($pvcObjects.items | Where-Object kind -eq 'Deployment').spec.template.spec.containers[0].env
    Assert-True (($pvcEnv | Where-Object name -eq 'PVC_CLAIMS').value -eq '{"scorch":"existing-claim"}') 'Canary reuses the scorch PVC without a cross-namespace claim'
    $config.volumeMode='inline'; $config.Remove('claims'); Write-JsonFile $path $config

    $global:NfsTestCalls.Clear()
    $plan=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') |
        ConvertFrom-Json -AsHashtable
    Assert-True ($plan.canaryPodCount -eq 0 -and $plan.admissionDryRunCount -eq 6) 'Preview promises only admission dry-runs, not NFS filesystem tests'
    Assert-True ($plan.configuration.mountPath -eq '/mnt/shared') 'Plan preserves administrator choices'
    Assert-True (@($plan.actions | Where-Object { -not $_.Contains('action') }).Count -eq 0) 'Every previewed resource or label change has an action'
    Assert-True ($plan.canaryNamespace -eq 'scorch') 'Preview places the canary inside scorch'
    Assert-True (@($plan.commands | Where-Object { $_ -notmatch '^pwsh -NoProfile -File ' }).Count -eq 0) 'Preview exposes only lifecycle script commands'
    $mutations=@($global:NfsTestCalls | Where-Object {
        ($_ -notcontains 'can-i') -and (($_ -contains 'patch') -or ($_ -contains 'create') -or ($_ -contains 'delete') -or
        (($_ -contains 'apply') -and $_ -notcontains '--dry-run=client'))
    })
    Assert-True ($mutations.Count -eq 0) 'Plan performs no cluster writes'
    Assert-True (@($global:NfsTestCalls | Where-Object { $_ -notcontains 'aks' -and $_ -contains '--context' -and $_ -notcontains '--kubeconfig' }).Count -eq 0) 'Kubernetes commands use isolated kubeconfig'
    Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Deploy } 'requires explicit approval'
    $plannedRun=Initialize-Run (Join-Path $temp 'planned')
    $plannedLedger=Get-Ledger $plannedRun
    Assert-True ($plannedLedger.plannedNamespaceLabel.uid -eq 'ns-uid' -and
        $null -eq $plannedLedger.plannedNamespaceLabel.original) 'Plan persists the namespace UID and absent label'
    foreach ($change in @('label','uid')) {
        if ($change -eq 'label') { $global:NfsTestNamespaceLabels.scorch='false' }
        else { $global:NfsTestNamespaceUid='replacement-uid' }
        $global:NfsTestCalls.Clear()
        Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory $plannedRun.directory -Operation Deploy -Approve } 'Namespace (label|UID) changed since Plan'
        $writes=@($global:NfsTestCalls | Where-Object {
            ($_ -notcontains 'can-i') -and (($_ -contains 'patch') -or ($_ -contains 'create') -or ($_ -contains 'delete') -or
            (($_ -contains 'apply') -and $_ -notcontains '--dry-run=client'))
        })
        Assert-True ($writes.Count -eq 0) 'Namespace drift stops deployment before any cluster writes'
        $unchangedLedger=Get-Ledger $plannedRun
        Assert-True ($unchangedLedger.labels.Count -eq 0 -and $unchangedLedger.resources.Count -eq 0) 'Namespace drift is not adopted into the ownership ledger'
        $global:NfsTestNamespaceLabels.Remove('scorch')
        $global:NfsTestNamespaceUid='ns-uid'
    }
    $global:NfsTestNamespaceLabels.scorch='false'
    Assert-Throws { Set-InjectionLabel $plannedRun $plannedLedger 'scorch' $false } 'Namespace label changed since Plan'
    Assert-True ($plannedLedger.labels.Count -eq 0) 'Label drift immediately before labeling is not recorded as original'
    $global:NfsTestNamespaceLabels.Remove('scorch')
    $deployed=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Deploy -Approve |
        ConvertFrom-Json -AsHashtable
    Assert-True ($deployed.stage -eq 'installed-canary-only') 'Approved deployment completes the canary-only stage'
    Assert-True ($global:NfsTestNamespaceLabels.scorch -eq 'true' -and $global:NfsTestNamespaceLabels.Count -eq 1) 'Deployment labels only scorch'
    Assert-True ($global:NfsTestObjects['MutatingWebhookConfiguration/injector.webhook'].webhooks[0].objectSelector.matchLabels.Count -eq 1) 'Ordinary scorch Pods remain outside the canary-only scope'
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $temp 'planned\tls.key'))) 'Transient private key removed after Secret installation'
    Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Activate -Approve } 'Successful canary validation'
    $secret=$global:NfsTestObjects['Secret/injector-tls']
    $owner=$secret.metadata.annotations['nfs-injection/run-id']
    $secret.metadata.annotations['nfs-injection/run-id']='foreign'
    Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') } 'foreign resource'
    $secret.metadata.annotations['nfs-injection/run-id']=$owner
    $verified=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Validate |
        ConvertFrom-Json -AsHashtable
    Assert-True ($verified.stage -eq 'admission-verified') 'Same-namespace admission validation completes before activation'
    Assert-True ($global:NfsTestProbeHistory.Count -eq 0) 'No storage or connectivity probe Pods are created'
    Assert-True ($global:NfsTestDryRunPods.Count -eq 5) 'Every ordinary canary has a server-side dry-run'
    foreach ($pod in $global:NfsTestDryRunPods) {
        $injected=$pod.spec.Contains('volumes') -and @($pod.spec.volumes | Where-Object name -eq 'shared').Count -gt 0
        if ($pod.metadata.name -match '-none$') {
            Assert-True ($pod.metadata.namespace -eq 'scorch' -and $injected) 'Positive canary is injected only inside scorch'
        } else {
            Assert-True (-not $injected) 'Unlabeled, opted-out, and backend-namespace probes are never injected'
        }
    }
    Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Activate } 'requires explicit approval'
    $registration=$global:NfsTestObjects['MutatingWebhookConfiguration/injector.webhook']
    $registration.metadata.resourceVersion='changed'
    Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Activate -Approve } 'Installation changed after validation'
    $registration.metadata.resourceVersion='1'
    $activated=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Activate -Approve |
        ConvertFrom-Json -AsHashtable
    Assert-True ($activated.stage -eq 'activated') 'Separately approved activation completes'
    Assert-True (-not $registration.webhooks[0].objectSelector.matchLabels.Contains('nfs-injection/canary-run')) 'Activation removes the canary gate'
    $nameSelector=$registration.webhooks[0].namespaceSelector.matchExpressions | Where-Object key -eq 'kubernetes.io/metadata.name'
    Assert-True ($nameSelector.values.Count -eq 1 -and $nameSelector.values[0] -eq 'scorch') 'Activation preserves the scorch-only namespace selector'
    Assert-True ($registration.webhooks[0].objectSelector.matchExpressions[0].key -eq 'nfs-injection/skip') 'Activation preserves opt-out selection'
    $repeat=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Activate -Approve |
        ConvertFrom-Json -AsHashtable
    Assert-True $repeat.alreadyActive 'Repeated activation is an inspected no-op'
    $reverified=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Validate |
        ConvertFrom-Json -AsHashtable
    Assert-True $reverified.alreadyActive 'Active installations can be revalidated without disabling injection'
    foreach ($label in @($null,'false')) {
        $global:NfsTestNamespaceLabels.scorch=$label
        $global:NfsTestCalls.Clear()
        Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'planned') -Operation Validate } 'Validate is read-only'
        Assert-True (@($global:NfsTestCalls | Where-Object { $_ -notcontains 'can-i' -and $_ -contains 'patch' }).Count -eq 0) 'Unapproved Validate never re-enables a removed or disabled scorch label'
        Assert-True ($global:NfsTestNamespaceLabels.scorch -eq $label) 'Administrator label change is preserved'
    }
    $global:NfsTestNamespaceLabels.scorch='true'

    Assert-Throws { Assert-Owned $run @{metadata=@{annotations=@{}}} } 'foreign resource'
    $ledger=Get-Ledger $run
    $ledger.plannedNamespaceLabel=@{uid='ns-uid';original=$null}
    Assert-Throws { Set-InjectionLabel $run $ledger 'science' $false } 'Only the scorch namespace'
    $global:NfsTestNamespaceLabels.scorch=$null
    Set-InjectionLabel $run $ledger 'scorch' $false
    Assert-True ($null -eq $ledger.labels.scorch.original) 'Original absent label preserved'
    $global:NfsTestNamespaceLabels.scorch='someone-else'
    Assert-Throws { Set-InjectionLabel $run $ledger 'scorch' $true } 'changed outside this run'
    $global:NfsTestNamespaceLabel=$null

    $global:NfsTestObjects=@{}; $global:NfsTestNamespaceLabels=@{}
    $global:NfsTestDryRunPods.Clear(); $global:NfsTestProbeHistory.Clear(); $global:NfsTestCalls.Clear()
    $config.volumeMode='pvc'; $config.claims=@{scorch='registered-claim'}
    $config.staticNfs=@{server='nfs.example.invalid';path='/export';capacity='1Ti';mountOptions=@('nfsvers=3','proto=tcp')}
    $global:NfsTestVolumeMode='pvc'
    Write-JsonFile $path $config
    $registrationPlan=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'install') |
        ConvertFrom-Json -AsHashtable
    Assert-True (@($registrationPlan.actions | Where-Object kind -eq 'PersistentVolumeClaim').Count -eq 1) 'Plan includes registration of the existing NFS export in AKS'
    $before=$global:NfsTestCalls.Count
    $installed=& (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'install') -Operation Install -Approve |
        ConvertFrom-Json -AsHashtable
    Assert-True ($installed.Count -eq 3 -and $installed[-1].stage -eq 'activated') 'One Install command completes deployment, admission verification and activation'
    $installCalls=@($global:NfsTestCalls.ToArray() | Select-Object -Skip $before)
    Assert-True (@($installCalls | Where-Object { $_ -contains 'aks' -and $_ -contains 'show' }).Count -eq 1) 'Install performs Azure preflight once'
    Assert-True ($global:NfsTestObjects['PersistentVolumeClaim/registered-claim'].status.phase -eq 'Bound') 'The static claim is bound without filesystem probing'
    Assert-True ($global:NfsTestProbeHistory.Count -eq 0) 'Install never creates NFS connectivity or data-I/O probe Pods'
    & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'install') -Operation Uninstall -Approve | Out-Null
    Assert-True ($global:NfsTestObjects.Contains('PersistentVolumeClaim/registered-claim') -and
        $global:NfsTestObjects.Contains('PersistentVolume/injector-pv')) 'Uninstall preserves registered storage and claims'

    $global:NfsTestObjects=@{}; $global:NfsTestNamespaceLabels=@{}
    & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'failed-install') | Out-Null
    $global:NfsTestFailInjection=$true
    Assert-Throws { & (Join-Path $root 'scripts\Invoke-NfsInjector.ps1') -ConfigPath $path -RunDirectory (Join-Path $temp 'failed-install') -Operation Install -Approve } 'does not contain the approved'
    $failedLedger=Get-Content -LiteralPath (Join-Path $temp 'failed-install\ledger.json') -Raw | ConvertFrom-Json -AsHashtable
    Assert-True (-not $failedLedger.activated) 'Missing mutation stops installation before broad activation'
    $global:NfsTestFailInjection=$false
    Write-Host 'PASS: active AKS RBAC Cluster Admin enforcement, inherited grants, scorch-only canaries, gated activation, Azure CLI authentication, TLS and ownership/label safeguards.'
} finally {
    foreach ($file in Get-ChildItem -LiteralPath $temp -File -Recurse) { Remove-Item -LiteralPath $file.FullName }
    foreach ($directory in Get-ChildItem -LiteralPath $temp -Directory -Recurse | Sort-Object { $_.FullName.Length } -Descending) { Remove-Item -LiteralPath $directory.FullName }
    Remove-Item -LiteralPath $temp
}
