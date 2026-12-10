#Requires -Version 7.4
[CmdletBinding()]
param([string]$SubscriptionId, [string]$ResourceGroup, [string]$ClusterName,
    [Parameter(Mandatory)][string]$RunDirectory, [string]$ConfigPath)
. (Join-Path $PSScriptRoot 'NfsInjector.Common.ps1')
. (Join-Path $PSScriptRoot 'New-WebhookTls.ps1')

function Test-Capability {
    param($Run, [string]$Verb, [string]$Resource, [string]$Namespace)
    $args=@('--kubeconfig',$Run.kubeconfig,'--context',$Run.context,'--request-timeout=30s',
        'auth','can-i',$Verb,$Resource)
    if ($Namespace) { $args+=@('-n',$Namespace) }
    $output=(& kubectl @args) -join "`n"
    $code=$LASTEXITCODE
    $result=if ($code -eq 0 -and $output.Trim() -eq 'yes') { 'pass' }
        elseif ($output.Trim() -eq 'no') { 'denied' } else { 'unknown' }
    return @{verb=$Verb;resource=$Resource;namespace=$Namespace;result=$result}
}

function Test-NfsPrerequisites {
    param($Run, [string]$Subscription, [string]$Group, [string]$Cluster, $Config)
    foreach ($tool in @('az','kubectl')) {
        if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Required tool is missing: $tool. Installation needs separate approval." }
    }
    $aks=Invoke-Native az @('aks','show','--subscription',$Subscription,'--resource-group',$Group,'--name',$Cluster,'-o','json') |
        ConvertFrom-Json -AsHashtable
    if ($aks.type -ne 'Microsoft.ContainerService/managedClusters' -or $aks.provisioningState -ne 'Succeeded') {
        throw 'The selected resource must be a successfully provisioned Azure AKS managedClusters resource.'
    }
    if (-not ($aks.Contains('aadProfile') -and $aks.aadProfile -and $aks.aadProfile['managed'])) {
        throw 'This skill requires managed Microsoft Entra integration on the AKS cluster. Local-account credentials are never downloaded or stored.'
    }
    $identity=@{subscription=$Subscription;resourceGroup=$Group;cluster=$Cluster;resourceId=$aks.id}
    $identityPath=Join-Path $Run.directory 'target.json'
    if (Test-Path -LiteralPath $identityPath) {
        $old=Get-Content -LiteralPath $identityPath -Raw | ConvertFrom-Json -AsHashtable
        if ($old.resourceId -ne $aks.id) { throw 'This private run directory is bound to a different Azure AKS resource.' }
    }
    $clusterAdminRole=Assert-AksRbacClusterAdminRole $Subscription $aks.id
    if (-not (Test-Path -LiteralPath $Run.kubeconfig)) {
        Invoke-Native az @('aks','get-credentials','--subscription',$Subscription,'--resource-group',$Group,
            '--name',$Cluster,'--file',$Run.kubeconfig,'--context',$Run.context) | Out-Null
        if (-not $IsWindows) { [IO.File]::SetUnixFileMode($Run.kubeconfig,[IO.UnixFileMode]384) }
    }
    $kube=Invoke-Kube $Run @('config','view','--minify','--raw','-o','json') | ConvertFrom-Json -AsHashtable
    $server=$kube.clusters[0].cluster.server
    $hostName=([uri]$server).Host
    if ($hostName -notin @($aks.fqdn,$aks.privateFqdn)) { throw 'Kubeconfig API endpoint does not match the selected Azure AKS resource.' }
    $authentication=Set-AksAzureCliAuthentication $Run $kube $aks $Subscription
    Write-JsonFile $identityPath $identity
    $checks=[Collections.Generic.List[object]]::new()
    foreach ($verb in @('get','list','create','patch')) {
        $checks.Add((Test-Capability $Run $verb 'mutatingwebhookconfigurations.admissionregistration.k8s.io' ''))
    }
    $checks.Add((Test-Capability $Run 'list' 'nodes' ''))
    $checks.Add((Test-Capability $Run 'list' 'namespaces' ''))
    if ($Config) {
        $namespaces=@($Config.webhookNamespace)+@($Config.targetNamespaces)
        foreach ($ns in $namespaces) {
            $checks.Add((Test-Capability $Run 'get' "namespaces/$ns" ''))
            $checks.Add((Test-Capability $Run 'patch' "namespaces/$ns" ''))
        }
        foreach ($verb in @('get','create','patch')) {
            foreach ($kind in @('deployments.apps','services','secrets','serviceaccounts')) {
                $checks.Add((Test-Capability $Run $verb $kind $Config.webhookNamespace))
            }
        }
        foreach ($ns in @($Config.webhookNamespace)+@($Config.targetNamespaces)) {
            foreach ($verb in @('get','create')) { $checks.Add((Test-Capability $Run $verb 'pods' $ns)) }
        }
        foreach ($ns in @($Config.targetNamespaces)) {
            $checks.Add((Test-Capability $Run 'list' 'pods' $ns))
            $checks.Add((Test-Capability $Run 'list' 'deployments.apps' $ns))
        }
        foreach ($ns in @($Config.webhookNamespace)) {
            if (-not (Get-KubeObject $Run 'namespace' $ns '')) {
                $checks.Add((Test-Capability $Run 'create' 'namespaces' ''))
            }
        }
        if ($Config.volumeMode -eq 'pvc') {
            $checks.Add((Test-Capability $Run 'get' 'persistentvolumes' ''))
            foreach ($ns in @($Config.targetNamespaces)) {
                $checks.Add((Test-Capability $Run 'get' 'persistentvolumeclaims' $ns))
            }
            if ($Config.Contains('staticNfs')) {
                foreach ($verb in @('get','create','patch')) {
                    foreach ($kind in @('storageclasses.storage.k8s.io','persistentvolumes')) {
                        $checks.Add((Test-Capability $Run $verb $kind ''))
                    }
                    $checks.Add((Test-Capability $Run $verb 'persistentvolumeclaims' 'scorch'))
                }
            }
        }
    }
    $failed=@($checks | Where-Object result -ne 'pass')
    if ($failed.Count) {
        Write-Host ($checks | ForEach-Object { [pscustomobject]$_ } | Format-Table verb,resource,namespace,result | Out-String)
        throw 'Effective Kubernetes permissions are denied or unknown. Ask the administrator to remediate; no roles were granted.'
    }
    $nodes=Invoke-Kube $Run @('get','nodes','-o','json') | ConvertFrom-Json -AsHashtable
    $mixed=@($nodes.items | Where-Object { $_.metadata.labels['kubernetes.io/os'] -ne 'linux' }).Count -gt 0
    if ($Config) {
        foreach ($ns in @($Config.targetNamespaces)) {
            if (-not (Get-KubeObject $Run 'namespace' $ns '')) { throw "Application namespace does not exist: $ns" }
            if ($mixed) {
                $controllers=Invoke-Kube $Run @('get','deployments','-n',$ns,'-o','json') | ConvertFrom-Json -AsHashtable
                foreach ($controller in $controllers.items) {
                    $spec=$controller.spec.template.spec
                    if (-not $spec.Contains('nodeSelector') -or $spec.nodeSelector['kubernetes.io/os'] -ne 'linux') {
                        throw "Mixed-OS cluster: Deployment $ns/$($controller.metadata.name) requires an explicit Linux selector. Do not change scheduling without separate administrator approval."
                    }
                }
            }
        }
        foreach ($selector in $Config.testNodeSelectors) {
            $matches=@($nodes.items | Where-Object {
                $node=$_
                @($selector.Keys | Where-Object { $node.metadata.labels[$_] -ne $selector[$_] }).Count -eq 0
            })
            if (-not $matches.Count) { throw 'An approved canary node selector matches no AKS nodes.' }
        }
        if ($Config.volumeMode -eq 'pvc') {
            foreach ($ns in @($Config.targetNamespaces)) {
                $claim=Get-KubeObject $Run 'pvc' $Config.claims[$ns] $ns
                if ($Config.Contains('staticNfs')) {
                    if ($claim) { Assert-Owned $Run $claim }
                    continue
                }
                if (-not $claim -or $claim.status.phase -ne 'Bound' -or $claim.spec.Contains('volumeMode') -and $claim.spec.volumeMode -ne 'Filesystem') {
                    throw "Existing filesystem PVC must be Bound: $ns/$($Config.claims[$ns])"
                }
                $mode=if ($Config.readOnly) { @('ReadOnlyMany','ReadWriteMany') } else { @('ReadWriteMany') }
                if (-not @($claim.spec.accessModes | Where-Object { $_ -in $mode }).Count) { throw "PVC must support shared access across nodes: $ns" }
                $pv=Get-KubeObject $Run 'pv' $claim.spec.volumeName ''
                $isNfs=$pv.spec.Contains('nfs')
                if ($pv.spec.Contains('csi')) {
                    $csi=$pv.spec.csi
                    $isNfs=$csi.driver -eq 'nfs.csi.k8s.io' -or
                        ($csi.Contains('volumeAttributes') -and $csi.volumeAttributes['protocol'] -eq 'nfs')
                }
                if (-not $isNfs) { throw "PVC backing NFS protocol cannot be verified: $ns. Ask the administrator; do not assume a disk/SMB claim is NFS." }
                $options=if ($pv.spec.Contains('mountOptions')) { @($pv.spec.mountOptions) } else { @() }
                foreach ($option in $Config.nfsMountOptions) {
                    if ($option -notin $options) { throw "Required mount option is not configured on the existing PV: $option" }
                }
                if ($Config.nfsProtocol -ne 'node-default') {
                    $protocolMatches=($Config.nfsProtocol -eq '4.1' -and $pv.spec.Contains('csi') -and $pv.spec.csi.driver -eq 'file.csi.azure.com') -or
                        "vers=$($Config.nfsProtocol)" -in $options -or "nfsvers=$($Config.nfsProtocol)" -in $options -or
                        ($Config.nfsProtocol -eq '4.1' -and 'minorversion=1' -in $options -and ('vers=4' -in $options -or 'nfsvers=4' -in $options))
                    if (-not $protocolMatches) { throw 'Required NFS protocol cannot be verified from the existing PV configuration.' }
                }
                if ($Config.requireEncryptedNfs) {
                    if (-not $pv.spec.Contains('csi') -or $pv.spec.csi.driver -ne 'file.csi.azure.com' -or
                        -not $pv.spec.csi.Contains('volumeAttributes') -or $pv.spec.csi.volumeAttributes['encryptInTransit'] -ne 'true') {
                        throw 'This helper verifies required NFS encryption only for an existing Azure Files CSI PV with encryptInTransit=true; other implementations need separate administrator verification.'
                    }
                    if ([version]$aks.kubernetesVersion -lt [version]'1.33') { throw 'Azure Files NFS encryption in transit requires AKS 1.33 or later.' }
                }
            }
        }
        if ($Config.tlsMode -eq 'existing') {
            $secret=Get-KubeObject $Run 'secret' "$($Config.name)-tls" $Config.webhookNamespace
            Test-WebhookSecret $secret ([IO.File]::ReadAllText($Config.caFile)) `
                "$($Config.name)-svc.$($Config.webhookNamespace).svc" | Out-Null
        }
    }
    $authorization=if ($aks.Contains('aadProfile') -and $aks.aadProfile -and $aks.aadProfile['enableAzureRbac']) { 'Azure RBAC' } else { 'Kubernetes RBAC' }
    return @{target=$identity;apiServer=$server;authentication=$authentication;authorization=$authorization;clusterAdminRole=$clusterAdminRole;checks=$checks.ToArray();mixedOs=$mixed;
        storageVerification='Actual node-side mount and filesystem access require the approved canary.'}
}

if ($MyInvocation.InvocationName -ne '.') {
    $run=Initialize-Run $RunDirectory
    try {
        $config=if ($ConfigPath) { Read-Configuration $ConfigPath } else { $null }
        if ($config) { $SubscriptionId=$config.subscriptionId; $ResourceGroup=$config.resourceGroup; $ClusterName=$config.clusterName }
        if (-not $SubscriptionId -or -not $ResourceGroup -or -not $ClusterName) { throw 'Select the Azure subscription, resource group, and AKS cluster first.' }
        Test-NfsPrerequisites $run $SubscriptionId $ResourceGroup $ClusterName $config | ConvertTo-Json -Depth 30
    } finally { Clear-AksAzureCliAuthentication $run }
}
