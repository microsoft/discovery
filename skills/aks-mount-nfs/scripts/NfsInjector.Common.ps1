#Requires -Version 7.4
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$script:SkillRoot = Split-Path $PSScriptRoot -Parent
$script:SystemNamespaces = @('kube-system', 'kube-public', 'kube-node-lease')

function Invoke-Native {
    param([string]$File, [string[]]$Arguments, [string]$InputText)
    $output = if ($PSBoundParameters.ContainsKey('InputText')) {
        $InputText | & $File @Arguments
    } else { & $File @Arguments }
    if ($LASTEXITCODE -ne 0) { throw "$File failed with exit code $LASTEXITCODE. Review stderr; no later stage was run." }
    return ($output -join "`n")
}

function Write-JsonFile {
    param([string]$Path, $Value)
    [IO.File]::WriteAllText($Path, ($Value | ConvertTo-Json -Depth 100), [Text.UTF8Encoding]::new($false))
}

function Get-Hash {
    param([string]$Text)
    return [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($Text))).ToLowerInvariant()
}

function Get-ObjectHash {
    param($Value)
    function Order-Value($Item) {
        if ($Item -is [System.Collections.IDictionary]) {
            $ordered=[Collections.Specialized.OrderedDictionary]::new([StringComparer]::Ordinal)
            $keys=[string[]]@($Item.Keys)
            [Array]::Sort($keys,[StringComparer]::Ordinal)
            foreach ($key in $keys) { $ordered.Add($key,(Order-Value $Item[$key])) }
            return $ordered
        }
        if ($Item -is [array]) {
            $items=@()
            foreach ($element in $Item) { $items+=,(Order-Value $element) }
            return ,$items
        }
        return $Item
    }
    return Get-Hash (Order-Value $Value | ConvertTo-Json -Depth 100 -Compress)
}

function Initialize-Run {
    param([string]$Path)
    $full = [IO.Path]::GetFullPath($Path)
    $ancestor = $full
    while ($ancestor) {
        if (Test-Path -LiteralPath (Join-Path $ancestor '.git')) { throw 'The private run directory must be outside every Git checkout.' }
        $ancestor = Split-Path $ancestor -Parent
    }
    $marker = Join-Path $full 'run.json'
    if (Test-Path -LiteralPath $full) {
        if (-not (Test-Path -LiteralPath $marker)) {
            if (@(Get-ChildItem -LiteralPath $full -Force).Count) { throw 'Refusing a nonempty directory without this skill''s run marker.' }
        }
    } else { New-Item -ItemType Directory -Path $full | Out-Null }
    if (-not (Test-Path -LiteralPath $marker)) {
        if ($IsWindows) {
            $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
            $acl = Get-Acl -LiteralPath $full
            $acl.SetAccessRuleProtection($true, $false)
            foreach ($rule in @($acl.Access)) { $acl.RemoveAccessRuleSpecific($rule) }
            $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
                $sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))
            [IO.FileSystemAclExtensions]::SetAccessControl([IO.DirectoryInfo]::new($full), $acl)
        } else { [IO.File]::SetUnixFileMode($full, [IO.UnixFileMode]448) }
        Write-JsonFile $marker @{ runId = [guid]::NewGuid().ToString('N'); owner = [Environment]::UserName }
    }
    $run = Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json -AsHashtable
    if ($run.owner -ne [Environment]::UserName) { throw 'This run belongs to a different operating-system user.' }
    $run.directory = $full
    $run.kubeconfig = Join-Path $full 'kubeconfig'
    $run.context = "nfs-$($run.runId)"
    return $run
}

function Read-Configuration {
    param([string]$Path)
    $config = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json -AsHashtable
    if ($config -isnot [System.Collections.IDictionary]) { throw 'Configuration must be a JSON object.' }
    $required = @('subscriptionId','resourceGroup','clusterName','volumeMode','image')
    foreach ($key in $required) {
        if (-not $config.Contains($key) -or $null -eq $config[$key]) { throw "Administrator answer required: $key" }
    }
    $defaults = @{
        webhookNamespace='nfs-webhook';name='nfs-injector';targetNamespaces=@('scorch')
        volumeName='mount';mountPath='/mount';readOnly=$false;failurePolicy='Ignore'
        timeoutSeconds=3;replicas=2;waitSeconds=300;writeProbe=$false
        resources=@{requests=@{cpu='50m';memory='64Mi'};limits=@{cpu='250m';memory='256Mi'}}
        testImage=$config.image;testNodeSelectors=@(@{'kubernetes.io/os'='linux'})
        tlsMode='generate';certificateDays=365;caDays=730
        nfsProtocol='node-default';requireEncryptedNfs=$false;nfsMountOptions=@()
    }
    $optional = @($defaults.Keys)+@('nfsServer','nfsPath','claims','caFile','staticNfs')
    foreach ($key in $config.Keys) {
        if ($key -notin ($required + $optional)) { throw "Unknown configuration field: $key" }
    }
    foreach ($key in $defaults.Keys) {
        if (-not $config.Contains($key)) { $config[$key]=$defaults[$key] }
    }
    if ($config.subscriptionId -notmatch '^[0-9a-fA-F-]{36}$') { throw 'Use the discovered Azure subscription ID.' }
    foreach ($key in @('resourceGroup','clusterName')) {
        if ($config[$key] -isnot [string] -or $config[$key] -notmatch '^[a-zA-Z0-9_.()-]{1,90}$') { throw "Invalid Azure resource name: $key" }
    }
    foreach ($key in @('name','webhookNamespace','volumeName')) {
        if ($config[$key] -isnot [string] -or $config[$key] -notmatch '^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$') { throw "Invalid DNS label: $key" }
    }
    if ($config.name.Length -gt 50) { throw 'The base resource name must be at most 50 characters to allow suffixes.' }
    if ($config.targetNamespaces -isnot [array] -or $config.targetNamespaces.Count -ne 1 -or
        $config.targetNamespaces[0] -cne 'scorch') { throw 'This skill injects only scorch Pods. targetNamespaces must be ["scorch"].' }
    $all = @($config.targetNamespaces)
    foreach ($namespace in $all) {
        if ($namespace -notmatch '^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$' -or
            $namespace -in $script:SystemNamespaces -or $namespace -eq $config.webhookNamespace) {
            throw "Ineligible application namespace: $namespace. Host the webhook outside scorch."
        }
    }
    if ($config.webhookNamespace -in $script:SystemNamespaces) { throw 'Do not host this webhook in a system namespace.' }
    if ($config.mountPath -isnot [string] -or $config.mountPath -notmatch '^/[^ \x00-\x1f]+$' -or $config.mountPath -match '(^|/)\.\.(/|$)') {
        throw 'Choose an absolute non-root container mount path without traversal/control characters.'
    }
    foreach ($key in @('readOnly','writeProbe','requireEncryptedNfs')) {
        if ($config[$key] -isnot [bool]) { throw "Explicit Boolean required: $key" }
    }
    if ($config.writeProbe) { throw 'Write probes are not supported by this installation-only workflow; NFS filesystem and network testing are out of scope.' }
    if ($config.Contains('staticNfs') -and $config.requireEncryptedNfs) {
        throw 'Static NFS registration does not configure encryption. Use an existing compatible encrypted CSI PVC instead.'
    }
    foreach ($key in @('timeoutSeconds','replicas','waitSeconds')) {
        if ($config[$key] -isnot [long] -and $config[$key] -isnot [int]) { throw "Integer required: $key" }
        if ($config[$key] -lt 1) { throw "$key must be positive." }
    }
    if ($config.timeoutSeconds -gt 30 -or $config.waitSeconds -gt 3600) { throw 'Webhook timeout must be <=30s and verification waits <=3600s.' }
    if ($config.failurePolicy -notin @('Ignore','Fail')) { throw 'Select Ignore or Fail explicitly.' }
    if ($config.volumeMode -notin @('inline','pvc')) { throw 'Administrator must select inline or pvc.' }
    if ($config.Contains('staticNfs')) {
        $storage=$config.staticNfs
        if ($config.volumeMode -ne 'pvc' -or $storage -isnot [System.Collections.IDictionary]) {
            throw 'staticNfs requires PVC mode and describes an existing NFS export, not new Azure storage.'
        }
        foreach ($key in @('server','path','capacity')) {
            if (-not $storage.Contains($key)) { throw "staticNfs.$key is required." }
        }
        if ($storage.server -notmatch '^[A-Za-z0-9.:-]+$' -or $storage.path -notmatch '^/[^\x00-\x1f ]*$' -or
            $storage.capacity -notmatch '^[1-9][0-9]*(Ki|Mi|Gi|Ti|Pi|Ei)$') { throw 'Invalid static NFS server, export path or capacity.' }
        foreach ($key in $storage.Keys) {
            if ($key -notin @('server','path','capacity','pvName','storageClass','mountOptions')) { throw "Unknown staticNfs field: $key" }
        }
        if (-not $storage.Contains('pvName')) { $storage.pvName="$($config.name)-pv" }
        if (-not $storage.Contains('storageClass')) { $storage.storageClass="$($config.name)-static" }
        if (-not $storage.Contains('mountOptions')) { $storage.mountOptions=@() }
        foreach ($key in @('pvName','storageClass')) {
            if ($storage[$key] -notmatch '^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$') { throw "Invalid staticNfs.$key." }
        }
        if ($storage.mountOptions -isnot [array] -or @($storage.mountOptions | Where-Object { $_ -isnot [string] -or $_ -match '[\x00-\x20]' }).Count) {
            throw 'staticNfs.mountOptions must be an array of NFS mount option strings.'
        }
    }
    if ($config.nfsProtocol -notin @('node-default','3','4.1') -or $config.nfsMountOptions -isnot [array] -or
        @($config.nfsMountOptions | Where-Object { $_ -isnot [string] -or $_ -match '[\x00-\x20]' }).Count) {
        throw 'Choose node-default, 3, or 4.1 and an explicit array of required mount options.'
    }
    if ($config.Contains('staticNfs')) {
        $options=@($config.staticNfs.mountOptions)
        foreach ($option in $config.nfsMountOptions) {
            if ($option -notin $options) { throw "Required option is absent from staticNfs.mountOptions: $option" }
        }
        if ($config.nfsProtocol -ne 'node-default' -and
            "vers=$($config.nfsProtocol)" -notin $options -and "nfsvers=$($config.nfsProtocol)" -notin $options -and
            -not ($config.nfsProtocol -eq '4.1' -and 'minorversion=1' -in $options -and ('vers=4' -in $options -or 'nfsvers=4' -in $options))) {
            throw 'The static NFS mount options do not specify the required protocol.'
        }
    }
    if ($config.volumeMode -eq 'inline') {
        if ($config.requireEncryptedNfs -or $config.nfsProtocol -ne 'node-default' -or $config.nfsMountOptions.Count) {
            throw 'Direct inline NFS cannot enforce encryption, protocol, or custom mount options. Ask the administrator to select a suitably configured existing PVC.'
        }
        if (-not $config.Contains('nfsServer') -or $config.nfsServer -notmatch '^[A-Za-z0-9.:-]+$' -or
            -not $config.Contains('nfsPath') -or $config.nfsPath -notmatch '^/[^\x00-\x1f ]*$') { throw 'Direct NFS requires a server and absolute export path.' }
    } else {
        if (-not $config.Contains('claims') -or $config.claims -isnot [System.Collections.IDictionary]) { throw 'PVC mode requires a namespace-to-existing-claim mapping.' }
        foreach ($namespace in $all) {
            $claim=$config.claims[$namespace]
            if ($claim -isnot [string] -or $claim.Length -gt 253 -or
                @($claim.Split('.') | Where-Object { $_ -notmatch '^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$' }).Count) {
                throw "A valid existing PVC name is required in namespace $namespace, including its canary Pods."
            }
        }
    }
    foreach ($key in @('image','testImage')) {
        if ($config[$key] -isnot [string] -or $config[$key] -notmatch '^[a-zA-Z0-9./:_-]+@sha256:[0-9a-f]{64}$') { throw "$key must be an approved immutable image digest." }
    }
    if ($config.resources -isnot [System.Collections.IDictionary]) { throw 'Explicit container resource requests and limits are required.' }
    foreach ($category in @('requests','limits')) {
        foreach ($resource in @('cpu','memory')) {
            if (-not $config.resources.Contains($category) -or -not $config.resources[$category].Contains($resource) -or
                $config.resources[$category][$resource] -notmatch '^[0-9]+([.][0-9]+)?[A-Za-z]*$') { throw "Resource quantity required: $category.$resource" }
        }
    }
    if ($config.testNodeSelectors -isnot [array] -or $config.testNodeSelectors.Count -eq 0) { throw 'Choose explicit Linux node selectors for the canary tests.' }
    foreach ($selector in $config.testNodeSelectors) {
        if ($selector -isnot [System.Collections.IDictionary] -or $selector['kubernetes.io/os'] -ne 'linux') { throw 'Every test node selector must include kubernetes.io/os=linux.' }
    }
    if ($config.tlsMode -eq 'generate') {
        foreach ($key in @('certificateDays','caDays')) {
            if (-not $config.Contains($key) -or ($config[$key] -isnot [int] -and $config[$key] -isnot [long]) -or $config[$key] -lt 1 -or $config[$key] -gt 3650) { throw "Choose integer $key between 1 and 3650." }
        }
        if ($config.caDays -le $config.certificateDays) { throw 'CA lifetime must exceed server certificate lifetime.' }
    } elseif ($config.tlsMode -eq 'existing') {
        if (-not $config.Contains('caFile') -or -not (Test-Path -LiteralPath $config.caFile -PathType Leaf)) { throw 'Existing TLS requires the public CA PEM file.' }
    } else { throw 'Administrator must select generate or existing TLS.' }
    return $config
}

function Invoke-Kube {
    param($Run, [string[]]$Arguments, [string]$InputText)
    $args = @('--kubeconfig', $Run.kubeconfig, '--context', $Run.context, '--request-timeout=30s') + $Arguments
    if ($PSBoundParameters.ContainsKey('InputText')) { return Invoke-Native kubectl $args -InputText $InputText }
    return Invoke-Native kubectl $args
}

function Assert-AksRbacClusterAdminRole {
    param([string]$Subscription, [string]$ClusterId)
    $role='Azure Kubernetes Service RBAC Cluster Admin'
    $defaultAccount=Invoke-Native az @('account','show','--query','{tenantId:tenantId,user:user}','-o','json') | ConvertFrom-Json -AsHashtable
    $targetAccount=Invoke-Native az @('account','show','--subscription',$Subscription,'--query','{tenantId:tenantId,user:user}','-o','json') | ConvertFrom-Json -AsHashtable
    if (-not $defaultAccount.tenantId -or $defaultAccount.tenantId -ne $targetAccount.tenantId -or
        $defaultAccount.user.type -ne 'user' -or $targetAccount.user.type -ne 'user' -or
        -not $defaultAccount.user.name -or $defaultAccount.user.name -ne $targetAccount.user.name) {
        throw 'Azure CLI directory lookup requires the same signed-in user and tenant as the selected subscription. No default context was changed.'
    }
    $principal=(Invoke-Native az @('ad','signed-in-user','show','--query','id','-o','tsv')).Trim()
    if ($principal -notmatch '^[0-9a-fA-F-]{36}$') { throw 'Could not resolve the signed-in user for the required AKS role check.' }
    $assignments=Invoke-Native az @('role','assignment','list','--subscription',$Subscription,
        '--assignee',$principal,'--include-groups','--include-inherited','--scope',$ClusterId,'--role',$role,'-o','json') |
        ConvertFrom-Json -AsHashtable
    $grants=@($assignments | Where-Object {
        $_ -and $_.roleDefinitionName -eq $role -and $_.scope -is [string] -and $_.scope -and (
            $_.scope -eq '/' -or $_.scope -match '^/providers/Microsoft.Management/managementGroups/[^/]+/?$' -or
            $ClusterId.Equals($_.scope.TrimEnd('/'),[StringComparison]::OrdinalIgnoreCase) -or
            $ClusterId.StartsWith($_.scope.TrimEnd('/')+'/',[StringComparison]::OrdinalIgnoreCase))
    } | ForEach-Object { @{role=$role;scope=$_.scope;principalType=$_.principalType} })
    if (-not $grants.Count) {
        throw "This skill requires an active '$role' assignment for the signed-in user at the AKS cluster or an inherited scope. Ask the administrator to grant access or activate PIM; no role was assigned."
    }
    return @{requiredRole=$role;result='pass';grants=$grants}
}

function Set-AksAzureCliAuthentication {
    param($Run, $Kubeconfig, $Aks, [string]$Subscription)
    if (-not $Aks.aadProfile['managed']) {
        throw 'Plugin-free Azure CLI authentication requires managed Microsoft Entra integration. Do not use local admin credentials as a fallback.'
    }
    if (@($Kubeconfig.users).Count -ne 1) { throw 'Expected one user in the isolated, minified AKS kubeconfig.' }
    $token=Invoke-Native az @('account','get-access-token','--subscription',$Subscription,
        '--resource','6dae42f8-4368-4678-94ff-3960e28e3630','-o','json') |
        ConvertFrom-Json -AsHashtable
    if (-not $token.Contains('accessToken') -or $token.accessToken -isnot [string] -or
        -not $token.accessToken -or -not $token.Contains('expiresOn')) {
        throw 'Azure CLI did not return a valid AKS token and expiry. No authentication fallback was attempted.'
    }
    if (-not $token.Contains('tenant') -or $token.tenant -ne $Aks.aadProfile.tenantId) {
        throw 'Azure CLI token tenant does not match the selected AKS cluster.'
    }
    $Kubeconfig.users[0].user=@{token=$token.accessToken}
    Write-JsonFile $Run.kubeconfig $Kubeconfig
    $Run.usesAzureCliToken=$true
    return @{method='Azure CLI bearer token';expiresOn=$token.expiresOn}
}

function Clear-AksAzureCliAuthentication {
    param($Run)
    if ($Run -and $Run.Contains('usesAzureCliToken') -and $Run.usesAzureCliToken) {
        $kubeconfig=Get-Content -LiteralPath $Run.kubeconfig -Raw | ConvertFrom-Json -AsHashtable
        foreach ($user in $kubeconfig.users) { $user.user.Remove('token') }
        Write-JsonFile $Run.kubeconfig $kubeconfig
        $Run.usesAzureCliToken=$false
    }
}

function Get-KubeObject {
    param($Run, [string]$Kind, [string]$Name, [string]$Namespace)
    $args = @('get', $Kind, $Name, '--ignore-not-found', '-o', 'json')
    if ($Namespace) { $args += @('-n', $Namespace) }
    $text = Invoke-Kube $Run $args
    if (-not $text) { return $null }
    return $text | ConvertFrom-Json -AsHashtable
}

function Get-Ledger {
    param($Run)
    $path = Join-Path $Run.directory 'ledger.json'
    if (Test-Path -LiteralPath $path) { return Get-Content -LiteralPath $path -Raw | ConvertFrom-Json -AsHashtable }
    return @{ runId=$Run.runId; resources=@(); labels=@{}; validated=$false; activated=$false }
}

function Save-Ledger {
    param($Run, $Ledger)
    Write-JsonFile (Join-Path $Run.directory 'ledger.json') $Ledger
}

function Assert-Owned {
    param($Run, $Object)
    if (-not $Object -or -not $Object.metadata.Contains('annotations') -or
        $Object.metadata.annotations['nfs-injection/run-id'] -ne $Run.runId) { throw 'Refusing to change a foreign resource or an object without this run''s ownership annotation.' }
}

function New-OwnedMetadata {
    param($Run, [string]$Name, [string]$Namespace)
    $value = @{ name=$Name; annotations=@{'nfs-injection/run-id'=$Run.runId}; labels=@{'app.kubernetes.io/managed-by'='aks-mount-nfs'} }
    if ($Namespace) { $value.namespace=$Namespace }
    return $value
}

function Get-ResourceObjects {
    param($Run, $Config, [string]$CaPem, [bool]$MixedOs)
    $list = Get-Content -LiteralPath (Join-Path $script:SkillRoot 'assets\deployment.json') -Raw | ConvertFrom-Json -AsHashtable
    $serviceName = "$($Config.name)-svc"
    $labels = @{ 'nfs-injection/instance'=$Run.runId }
    foreach ($item in $list.items) {
        $name = switch ($item.kind) {
            'MutatingWebhookConfiguration' { "$($Config.name).$($Config.webhookNamespace)" }
            'Service' { $serviceName }
            default { $Config.name }
        }
        $ns = if ($item.kind -eq 'MutatingWebhookConfiguration') { '' } else { $Config.webhookNamespace }
        $item.metadata = New-OwnedMetadata $Run $name $ns
    }
    $deployment = $list.items | Where-Object kind -eq 'Deployment'
    $deployment.spec.replicas=$Config.replicas
    $deployment.spec.selector.matchLabels=$labels
    $deployment.spec.template.metadata.labels=$labels
    $deployment.spec.template.spec.serviceAccountName=$Config.name
    $container=$deployment.spec.template.spec.containers[0]
    $container.image=$Config.image
    $container.resources=$Config.resources
    $env = @{
        WEBHOOK_NAMESPACE=$Config.webhookNamespace
        TARGET_NAMESPACES=($Config.targetNamespaces | ConvertTo-Json -Compress -AsArray)
        VOLUME_MODE=$Config.volumeMode; VOLUME_NAME=$Config.volumeName; MOUNT_PATH=$Config.mountPath
        READ_ONLY=$Config.readOnly.ToString().ToLowerInvariant()
        REQUIRE_LINUX_SELECTOR=$MixedOs.ToString().ToLowerInvariant()
        TLS_SERVICE_DNS="$serviceName.$($Config.webhookNamespace).svc"
    }
    if ($Config.volumeMode -eq 'inline') { $env.NFS_SERVER=$Config.nfsServer; $env.NFS_PATH=$Config.nfsPath }
    else { $env.PVC_CLAIMS=$Config.claims | ConvertTo-Json -Compress }
    $container.env=@($env.GetEnumerator() | Sort-Object Name | ForEach-Object { @{name=$_.Key;value=$_.Value} })
    $deployment.spec.template.spec.volumes[0].secret.secretName="$($Config.name)-tls"
    ($list.items | Where-Object kind -eq 'Service').spec.selector=$labels
    $webhook=($list.items | Where-Object kind -eq 'MutatingWebhookConfiguration').webhooks[0]
    $webhook.name="$($Config.name).$($Config.webhookNamespace).nfs.discovery"
    $webhook.failurePolicy=$Config.failurePolicy
    $webhook.timeoutSeconds=$Config.timeoutSeconds
    $webhook.clientConfig.service.name=$serviceName
    $webhook.clientConfig.service.namespace=$Config.webhookNamespace
    $webhook.clientConfig.caBundle=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($CaPem))
    $webhook.objectSelector.matchLabels=@{'nfs-injection/canary-run'=$Run.runId}
    if ($Config.Contains('staticNfs')) {
        $storage=$Config.staticNfs
        $storageObjects=@(
            @{apiVersion='storage.k8s.io/v1';kind='StorageClass';metadata=(New-OwnedMetadata $Run $storage.storageClass '');
                provisioner='kubernetes.io/no-provisioner';reclaimPolicy='Retain';volumeBindingMode='Immediate'},
            @{apiVersion='v1';kind='PersistentVolume';metadata=(New-OwnedMetadata $Run $storage.pvName '');
                spec=@{capacity=@{storage=$storage.capacity};accessModes=@('ReadWriteMany');volumeMode='Filesystem';
                    persistentVolumeReclaimPolicy='Retain';storageClassName=$storage.storageClass;
                    nfs=@{server=$storage.server;path=$storage.path};mountOptions=$storage.mountOptions}},
            @{apiVersion='v1';kind='PersistentVolumeClaim';metadata=(New-OwnedMetadata $Run $Config.claims.scorch 'scorch');
                spec=@{accessModes=@('ReadWriteMany');volumeMode='Filesystem';storageClassName=$storage.storageClass;
                    volumeName=$storage.pvName;resources=@{requests=@{storage=$storage.capacity}}}}
        )
        $list.items=$storageObjects+@($list.items)
    }
    return $list
}
