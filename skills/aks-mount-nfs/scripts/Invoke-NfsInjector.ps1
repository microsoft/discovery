#Requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ConfigPath,
    [Parameter(Mandatory)][string]$RunDirectory,
    [ValidateSet('Plan','Install','Deploy','Validate','Activate','Inspect','Recreate','Disable','Uninstall')]
    [string]$Operation='Plan',
    [switch]$Approve,
    [string]$Workload
)
. (Join-Path $PSScriptRoot 'NfsInjector.Common.ps1')
. (Join-Path $PSScriptRoot 'Test-NfsInjectorPrerequisites.ps1') -RunDirectory $RunDirectory -ConfigPath $ConfigPath

function Register-Resource {
    param($Run,$Ledger,$Object)
    Assert-Owned $Run $Object
    $ns=if ($Object.metadata.Contains('namespace')) { $Object.metadata.namespace } else { '' }
    $Ledger.resources=@($Ledger.resources | Where-Object {
        -not ($_.kind -eq $Object.kind -and $_.name -eq $Object.metadata.name -and $_.namespace -eq $ns)
    })+@(@{kind=$Object.kind;name=$Object.metadata.name;namespace=$ns;uid=$Object.metadata.uid})
    Save-Ledger $Run $Ledger
}

function Apply-Resource {
    param($Run,$Ledger,$Object)
    $ns=if ($Object.metadata.Contains('namespace')) { $Object.metadata.namespace } else { '' }
    $current=Get-KubeObject $Run $Object.kind $Object.metadata.name $ns
    if ($current) {
        Assert-Owned $Run $current
        $known=@($Ledger.resources | Where-Object { $_.kind -eq $Object.kind -and $_.name -eq $Object.metadata.name -and $_.namespace -eq $ns })
        if ($known.Count -and $known[0].uid -ne $current.metadata.uid) { throw 'Owned resource UID changed; refusing replacement.' }
    }
    $result=Invoke-Kube $Run @('apply','-f','-','-o','json') -InputText ($Object | ConvertTo-Json -Depth 100) |
        ConvertFrom-Json -AsHashtable
    Register-Resource $Run $Ledger $result
}

function Assert-PlannedInjectionLabel {
    param($Ledger,$Object)
    if (-not $Ledger.Contains('plannedNamespaceLabel')) { throw 'Run Plan and approve its namespace label before Deploy.' }
    $planned=$Ledger.plannedNamespaceLabel
    if (-not $Object -or $planned.uid -cne $Object.metadata.uid) { throw 'Namespace UID changed since Plan. Generate and approve a new plan before Deploy.' }
    $current=if ($Object.metadata.Contains('labels')) { $Object.metadata.labels['nfs-injection/enabled'] } else { $null }
    if ($planned.original -cne $current) { throw 'Namespace label changed since Plan. Generate and approve a new plan before Deploy.' }
}

function Set-InjectionLabel {
    param($Run,$Ledger,[string]$Namespace,[bool]$Restore)
    if ($Namespace -cne 'scorch') { throw 'Only the scorch namespace injection label may be changed.' }
    $object=Get-KubeObject $Run 'namespace' $Namespace ''
    if (-not $object) { throw "Namespace no longer exists: $Namespace" }
    $labels=if ($object.metadata.Contains('labels')) { $object.metadata.labels } else { @{} }
    $current=$labels['nfs-injection/enabled']
    if (-not $Ledger.labels.Contains($Namespace)) {
        if ($Restore) { return }
        Assert-PlannedInjectionLabel $Ledger $object
        $Ledger.labels[$Namespace]=@{original=$current;uid=$object.metadata.uid;applied='true'}
        Save-Ledger $Run $Ledger
    }
    $record=$Ledger.labels[$Namespace]
    if ($record.uid -ne $object.metadata.uid) { throw "Namespace UID changed: $Namespace" }
    $value=if ($Restore) { $record.original } else { 'true' }
    if ($current -eq $value) { return }
    if ($Restore -and $current -ne $record.applied) { throw "Namespace label changed outside this run: $Namespace" }
    if (-not $Restore -and $current -ne $record.original) { throw "Namespace label changed since planning: $Namespace" }
    $patch=@(@{op='test';path='/metadata/resourceVersion';value=$object.metadata.resourceVersion})
    if (-not $object.metadata.Contains('labels')) { $patch+=@{op='add';path='/metadata/labels';value=@{}} }
    if ($null -eq $value) { $patch+=@{op='remove';path='/metadata/labels/nfs-injection~1enabled'} }
    else { $patch+=@{op='add';path='/metadata/labels/nfs-injection~1enabled';value=$value} }
    Invoke-Kube $Run @('patch','namespace',$Namespace,'--type=json','-p',($patch | ConvertTo-Json -Depth 10 -Compress -AsArray)) | Out-Null
}

function Remove-OwnedResource {
    param($Run,$Record,[int]$WaitSeconds)
    $current=Get-KubeObject $Run $Record.kind $Record.name $Record.namespace
    if (-not $current) { return }
    Assert-Owned $Run $current
    if ($current.metadata.uid -ne $Record.uid) { throw "Resource UID changed; not deleting $($Record.kind)/$($Record.name)." }
    $args=@('delete',$Record.kind,$Record.name,"--timeout=${WaitSeconds}s",'--wait=true')
    if ($Record.namespace) { $args+=@('-n',$Record.namespace) }
    Invoke-Kube $Run $args | Out-Null
}

function Get-CaPem {
    param($Run,$Config)
    if ($Config.tlsMode -eq 'existing') { return [IO.File]::ReadAllText($Config.caFile) }
    $caPath=Join-Path $Run.directory 'ca.crt'
    if (-not (Test-Path -LiteralPath $caPath)) {
        $bundle=New-WebhookCertificate $Config.webhookNamespace "$($Config.name)-svc" $Config.certificateDays $Config.caDays
        [IO.File]::WriteAllText($caPath,$bundle.ca)
        [IO.File]::WriteAllText((Join-Path $Run.directory 'tls.crt'),$bundle.certificate)
        [IO.File]::WriteAllText((Join-Path $Run.directory 'tls.key'),$bundle.key)
        if (-not $IsWindows) { [IO.File]::SetUnixFileMode((Join-Path $Run.directory 'tls.key'),[IO.UnixFileMode]384) }
    }
    return [IO.File]::ReadAllText($caPath)
}

function New-Probe {
    param($Run,$Config,[string]$Name,[string]$Namespace,$Selector,[string]$Skip,[bool]$Canary=$true)
    $pod=@{apiVersion='v1';kind='Pod';metadata=(New-OwnedMetadata $Run $Name $Namespace);
        spec=@{restartPolicy='Never';automountServiceAccountToken=$false;nodeSelector=$Selector;containers=@();initContainers=@()}}
    if ($Canary) { $pod.metadata.labels['nfs-injection/canary-run']=$Run.runId }
    if ($Skip -eq 'label') { $pod.metadata.labels['nfs-injection/skip']='true' }
    if ($Skip -eq 'annotation') { $pod.metadata.annotations['nfs-injection/skip']='true' }
    foreach ($containerName in @('init','one','two')) {
        $container=@{name=$containerName;image=$Config.testImage;command=@('sh','-c','true');resources=$Config.resources}
        if ($containerName -eq 'init') { $pod.spec.initContainers+=@($container) } else { $pod.spec.containers+=@($container) }
    }
    return $pod
}

function Test-PodInjection {
    param($Pod,$Config)
    $volumes=@(if ($Pod.spec.Contains('volumes')) { $Pod.spec.volumes | Where-Object name -eq $Config.volumeName })
    if ($volumes.Count -ne 1) { return $false }
    $volume=$volumes[0]
    if ($Config.volumeMode -eq 'inline') {
        if (-not $volume.Contains('nfs') -or $volume.nfs.server -ne $Config.nfsServer -or
            $volume.nfs.path -ne $Config.nfsPath -or ($volume.nfs['readOnly'] -eq $true) -ne $Config.readOnly) { return $false }
    } else {
        if (-not $volume.Contains('persistentVolumeClaim') -or
            $volume.persistentVolumeClaim.claimName -ne $Config.claims[$Pod.metadata.namespace] -or
            ($volume.persistentVolumeClaim['readOnly'] -eq $true) -ne $Config.readOnly) { return $false }
    }
    $containers=@($Pod.spec.containers)
    if ($Pod.spec.Contains('initContainers')) { $containers+=@($Pod.spec.initContainers) }
    foreach ($container in $containers) {
        $mounts=@(if ($container.Contains('volumeMounts')) { $container.volumeMounts | Where-Object {
            $_.name -eq $Config.volumeName -and $_.mountPath -eq $Config.mountPath -and
            ($_['readOnly'] -eq $true) -eq $Config.readOnly -and -not $_['subPath'] -and -not $_['subPathExpr']
        } })
        if ($mounts.Count -ne 1) { return $false }
    }
    return $true
}

function Assert-ProbeMounts {
    param($Pod,$Config,[bool]$Expected)
    if (-not $Expected) {
        if ($Pod.spec.Contains('volumes') -and @($Pod.spec.volumes | Where-Object name -eq $Config.volumeName).Count) {
            throw 'An excluded Pod unexpectedly received the injected volume.'
        }
    } elseif (-not (Test-PodInjection $Pod $Config)) {
        throw "Pod $($Pod.metadata.name) does not contain the approved volume source and mounts in every container."
    }
}

function Invoke-Probe {
    param($Run,$Config,$Pod,[bool]$Expected)
    $ns=$Pod.metadata.namespace; $name=$Pod.metadata.name
    if (Get-KubeObject $Run 'pod' $name $ns) { throw "Canary Pod name is already in use: $ns/$name. Inspect and clean up the failed run first." }
    $admitted=Invoke-Kube $Run @('create','--dry-run=server','-f','-','-o','json') -InputText ($Pod | ConvertTo-Json -Depth 50) |
        ConvertFrom-Json -AsHashtable
    Assert-ProbeMounts $admitted $Config $Expected
}

function Get-Coverage {
    param($Run,$Config)
    $result=@()
    foreach ($ns in $Config.targetNamespaces) {
        $pods=Invoke-Kube $Run @('get','pods','-n',$ns,'-o','json') | ConvertFrom-Json -AsHashtable
        foreach ($pod in $pods.items) {
            $metadata=$pod.metadata
            $skip=($metadata.Contains('annotations') -and $metadata.annotations['nfs-injection/skip'] -eq 'true') -or
                ($metadata.Contains('labels') -and $metadata.labels['nfs-injection/skip'] -eq 'true')
            $status=if ($skip) { 'opted-out' } else { 'pending' }
            if (-not $skip -and (Test-PodInjection $pod $Config)) { $status='spec-mounted' }
            $owners=if ($metadata.Contains('ownerReferences')) { $metadata.ownerReferences } else { @() }
            $result+=@{namespace=$ns;pod=$metadata.name;phase=$pod.status.phase;coverage=$status;owners=$owners}
        }
    }
    return $result
}

function Get-InstallationStamp {
    param($Run,$Config)
    $stamp=@()
    foreach ($entry in @(
        @('Deployment',$Config.name,$Config.webhookNamespace),
        @('Service',"$($Config.name)-svc",$Config.webhookNamespace),
        @('Secret',"$($Config.name)-tls",$Config.webhookNamespace),
        @('MutatingWebhookConfiguration',"$($Config.name).$($Config.webhookNamespace)",'')
    )) {
        $object=Get-KubeObject $Run $entry[0] $entry[1] $entry[2]
        if (-not $object) { throw 'A required installed resource is missing.' }
        $version=if ($entry[0] -eq 'Deployment') { $object.metadata.generation } else { $object.metadata.resourceVersion }
        $stamp+=@{kind=$entry[0];name=$entry[1];namespace=$entry[2];uid=$object.metadata.uid;version=$version}
    }
    return Get-ObjectHash $stamp
}

function Invoke-NfsStage {
    param([string]$Operation,$run,$ledger,$config,$ready,[string]$hash,[string]$ConfigPath,[string]$Workload)
    if ($Operation -in @('Disable','Uninstall')) {
        foreach ($ns in $ledger.labels.Keys) {
            foreach ($verb in @('get','patch')) {
                if ((Test-Capability $run $verb "namespaces/$ns" '').result -ne 'pass') {
                    throw 'Namespace restoration permission denied/unknown. No lifecycle cluster writes were performed.'
                }
            }
        }
        if ($Operation -eq 'Uninstall') {
            foreach ($record in $ledger.resources | Where-Object { $_.kind -notin @('Namespace','StorageClass','PersistentVolume','PersistentVolumeClaim') }) {
                if ((Test-Capability $run 'delete' "$($record.kind)/$($record.name)" $record.namespace).result -ne 'pass') {
                    throw 'Uninstall permission denied/unknown. No lifecycle cluster writes were performed.'
                }
            }
        }
    }
    $webhookName="$($config.name).$($config.webhookNamespace)"
    $manifestPath=Join-Path $run.directory 'manifest.json'
    if ($Operation -in @('Plan','Deploy')) {
        if ($ledger.activated) { throw 'Disable this active installation with separate approval before planning or deploying a canary-only installation.' }
        $registrations=Invoke-Kube $run @('get','mutatingwebhookconfigurations','-o','json') | ConvertFrom-Json -AsHashtable
        foreach ($registration in $registrations.items) {
            if ($registration.metadata.name -eq $webhookName) { Assert-Owned $run $registration }
            else {
                foreach ($webhook in $registration.webhooks) {
                    if (($webhook.Contains('namespaceSelector') -and ($webhook.namespaceSelector | ConvertTo-Json -Depth 20 -Compress) -match 'nfs-injection/enabled')) {
                        throw 'Another NFS injector uses the same namespace label. An administrator must plan an upgrade/isolation; this helper will not overwrite it.'
                    }
                }
            }
        }
        foreach ($ns in @($config.targetNamespaces)) {
            $object=Get-KubeObject $run 'namespace' $ns ''
            if ($object -and $object.metadata.Contains('labels') -and $object.metadata.labels['nfs-injection/enabled'] -eq 'true' -and -not $ledger.labels.Contains($ns)) {
                throw "Namespace $ns is already opted in outside this run. Refusing non-isolated canary deployment."
            }
        }
        $caPem=Get-CaPem $run $config
        $ca=[Security.Cryptography.X509Certificates.X509Certificate2]::CreateFromPem($caPem)
        try {
            if ($ca.NotAfter.ToUniversalTime() -le [DateTime]::UtcNow) { throw 'Selected CA certificate has expired.' }
            $caFingerprint=$ca.Thumbprint; $caExpiry=$ca.NotAfter
        } finally { $ca.Dispose() }
        $objects=Get-ResourceObjects $run $config $caPem $ready.mixedOs
        Write-JsonFile $manifestPath $objects
        $actions=@()
        foreach ($item in $objects.items) {
            $ns=if ($item.metadata.Contains('namespace')) { $item.metadata.namespace } else { '' }
            $existing=Get-KubeObject $run $item.kind $item.metadata.name $ns
            if ($existing) { Assert-Owned $run $existing }
            $actions+=@{kind=$item.kind;name=$item.metadata.name;namespace=$ns;action=$(if ($existing) {'apply-owned'} else {'create'});current=$existing;desired=$item}
        }
        foreach ($ns in @($config.webhookNamespace)) {
            $existing=Get-KubeObject $run 'namespace' $ns ''
            $actions+=@{kind='Namespace';name=$ns;action=$(if ($existing) {'reuse-without-deleting'} else {'create-owned'})}
        }
        $existingSecret=Get-KubeObject $run 'secret' "$($config.name)-tls" $config.webhookNamespace
        if ($config.tlsMode -eq 'generate' -and $existingSecret) {
            Assert-Owned $run $existingSecret
            Test-WebhookSecret $existingSecret $caPem "$($config.name)-svc.$($config.webhookNamespace).svc" | Out-Null
        }
        $secretAction=if ($config.tlsMode -eq 'existing') { 'reuse-administrator-secret' } elseif ($existingSecret) { 'reuse-owned' } else { 'create' }
        $actions+=@{kind='Secret';name="$($config.name)-tls";namespace=$config.webhookNamespace;action=$secretAction;payload='REDACTED'}
        $scorch=Get-KubeObject $run 'namespace' 'scorch' ''
        $previousLabel=if ($scorch.metadata.Contains('labels')) { $scorch.metadata.labels['nfs-injection/enabled'] } else { $null }
        $actions+=@{kind='NamespaceLabel';name='scorch';action=$(if ($previousLabel -eq 'true') {'no-op'} else {'label'});
            key='nfs-injection/enabled';current=$previousLabel;desired='true';
            canaryPodLabel=@{'nfs-injection/canary-run'=$run.runId};
            activation='Remove only the canary-run object selector after separate approval; never expand namespace selection.'}
        Invoke-Kube $run @('apply','--dry-run=client','-f',$manifestPath) | Out-Null
        $preview=@{target=$ready;configuration=$config;actions=$actions;caFingerprint=$caFingerprint;caExpiry=$caExpiry;
            manifest=$manifestPath;canaryPodCount=0;admissionDryRunCount=(3*$config.testNodeSelectors.Count)+3;
            canaryNamespace='scorch';activationNamespaces=$config.targetNamespaces;existingWorkloads='No restart authorized';
            commands=@("pwsh -NoProfile -File '$PSCommandPath' -ConfigPath '$ConfigPath' -RunDirectory '$($run.directory)' -Operation Deploy -Approve",
                "pwsh -NoProfile -File '$PSCommandPath' -ConfigPath '$ConfigPath' -RunDirectory '$($run.directory)' -Operation Install -Approve",
                "pwsh -NoProfile -File '$PSCommandPath' -ConfigPath '$ConfigPath' -RunDirectory '$($run.directory)' -Operation Validate",
                "pwsh -NoProfile -File '$PSCommandPath' -ConfigPath '$ConfigPath' -RunDirectory '$($run.directory)' -Operation Disable -Approve");
            dryRun='Client-side passed; server dry-runs for new namespaces require approved namespace creation.'}
        $manifestHash=Get-ObjectHash $objects
        if ($Operation -eq 'Plan') {
            Write-JsonFile (Join-Path $run.directory 'plan.json') $preview
            $ledger.plannedHash=$hash; $ledger.plannedManifestHash=$manifestHash
            $ledger.plannedNamespaceLabel=@{uid=$scorch.metadata.uid;original=$previousLabel}
            Save-Ledger $run $ledger
            return $preview
        }
        if (-not $ledger.Contains('plannedHash') -or $ledger.plannedHash -ne $hash) {
            throw 'Run Plan and approve its output before Deploy.'
        }
        if ($ledger.plannedManifestHash -ne $manifestHash) { throw 'Rendered settings changed since Plan. Generate and approve a new plan before Deploy.' }
        Assert-PlannedInjectionLabel $ledger $scorch
        foreach ($ns in @($config.webhookNamespace)) {
            if (-not (Get-KubeObject $run 'namespace' $ns '')) {
                Apply-Resource $run $ledger @{apiVersion='v1';kind='Namespace';metadata=(New-OwnedMetadata $run $ns '')}
            }
        }
        if ($config.tlsMode -eq 'generate') {
            $secretName="$($config.name)-tls"
            $secret=Get-KubeObject $run 'secret' $secretName $config.webhookNamespace
            if ($secret) {
                Assert-Owned $run $secret
                Test-WebhookSecret $secret $caPem "$($config.name)-svc.$($config.webhookNamespace).svc" | Out-Null
            } else {
                $keyPath=Join-Path $run.directory 'tls.key'
                if (-not (Test-Path -LiteralPath $keyPath)) { throw 'Generated private key is missing. Do not regenerate trust blindly; inspect this run.' }
                Test-WebhookCertificate ([IO.File]::ReadAllText((Join-Path $run.directory 'tls.crt'))) `
                    ([IO.File]::ReadAllText($keyPath)) $caPem "$($config.name)-svc.$($config.webhookNamespace).svc" | Out-Null
                $secret=@{apiVersion='v1';kind='Secret';type='kubernetes.io/tls';metadata=(New-OwnedMetadata $run $secretName $config.webhookNamespace);
                    data=@{'tls.crt'=[Convert]::ToBase64String([IO.File]::ReadAllBytes((Join-Path $run.directory 'tls.crt')));
                        'tls.key'=[Convert]::ToBase64String([IO.File]::ReadAllBytes($keyPath));
                        'ca.crt'=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($caPem))}}
                Apply-Resource $run $ledger $secret
            }
            $keyPath=Join-Path $run.directory 'tls.key'
            if (Test-Path -LiteralPath $keyPath) { Remove-Item -LiteralPath $keyPath }
        }
        foreach ($item in $objects.items | Where-Object kind -ne 'MutatingWebhookConfiguration') {
            Invoke-Kube $run @('apply','--dry-run=server','-f','-') -InputText ($item | ConvertTo-Json -Depth 50) | Out-Null
            Apply-Resource $run $ledger $item
        }
        if ($config.volumeMode -eq 'pvc') {
            Invoke-Kube $run @('wait',"pvc/$($config.claims.scorch)",'-n','scorch','--for=jsonpath={.status.phase}=Bound',
                "--timeout=$($config.waitSeconds)s") | Out-Null
            $claim=Get-KubeObject $run 'pvc' $config.claims.scorch 'scorch'
            if (-not $claim -or $claim.status.phase -ne 'Bound') { throw 'The selected PVC is not Bound after the readiness wait.' }
        }
        Invoke-Kube $run @('rollout','status',"deployment/$($config.name)",'-n',$config.webhookNamespace,"--timeout=$($config.waitSeconds)s") | Out-Null
        $registration=($objects.items | Where-Object kind -eq 'MutatingWebhookConfiguration')
        Apply-Resource $run $ledger $registration
        Set-InjectionLabel $run $ledger 'scorch' $false
        $ledger.deployed=$true; $ledger.validated=$false
        Save-Ledger $run $ledger
        @{stage='installed-canary-only';next='Validate';canaryNamespace='scorch';unlabeledApplicationPodsExcluded=$true;
            claim=$(if ($config.volumeMode -eq 'pvc') {@{namespace='scorch';name=$claim.metadata.name;phase=$claim.status.phase;pv=$claim.spec.volumeName}} else {$null})}
    } elseif ($Operation -eq 'Validate') {
        if (-not $ledger.Contains('deployed') -or -not $ledger.deployed) { throw 'Deploy this run before validation.' }
        $registration=Get-KubeObject $run 'MutatingWebhookConfiguration' $webhookName ''
        Assert-Owned $run $registration
        $namespaceRules=$registration.webhooks[0].namespaceSelector.matchExpressions
        foreach ($expected in @(@{key='kubernetes.io/metadata.name';value='scorch'},@{key='nfs-injection/enabled';value='true'})) {
            $rules=@($namespaceRules | Where-Object key -eq $expected.key)
            if ($rules.Count -ne 1 -or $rules[0].operator -ne 'In' -or $rules[0].values.Count -ne 1 -or
                $rules[0].values[0] -cne $expected.value) { throw 'The installed webhook namespace selector is not restricted to enabled scorch.' }
        }
        $selector=$registration.webhooks[0].objectSelector
        $canaryScope=$selector.Contains('matchLabels') -and $selector.matchLabels['nfs-injection/canary-run'] -eq $run.runId
        if ($canaryScope -eq $ledger.activated) {
            throw 'The installed webhook is not restricted to this run''s canary Pods. Redeploy the reviewed canary-only scope before validation.'
        }
        # Validate is not approval-gated, so it must never change the scorch label.
        $namespace=Get-KubeObject $run 'namespace' 'scorch' ''
        if (-not $namespace) { throw 'Namespace no longer exists: scorch' }
        $labels=if ($namespace.metadata.Contains('labels')) { $namespace.metadata.labels } else { @{} }
        if (-not $ledger.labels.Contains('scorch') -or $ledger.labels.scorch.uid -ne $namespace.metadata.uid -or
            $labels['nfs-injection/enabled'] -cne 'true') {
            throw 'Validate is read-only and requires the scorch injection label applied by this run. It was removed, disabled or changed; run an approved Deploy or Activate instead.'
        }
        $ledger.validated=$false; Save-Ledger $run $ledger
        $index=0
        foreach ($selector in $config.testNodeSelectors) {
            foreach ($skip in @('none','annotation','label')) {
                $name="nfs-$($run.runId.Substring(0,12))-$index-$skip"
                $pod=New-Probe $run $config $name 'scorch' $selector $skip
                Invoke-Probe $run $config $pod ($skip -eq 'none')
            }
            $index++
        }
        $pod=New-Probe $run $config "nfs-unlabeled-$($run.runId.Substring(0,12))" 'scorch' $config.testNodeSelectors[0] 'none' $false
        Invoke-Probe $run $config $pod $ledger.activated
        $pod=New-Probe $run $config "nfs-excluded-$($run.runId.Substring(0,12))" $config.webhookNamespace $config.testNodeSelectors[0] 'none'
        Invoke-Probe $run $config $pod $false
        $ledger.installationStamp=Get-InstallationStamp $run $config
        $ledger.validated=$true; $ledger.validatedAt=[DateTime]::UtcNow.ToString('o'); Save-Ledger $run $ledger
        @{stage='admission-verified';tls=$true;containerAndInitMounts=$true;filesystemVerified=$false;dryRun=$true;alreadyActive=$ledger.activated;
            next=$(if ($ledger.activated) {'Inspect'} else {'Activate'})}
    } elseif ($Operation -eq 'Activate') {
        if (-not $ledger.validated) { throw 'Successful canary validation for this exact configuration is required.' }
        if ($ledger.installationStamp -ne (Get-InstallationStamp $run $config)) { throw 'Installation changed after validation. Validate again before activation.' }
        if ($ledger.activated) { return @{stage='activated';namespaces=$config.targetNamespaces;existingWorkloads='Unchanged';alreadyActive=$true} }
        foreach ($ns in $config.targetNamespaces) { Set-InjectionLabel $run $ledger $ns $false }
        $registration=Get-KubeObject $run 'MutatingWebhookConfiguration' $webhookName ''
        Assert-Owned $run $registration
        $patch=@(
            @{op='test';path='/metadata/resourceVersion';value=$registration.metadata.resourceVersion},
            @{op='test';path='/webhooks/0/objectSelector/matchLabels/nfs-injection~1canary-run';value=$run.runId},
            @{op='remove';path='/webhooks/0/objectSelector/matchLabels/nfs-injection~1canary-run'}
        )
        $activated=Invoke-Kube $run @('patch','MutatingWebhookConfiguration',$webhookName,'--type=json','-p',
            ($patch | ConvertTo-Json -Depth 10 -Compress -AsArray),'-o','json') | ConvertFrom-Json -AsHashtable
        Register-Resource $run $ledger $activated
        $ledger.activated=$true; $ledger.validated=$false; Save-Ledger $run $ledger
        $pod=New-Probe $run $config "nfs-active-$($run.runId.Substring(0,12))" 'scorch' $config.testNodeSelectors[0] 'none' $false
        Invoke-Probe $run $config $pod $true
        $ledger.installationStamp=Get-InstallationStamp $run $config
        $ledger.validated=$true; Save-Ledger $run $ledger
        @{stage='activated';namespaces=$config.targetNamespaces;ordinaryPodVerified=$true;existingWorkloads='Unchanged'}
    } elseif ($Operation -eq 'Inspect') {
        @{coverage=@(Get-Coverage $run $config);note='spec-mounted is not proof that an arbitrary application has completed filesystem I/O.'}
    } elseif ($Operation -eq 'Recreate') {
        if (-not $ledger.activated -or -not $ledger.validated -or $Workload -notmatch '^([a-z0-9-]+)/([a-z0-9.-]+)$') { throw 'Recreate requires an activated, verified run and one approved namespace/Deployment name.' }
        $ns=$Matches[1]; $name=$Matches[2]
        if ($ns -notin $config.targetNamespaces) { throw 'Deployment namespace is outside the approved allowlist.' }
        $deployment=Get-KubeObject $run 'deployment' $name $ns
        if (-not $deployment -or $deployment.spec.strategy.type -ne 'RollingUpdate' -or $deployment.spec.replicas -lt 1 -or
            $deployment.status['readyReplicas'] -ne $deployment.spec.replicas) { throw 'Only a healthy, nonzero RollingUpdate Deployment is supported. Other workloads require an administrator-managed plan.' }
        $capability=Test-Capability $run 'patch' "deployments.apps/$name" $ns
        if ($capability.result -ne 'pass') { throw 'Deployment patch permission denied/unknown.' }
        Invoke-Kube $run @('rollout','restart',"deployment/$name",'-n',$ns) | Out-Null
        Invoke-Kube $run @('rollout','status',"deployment/$name",'-n',$ns,"--timeout=$($config.waitSeconds)s") | Out-Null
        Get-Coverage $run $config
    } else {
        foreach ($ns in @($ledger.labels.Keys)) { Set-InjectionLabel $run $ledger $ns $true }
        $ledger.activated=$false; $ledger.validated=$false; Save-Ledger $run $ledger
        if ($Operation -eq 'Uninstall') {
            foreach ($record in $ledger.resources | Sort-Object { switch ($_.kind) { 'MutatingWebhookConfiguration' {0}; 'Namespace' {99}; default {1} } }) {
                if ($record.kind -in @('Namespace','StorageClass','PersistentVolume','PersistentVolumeClaim')) { continue }
                Remove-OwnedResource $run $record $config.waitSeconds
            }
            $ledger.deployed=$false; Save-Ledger $run $ledger
        }
        @{stage=$Operation;existingPods='Retain their existing mounts';namespacesAndStorage='Never deleted'}
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    if ($Operation -in @('Install','Deploy','Activate','Recreate','Disable','Uninstall') -and -not $Approve) {
        throw "$Operation requires explicit approval of its exact preview and -Approve."
    }
    $config=Read-Configuration $ConfigPath
    $run=Initialize-Run $RunDirectory
    try {
        $hash=Get-ObjectHash $config
        $ledger=Get-Ledger $run
        if ($ledger.Contains('configurationHash') -and $ledger.configurationHash -ne $hash) {
            throw 'Configuration changed. Use a new private run directory and obtain a new approved plan.'
        }
        $ledger.configurationHash=$hash
        Save-Ledger $run $ledger
        $full=if ($Operation -in @('Plan','Install','Deploy','Validate','Activate')) { $config } else { $null }
        $ready=Test-NfsPrerequisites $run $config.subscriptionId $config.resourceGroup $config.clusterName $full
        $steps=if ($Operation -eq 'Install') { @('Deploy','Validate','Activate') } else { @($Operation) }
        $results=@(foreach ($step in $steps) {
            Invoke-NfsStage $step $run $ledger $config $ready $hash $ConfigPath $Workload
        })
        if ($Operation -in @('Install','Recreate')) { $results | ConvertTo-Json -Depth 100 -AsArray }
        else { $results | ConvertTo-Json -Depth 100 }
    } finally { Clear-AksAzureCliAuthentication $run }
}
