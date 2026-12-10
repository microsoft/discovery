#Requires -Version 7.4
[CmdletBinding()]
param([string]$Namespace, [string]$ServiceName, [int]$Days, [int]$CaDays, [string]$OutDirectory)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Test-WebhookCertificate {
    param([string]$Certificate, [string]$Key, [string]$Ca, [string]$DnsName)
    $leaf=[Security.Cryptography.X509Certificates.X509Certificate2]::CreateFromPem($Certificate,$Key)
    $issuer=$null; $chain=$null
    try {
        $issuer=[Security.Cryptography.X509Certificates.X509Certificate2]::CreateFromPem($Ca)
        $now=[DateTime]::UtcNow
        if ($leaf.NotBefore.ToUniversalTime() -gt $now -or $leaf.NotAfter.ToUniversalTime() -le $now -or
            $issuer.NotAfter.ToUniversalTime() -le $now) { throw 'Webhook certificate or CA is not currently valid.' }
        if (-not $leaf.MatchesHostname($DnsName,$false,$false)) { throw 'Webhook certificate SAN does not match the selected Service DNS name.' }
        $chain=[Security.Cryptography.X509Certificates.X509Chain]::new()
        $chain.ChainPolicy.TrustMode=[Security.Cryptography.X509Certificates.X509ChainTrustMode]::CustomRootTrust
        $chain.ChainPolicy.CustomTrustStore.Add($issuer) | Out-Null
        $chain.ChainPolicy.RevocationMode=[Security.Cryptography.X509Certificates.X509RevocationMode]::NoCheck
        if (-not $chain.Build($leaf)) { throw 'Webhook certificate chain did not validate against the selected CA.' }
        return @{fingerprint=$issuer.Thumbprint;expiry=$leaf.NotAfter.ToUniversalTime().ToString('o')}
    } finally {
        if ($chain) { $chain.Dispose() }; if ($issuer) { $issuer.Dispose() }; $leaf.Dispose()
    }
}

function Test-WebhookSecret {
    param($Secret, [string]$Ca, [string]$DnsName)
    if (-not $Secret -or $Secret.type -ne 'kubernetes.io/tls' -or -not $Secret.Contains('data') -or
        @('tls.crt','tls.key','ca.crt' | Where-Object { -not $Secret.data.Contains($_) }).Count) {
        throw 'Webhook TLS Secret must contain tls.crt, tls.key and ca.crt.'
    }
    $metadata=Test-WebhookCertificate `
        ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Secret.data['tls.crt']))) `
        ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Secret.data['tls.key']))) $Ca $DnsName
    $secretCa=[Security.Cryptography.X509Certificates.X509Certificate2]::CreateFromPem(
        [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Secret.data['ca.crt'])))
    try {
        if ($secretCa.Thumbprint -ne $metadata.fingerprint) { throw 'Webhook Secret CA does not match the selected CA certificate.' }
    } finally { $secretCa.Dispose() }
    return $metadata
}

function New-WebhookCertificate {
    param([string]$Namespace, [string]$ServiceName, [int]$Days, [int]$CaDays)
    if ($Namespace -notmatch '^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$' -or
        $ServiceName -notmatch '^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$' -or
        $Days -lt 1 -or $CaDays -le $Days -or $CaDays -gt 3650) { throw 'Invalid certificate DNS names or lifetimes.' }
    $caKey = [Security.Cryptography.RSA]::Create(2048)
    $key = [Security.Cryptography.RSA]::Create(2048)
    $ca = $null; $leaf = $null
    try {
        $algorithm=[Security.Cryptography.HashAlgorithmName]::SHA256
        $padding=[Security.Cryptography.RSASignaturePadding]::Pkcs1
        $request=[Security.Cryptography.X509Certificates.CertificateRequest]::new("CN=$ServiceName-ca", $caKey, $algorithm, $padding)
        $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($true,$false,0,$true))
        $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new(
            [Security.Cryptography.X509Certificates.X509KeyUsageFlags]::KeyCertSign,$true))
        $start=[DateTimeOffset]::UtcNow.AddMinutes(-5)
        $ca=$request.CreateSelfSigned($start,[DateTimeOffset]::UtcNow.AddDays($CaDays))
        $dns="$ServiceName.$Namespace.svc"
        $request=[Security.Cryptography.X509Certificates.CertificateRequest]::new("CN=$dns", $key, $algorithm, $padding)
        $san=[Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new()
        $san.AddDnsName($dns); $san.AddDnsName("$dns.cluster.local")
        $request.CertificateExtensions.Add($san.Build())
        $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($false,$false,0,$true))
        $usages=[Security.Cryptography.OidCollection]::new()
        $usages.Add([Security.Cryptography.Oid]::new('1.3.6.1.5.5.7.3.1')) | Out-Null
        $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]::new($usages,$true))
        $serial=[Security.Cryptography.RandomNumberGenerator]::GetBytes(16)
        $leaf=$request.Create($ca,$start,[DateTimeOffset]::UtcNow.AddDays($Days),$serial)
        $bundle=@{
            certificate=$leaf.ExportCertificatePem(); key=$key.ExportPkcs8PrivateKeyPem()
            ca=$ca.ExportCertificatePem(); expiry=$leaf.NotAfter.ToUniversalTime().ToString('o')
            fingerprint=$ca.Thumbprint
        }
        Test-WebhookCertificate $bundle.certificate $bundle.key $bundle.ca $dns | Out-Null
        return $bundle
    } finally {
        if ($leaf) { $leaf.Dispose() }; if ($ca) { $ca.Dispose() }
        $key.Dispose(); $caKey.Dispose()
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    . (Join-Path $PSScriptRoot 'NfsInjector.Common.ps1')
    $run=Initialize-Run $OutDirectory
    foreach ($name in @('tls.crt','tls.key','ca.crt')) {
        if (Test-Path -LiteralPath (Join-Path $run.directory $name)) { throw "Refusing to overwrite $name." }
    }
    $bundle=New-WebhookCertificate $Namespace $ServiceName $Days $CaDays
    [IO.File]::WriteAllText((Join-Path $run.directory 'tls.crt'),$bundle.certificate)
    [IO.File]::WriteAllText((Join-Path $run.directory 'tls.key'),$bundle.key)
    [IO.File]::WriteAllText((Join-Path $run.directory 'ca.crt'),$bundle.ca)
    if (-not $IsWindows) { [IO.File]::SetUnixFileMode((Join-Path $run.directory 'tls.key'),[IO.UnixFileMode]384) }
    @{directory=$run.directory;expiry=$bundle.expiry;caFingerprint=$bundle.fingerprint} | ConvertTo-Json
}
