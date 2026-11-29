$modulePath = Join-Path $PSScriptRoot '..\scripts\lib\OnboardingCommon.psm1'
$stage3Path = Join-Path $PSScriptRoot '..\scripts\stage3-validation\stage3_validate.ps1'
Import-Module $modulePath -Force
$script:Stage3ScriptRoot = Split-Path -Parent $stage3Path

$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    (Resolve-Path $stage3Path),
    [ref]$tokens,
    [ref]$errors
)
if ($errors.Count) { throw ($errors.Message -join [Environment]::NewLine) }
foreach ($name in @(
        'Get-NetworkResourceGroup',
        'Get-SubnetPrefixes',
        'Get-ConfiguredVnets',
        'Get-ProfileSubnetRoles',
        'Invoke-CheckNsgEffective',
        'Invoke-CheckEffectiveRoutes',
        'Invoke-CheckDnsAndPe',
        'Invoke-CheckQuota'
    )) {
    $functionAst = $ast.Find({
            param($node)
            $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name
        }, $true)
    if (-not $functionAst) { throw "$name was not found in $stage3Path." }
    Invoke-Expression $functionAst.Extent.Text
}

function New-Stage3DnsConfig {
    [pscustomobject]@{
        resourceGroup = 'platform-rg'
        network       = [pscustomobject]@{
            networkResourceGroup = 'network-rg'
            dnsResourceGroup     = 'dns-rg'
            vnetName              = 'vnet'
        }
        storage       = [pscustomobject]@{
            accountId = '/subscriptions/sub/resourceGroups/storage-rg/providers/Microsoft.Storage/storageAccounts/data'
        }
    }
}

Describe 'Stage 3 selected system SKU quota re-check' {
    BeforeEach {
        $config = [pscustomobject]@{
            subscriptionId = 'sub'
            resourceGroup = 'platform-rg'
            workloadRegion = 'eastus'
            systemSku = 'Standard_D16as_v5'
            names = [pscustomobject]@{ supercomputer = 'sc' }
            waivers = @()
        }
        Mock Invoke-Az { 'NotFound' }
        Mock Get-VcpuQuotaResult {
            New-CheckResult -Id 'vcpu-quota' -Name 'Compute vCPU quota' -Status 'Fail' -Fr 'FR3.6e' -Detail 'Selected SKU has insufficient quota.'
        }
    }

    It 'passes the selected SKU to the shared quota check and preserves a failure' {
        $result = Invoke-CheckQuota -Config $config -Profile 'supercomputer'

        $result.status | Should Be 'Fail'
        Assert-MockCalled Get-VcpuQuotaResult -Times 1 -Exactly -Scope It -ParameterFilter {
            $Config.systemSku -eq 'Standard_D16as_v5' -and $Fr -eq 'FR3.6e' -and $RerunStage -eq 'Stage 3'
        }
    }

    It 'preserves the skip for a supercomputer that already holds its quota' {
        Mock Invoke-Az { 'Succeeded' }

        $result = Invoke-CheckQuota -Config $config -Profile 'supercomputer'

        $result.status | Should Be 'Skip'
        Assert-MockCalled Get-VcpuQuotaResult -Times 0 -Exactly -Scope It
    }
}

# The stage function reads dependency-spec.json relative to its script location. These focused
# tests exercise one supplied subnet at a time, so no profile filtering is needed.
function Get-ProfileSubnetRoles {
    param([string]$Profile)
    return $null
}

function New-Stage3NetworkConfig {
    param(
        [string]$Role = 'nodepool',
        [string]$OutboundType = 'UserDefinedRouting',
        [string]$NvaNextHop = '10.0.0.4'
    )
    [pscustomobject]@{
        subscriptionId = 'sub'
        resourceGroup  = 'platform-rg'
        network        = [pscustomobject]@{
            networkResourceGroup = 'network-rg'
            vnetCidr             = '10.0.0.0/8'
            outboundType         = $OutboundType
            nvaNextHop            = $NvaNextHop
            subnets              = @([pscustomobject]@{
                    role = $Role
                    cidr = '10.0.0.0/26'
                    id   = "/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet/subnets/$Role"
                })
        }
    }
}

function New-AllowRule {
    param(
        [string]$Name,
        [string]$Direction,
        [string]$Access = 'Allow',
        [int]$Priority = 200,
        [string]$Port = '*',
        [string]$Source = '*',
        [string]$Destination = '*'
    )
    [pscustomobject]@{
        name                     = $Name
        direction                = $Direction
        access                   = $Access
        priority                 = $Priority
        destinationPortRange     = $Port
        sourceAddressPrefix      = $Source
        destinationAddressPrefix = $Destination
    }
}

Describe 'Stage 3 effective NSG validation' {
    BeforeEach {
        $global:Stage3Subnet = [pscustomobject]@{
            id                   = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet/subnets/nodepool'
            networkSecurityGroup = $null
        }
        $global:Stage3Nics = @()
        $global:Stage3Nsg = $null
        $global:Stage3EffectiveNsg = @()
        Mock Get-AzJson { $global:Stage3Subnet } -ParameterFilter { $Args -contains 'subnet' -and $Args -contains 'show' }
        Mock Get-AzJson { @($global:Stage3Nics) } -ParameterFilter { $Args -contains 'nic' -and $Args -contains 'list' }
        Mock Get-AzJson { @($global:Stage3EffectiveNsg) } -ParameterFilter { $Args -contains 'list-effective-nsg' }
        Mock Get-AzJson { $global:Stage3Nsg } -ParameterFilter { $Args -contains 'nsg' -and $Args -contains 'show' }
    }

    AfterEach {
        Remove-Variable Stage3Subnet, Stage3Nics, Stage3Nsg, Stage3EffectiveNsg -Scope Global -ErrorAction SilentlyContinue
    }

    It 'passes when the subnet has no NSG and Azure implicit defaults apply' {
        $result = @(Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig) -Profile 'supercomputer')

        $result[0].status | Should Be 'Pass'
        $result[0].data.source | Should Be 'no-nsg'
    }

    It 'passes the no-NIC fallback when the subnet NSG allows internet and east-west traffic' {
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/networkSecurityGroups/nsg' }
        $global:Stage3Nsg = [pscustomobject]@{
            securityRules = @(
                (New-AllowRule -Name 'internet' -Direction 'Outbound' -Port '443' -Destination 'Internet'),
                (New-AllowRule -Name 'east-west' -Direction 'Inbound' -Port '*' -Source 'VirtualNetwork' -Destination 'VirtualNetwork')
            )
            defaultSecurityRules = @()
        }

        $result = @(Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig) -Profile 'supercomputer')

        $result[0].status | Should Be 'Pass'
        $result[0].data.source | Should Be 'subnet-nsg-fallback'
    }

    It 'honors a higher-priority deny over a lower-priority internet allow' {
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/networkSecurityGroups/nsg' }
        $global:Stage3Nsg = [pscustomobject]@{
            securityRules = @(
                (New-AllowRule -Name 'deny-internet' -Direction 'Outbound' -Access 'Deny' -Priority 100 -Port '443' -Destination 'Internet'),
                (New-AllowRule -Name 'allow-internet' -Direction 'Outbound' -Priority 200 -Port '443' -Destination 'Internet'),
                (New-AllowRule -Name 'east-west' -Direction 'Inbound' -Priority 200 -Port '10250' -Source 'VirtualNetwork' -Destination 'VirtualNetwork')
            )
            defaultSecurityRules = @()
        }

        $result = @(Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig) -Profile 'supercomputer')

        $result[0].status | Should Be 'Fail'
        ($result[0].data.missingRules -contains 'Allow-Internet-Out-443') | Should Be $true
    }

    It 'accepts explicit VNet CIDRs and plural subnet CIDRs for east-west access' {
        $config = New-Stage3NetworkConfig
        $config.network.subnets += [pscustomobject]@{
            role = 'managedcluster'
            cidr = '10.0.1.0/26'
            id = 'managedcluster-subnet'
        }
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = 'nsg' }
        $eastWest = New-AllowRule -Name 'east-west' -Direction 'Inbound' -Source $config.network.vnetCidr -Destination $config.network.vnetCidr
        $global:Stage3Nsg = [pscustomobject]@{
            securityRules = @(
                (New-AllowRule -Name 'internet' -Direction 'Outbound' -Port '443' -Destination 'Internet'),
                $eastWest
            )
            defaultSecurityRules = @()
        }

        $results = @(Invoke-CheckNsgEffective -Config $config)
        @($results | Where-Object status -ne 'Pass').Count | Should Be 0

        $eastWest.sourceAddressPrefix = ''
        $eastWest.destinationAddressPrefix = ''
        $eastWest | Add-Member sourceAddressPrefixes @('10.0.0.0/26', '10.0.1.0/26')
        $eastWest | Add-Member destinationAddressPrefixes @('10.0.0.0/26', '10.0.1.0/26')

        $results = @(Invoke-CheckNsgEffective -Config $config)
        @($results | Where-Object status -ne 'Pass').Count | Should Be 0

        $eastWest.sourceAddressPrefixes = @('10.0.0.0/26')
        $results = @(Invoke-CheckNsgEffective -Config $config)
        @($results | Where-Object status -eq 'Fail').Count | Should Be 2
    }

    It 'honors explicit-CIDR denies and rejects unrelated or partial east-west prefixes' {
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = 'nsg' }
        foreach ($destination in @('10.1.0.0/26', '10.0.0.0/27', '10.0.0.0/26')) {
            $eastWest = New-AllowRule -Name 'east-west' -Direction 'Inbound' -Source '10.0.0.0/26' -Destination $destination
            $global:Stage3Nsg = [pscustomobject]@{
                securityRules = @(
                    (New-AllowRule -Name 'internet' -Direction 'Outbound' -Port '443' -Destination 'Internet'),
                    $eastWest
                )
                defaultSecurityRules = @()
            }
            if ($destination -eq '10.0.0.0/26') {
                $global:Stage3Nsg.securityRules += New-AllowRule -Name 'deny-east-west' -Direction 'Inbound' -Access 'Deny' -Priority 100 -Port '10250' -Source '10.0.0.0/26' -Destination '10.0.0.0/26'
            }

            $result = Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig)

            $result.status | Should Be 'Fail'
            ($result.data.missingRules -contains 'East-West-Discovery') | Should Be $true
        }
    }

    It 'does not accept AzureCloud-only or UDP-only egress as Internet HTTPS access' {
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = 'nsg' }
        foreach ($destination in @('AzureCloud', 'Internet')) {
            $internet = New-AllowRule -Name 'egress' -Direction 'Outbound' -Port '443' -Destination $destination
            if ($destination -eq 'Internet') { $internet | Add-Member protocol 'Udp' }
            $global:Stage3Nsg = [pscustomobject]@{
                securityRules = @($internet, (New-AllowRule -Name 'east-west' -Direction 'Inbound' -Source 'VirtualNetwork'))
                defaultSecurityRules = @()
            }

            $result = Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig)

            $result.status | Should Be 'Fail'
            ($result.data.missingRules -contains 'Allow-Internet-Out-443') | Should Be $true
        }
    }

    It 'requires both HTTPS and kubelet ports for compute east-west traffic' {
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = 'nsg' }
        $global:Stage3Nsg = [pscustomobject]@{
            securityRules = @(
                (New-AllowRule -Name 'internet' -Direction 'Outbound' -Port '443' -Destination 'Internet'),
                (New-AllowRule -Name 'east-west' -Direction 'Inbound' -Port '443' -Source 'VirtualNetwork')
            )
            defaultSecurityRules = @()
        }

        $result = Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig)

        $result.status | Should Be 'Fail'
        ($result.data.missingRules -contains 'East-West-Discovery') | Should Be $true
    }

    It 'fails with an explicit diagnostic when the attached NSG is unreadable' {
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = 'nsg' }

        $result = Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig)

        $result.status | Should Be 'Fail'
        $result.detail | Should Match 'Unable to read NSG rules'
        $result.detail | Should Not Match 'no NSG is attached'
    }

    It 'does not treat an Azure load balancer source as VNet east-west access' {
        $global:Stage3Subnet.networkSecurityGroup = [pscustomobject]@{ id = 'nsg' }
        $global:Stage3Nsg = [pscustomobject]@{
            securityRules = @(
                (New-AllowRule -Name 'internet' -Direction 'Outbound' -Destination 'Internet'),
                (New-AllowRule -Name 'load-balancer' -Direction 'Inbound' -Source 'AzureLoadBalancer')
            )
            defaultSecurityRules = @()
        }

        $result = Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig)

        $result.status | Should Be 'Fail'
        ($result.data.missingRules -contains 'East-West-Discovery') | Should Be $true
    }

    It 'requires every effective NSG to allow a path regardless of another groups priority' {
        $global:Stage3Nics = @([pscustomobject]@{
                id = 'nic'
                provisioningState = 'Succeeded'
                virtualMachine = [pscustomobject]@{ id = 'vm' }
                ipConfigurations = @([pscustomobject]@{ subnet = [pscustomobject]@{ id = $global:Stage3Subnet.id } })
            })
        $global:Stage3EffectiveNsg = @(
            [pscustomobject]@{ effectiveSecurityRules = @(
                (New-AllowRule -Name 'internet' -Direction 'Outbound' -Priority 100 -Destination 'Internet'),
                (New-AllowRule -Name 'east-west' -Direction 'Inbound' -Source 'VirtualNetwork')
            ) },
            [pscustomobject]@{ effectiveSecurityRules = @(
                (New-AllowRule -Name 'deny-internet' -Direction 'Outbound' -Access 'Deny' -Priority 200 -Destination 'Internet'),
                (New-AllowRule -Name 'east-west' -Direction 'Inbound' -Source 'VirtualNetwork')
            ) }
        )

        $result = Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig)

        $result.status | Should Be 'Fail'
    }

    It 'fails rather than falling back when a usable NIC has no readable effective rules' {
        $subnetId = $global:Stage3Subnet.id
        $global:Stage3Nics = @([pscustomobject]@{
                id                = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/networkInterfaces/nic'
                provisioningState = 'Succeeded'
                virtualMachine    = [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Compute/virtualMachines/vm' }
                ipConfigurations  = @([pscustomobject]@{ subnet = [pscustomobject]@{ id = $subnetId } })
            })

        $result = @(Invoke-CheckNsgEffective -Config (New-Stage3NetworkConfig) -Profile 'supercomputer')

        $result[0].status | Should Be 'Fail'
        $result[0].data.source | Should Be 'effective'
    }
}

Describe 'Stage 3 effective route validation' {
    BeforeEach {
        $global:Stage3Subnet = [pscustomobject]@{
            id         = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet/subnets/nodepool'
            routeTable = [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/routeTables/rt' }
        }

        $global:Stage3Nics = @()
        $global:Stage3RouteTable = [pscustomobject]@{ routes = @() }
        Mock Get-AzJson { $global:Stage3Subnet } -ParameterFilter { $Args -contains 'subnet' -and $Args -contains 'show' }
        Mock Get-AzJson { @($global:Stage3Nics) } -ParameterFilter { $Args -contains 'nic' -and $Args -contains 'list' }
        Mock Get-AzJson { $global:Stage3RouteTable } -ParameterFilter { $Args -contains 'route-table' -and $Args -contains 'show' }
    }

    AfterEach {
        Remove-Variable Stage3Subnet, Stage3Nics, Stage3RouteTable -Scope Global -ErrorAction SilentlyContinue
    }

    It 'passes UDR fallback when the default route targets the configured appliance' {
        $global:Stage3RouteTable.routes = @([pscustomobject]@{
                addressPrefix   = '0.0.0.0/0'
                nextHopType     = 'VirtualAppliance'
                nextHopIpAddress = '10.0.0.4'
            })

        $result = @(Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig) -Profile 'supercomputer')

        $result[0].status | Should Be 'Pass'
        $result[0].data.source | Should Be 'route-table-fallback'
    }

    It 'fails UDR fallback when the appliance IP does not match configuration' {
        $global:Stage3RouteTable.routes = @([pscustomobject]@{
                addressPrefix   = '0.0.0.0/0'
                nextHopType     = 'VirtualAppliance'
                nextHopIpAddress = '10.0.0.5'
            })

        $result = @(Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig) -Profile 'supercomputer')

        $result[0].status | Should Be 'Fail'
    }

    It 'fails when UDR has no configured appliance IP' {
        $global:Stage3RouteTable.routes = @([pscustomobject]@{
                addressPrefix = '0.0.0.0/0'
                nextHopType = 'VirtualAppliance'
                nextHopIpAddress = '10.0.0.4'
            })

        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -NvaNextHop '')

        $result.status | Should Be 'Fail'
    }

    It 'does not assume system routing when an attached route table is unreadable' {
        $global:Stage3RouteTable = $null

        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -OutboundType 'LoadBalancer')

        $result.status | Should Be 'Fail'
        $result.detail | Should Match 'Unable to read'
    }

    It 'checks managed-cluster Internet egress as well as its local route' {
        $global:Stage3RouteTable.routes = @([pscustomobject]@{
                addressPrefix = '10.0.0.0/26'
                nextHopType = 'VnetLocal'
            })

        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -Role 'managedcluster')
        $result.status | Should Be 'Fail'

        $global:Stage3RouteTable.routes += [pscustomobject]@{
            addressPrefix = '0.0.0.0/0'
            nextHopType = 'VirtualAppliance'
            nextHopIpAddress = '10.0.0.4'
        }
        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -Role 'managedcluster')
        $result.status | Should Be 'Pass'
    }

    It 'rejects a covering appliance route for managed-cluster local traffic in LoadBalancer mode' {
        $global:Stage3RouteTable.routes = @([pscustomobject]@{
                addressPrefix = '10.0.0.0/8'
                nextHopType = 'VirtualAppliance'
                nextHopIpAddress = '10.0.0.4'
            })

        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -Role 'managedcluster' -OutboundType 'LoadBalancer')

        $result.status | Should Be 'Fail'
    }

    It 'preserves system VNet routing when a LoadBalancer user route is less specific' {
        $config = New-Stage3NetworkConfig -Role 'managedcluster' -OutboundType 'LoadBalancer'
        $config.network.vnetCidr = '10.0.0.0/16'
        $global:Stage3RouteTable.routes = @(
            [pscustomobject]@{ addressPrefix = '0.0.0.0/0'; nextHopType = 'Internet' },
            [pscustomobject]@{ addressPrefix = '10.0.0.0/8'; nextHopType = 'VirtualAppliance'; nextHopIpAddress = '10.0.0.4' }
        )

        $result = Invoke-CheckEffectiveRoutes -Config $config

        $result.status | Should Be 'Pass'
        $result.data.managedClusterLocalHop | Should Be 'VnetLocal'
    }

    It 'fails LoadBalancer validation when effective route data cannot be read' {
        $global:Stage3Nics = @([pscustomobject]@{
                id = 'nic'
                virtualMachine = [pscustomobject]@{
                    id = '/subscriptions/sub/resourceGroups/platform-rg/providers/Microsoft.Compute/virtualMachines/vm'
                }
                ipConfigurations = @([pscustomobject]@{
                    subnet = [pscustomobject]@{ id = $global:Stage3Subnet.id }
                    privateIPAddress = '10.0.0.4'
                })
            })
        Mock Get-AzJson { $null } -ParameterFilter { $Args -contains 'show-effective-route-table' -or $Args -contains 'show-next-hop' }

        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -OutboundType 'LoadBalancer')

        $result.status | Should Be 'Fail'
        $result.detail | Should Match 'Unable to read'
    }

    It 'prefers an active user default route over system routes and checks the live next hop' {
        $global:Stage3Nics = @([pscustomobject]@{
                id = 'nic'
                virtualMachine = [pscustomobject]@{
                    id = '/subscriptions/sub/resourceGroups/platform-rg/providers/Microsoft.Compute/virtualMachines/vm'
                }
                ipConfigurations = @([pscustomobject]@{
                    subnet = [pscustomobject]@{ id = $global:Stage3Subnet.id }
                    privateIPAddress = '10.0.0.5'
                })
            })
        Mock Get-AzJson {
            [pscustomobject]@{ value = @(
                [pscustomobject]@{ addressPrefix = @('0.0.0.0/0'); nextHopType = 'Internet'; source = 'Default'; state = 'Active' },
                [pscustomobject]@{ addressPrefix = @('0.0.0.0/0'); nextHopType = 'None'; source = 'User'; state = 'Invalid' },
                [pscustomobject]@{ addressPrefix = @('0.0.0.0/0'); nextHopType = 'VirtualAppliance'; nextHopIpAddress = @('10.0.0.4'); source = 'User'; state = 'Active' }
            ) }
        } -ParameterFilter { $Args -contains 'show-effective-route-table' }
        Mock Get-AzJson {
            [pscustomobject]@{ nextHopType = 'VirtualAppliance'; nextHopIpAddress = '10.0.0.4' }
        } -ParameterFilter { $Args -contains 'show-next-hop' }

        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig)
        $result.status | Should Be 'Pass'

        Mock Get-AzJson {
            [pscustomobject]@{ nextHopType = 'None' }
        } -ParameterFilter { $Args -contains 'show-next-hop' }
        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig)
        $result.status | Should Be 'Fail'
    }

    It 'does not let a broad VnetLocal route hide a more specific managed-cluster black hole' {
        $global:Stage3RouteTable.routes = @(
            [pscustomobject]@{ addressPrefix = '0.0.0.0/0'; nextHopType = 'VirtualAppliance'; nextHopIpAddress = '10.0.0.4' },
            [pscustomobject]@{ addressPrefix = '10.0.0.0/8'; nextHopType = 'VnetLocal' },
            [pscustomobject]@{ addressPrefix = '10.0.0.0/26'; nextHopType = 'None' }
        )

        $result = Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -Role 'managedcluster')

        $result.status | Should Be 'Fail'
        $result.data.managedClusterLocalHop | Should Be 'None'
    }

    It 'passes LoadBalancer mode when no user default route overrides Azure routing' {
        $result = @(Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -OutboundType 'LoadBalancer' -NvaNextHop '') -Profile 'supercomputer')

        $result[0].status | Should Be 'Pass'
    }

    It 'fails when the managed-cluster subnet is routed through an appliance' {
        $global:Stage3Subnet.id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet/subnets/managedcluster'
        $global:Stage3RouteTable.routes = @([pscustomobject]@{
                addressPrefix   = '10.0.0.0/26'
                nextHopType     = 'VirtualAppliance'
                nextHopIpAddress = '10.0.0.4'
            })

        $result = @(Invoke-CheckEffectiveRoutes -Config (New-Stage3NetworkConfig -Role 'managedcluster') -Profile 'supercomputer')

        $result[0].status | Should Be 'Fail'
    }
}

Describe 'Stage 3 private DNS validation' {
    BeforeEach {
        $global:Stage3DnsLinks = @([pscustomobject]@{
                virtualNetwork = [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet' }
            })
        $global:Stage3PrivateEndpoints = @()
        $global:Stage3DnsZoneGroups = @()
        Mock Get-AzJson { [pscustomobject]@{ name = 'zone' } } -ParameterFilter {
            $Args -contains 'private-dns' -and $Args -contains 'zone' -and $Args -contains 'show'
        }
        Mock Get-AzJson { @($global:Stage3DnsLinks) } -ParameterFilter {
            $Args -contains 'private-dns' -and $Args -contains 'link' -and $Args -contains 'list'
        }
        Mock Get-AzJson { @($global:Stage3PrivateEndpoints) } -ParameterFilter {
            $Args -contains 'private-endpoint' -and $Args -contains 'list'
        }
        Mock Get-AzJson { @($global:Stage3DnsZoneGroups) } -ParameterFilter {
            $Args -contains 'dns-zone-group' -and $Args -contains 'list'
        }
        Mock Get-AzJson {
            [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet' }
        } -ParameterFilter {
            $Args -contains 'vnet' -and $Args -contains 'show' -and $Args -contains 'network-rg'
        }
    }

    AfterEach {
        Remove-Variable Stage3DnsLinks, Stage3PrivateEndpoints, Stage3DnsZoneGroups -Scope Global -ErrorAction SilentlyContinue
    }

    It 'does not check private DNS zones for any profile' {
        foreach ($profileName in @('supercomputer', 'workspace', 'bookshelf')) {
            $results = @(Invoke-CheckDnsAndPe -Config (New-Stage3DnsConfig) -Profile $profileName)
            @($results | Where-Object { $_.id -like 'private-dns-zone-*' }).Count | Should Be 0
        }
        Assert-MockCalled Get-AzJson -Scope It -Times 0 -ParameterFilter {
            $Args -contains 'private-dns' -and $Args -contains 'zone' -and $Args -contains 'show'
        }
    }

    It 'searches endpoint resource groups' {
        $null = @(Invoke-CheckDnsAndPe -Config (New-Stage3DnsConfig) -Profile 'supercomputer')

        foreach ($resourceGroup in @('network-rg', 'platform-rg', 'storage-rg')) {
            Assert-MockCalled Get-AzJson -Scope It -Times 1 -ParameterFilter {
                $Args -contains 'private-endpoint' -and $Args -contains 'list' -and $Args -contains $resourceGroup
            }
        }
        Assert-MockCalled Get-AzJson -Scope It -Times 0 -ParameterFilter {
            $Args -contains 'private-endpoint' -and $Args -contains 'list' -and $Args -contains 'dns-rg'
        }
    }

    It 'accepts a succeeded DNS zone group when custom DNS configs are empty' {
        $global:Stage3PrivateEndpoints = @([pscustomobject]@{
                id                            = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/privateEndpoints/pe'
                name                          = 'pe'
                provisioningState             = 'Succeeded'
                subnet                        = [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet/subnets/pe' }
                privateLinkServiceConnections = @([pscustomobject]@{
                        privateLinkServiceConnectionState = [pscustomobject]@{ status = 'Approved' }
                    })
                customDnsConfigs              = @()
            })
        $global:Stage3DnsZoneGroups = @([pscustomobject]@{
                provisioningState     = 'Succeeded'
                privateDnsZoneConfigs = @([pscustomobject]@{
                        privateDnsZoneId = '/subscriptions/sub/resourceGroups/dns-rg/providers/Microsoft.Network/privateDnsZones/privatelink.blob.core.windows.net'
                    })
            })

        $results = @(Invoke-CheckDnsAndPe -Config (New-Stage3DnsConfig) -Profile 'supercomputer')
        $endpoint = @($results | Where-Object id -eq 'private-endpoint-pe')[0]

        $endpoint.status | Should Be 'Pass'
        $endpoint.data.approved | Should Be $true
        $endpoint.data.succeededDnsZoneGroups | Should Be 1
        $endpoint.data.customDnsConfigCount | Should Be 0
    }

    It 'fails an approved endpoint without a succeeded DNS zone group or custom DNS configuration' {
        $global:Stage3PrivateEndpoints = @([pscustomobject]@{
                id                            = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/privateEndpoints/pe'
                name                          = 'pe'
                provisioningState             = 'Succeeded'
                subnet                        = [pscustomobject]@{ id = '/subscriptions/sub/resourceGroups/network-rg/providers/Microsoft.Network/virtualNetworks/vnet/subnets/pe' }
                privateLinkServiceConnections = @([pscustomobject]@{
                        privateLinkServiceConnectionState = [pscustomobject]@{ status = 'Approved' }
                    })
                customDnsConfigs              = @()
            })

        $results = @(Invoke-CheckDnsAndPe -Config (New-Stage3DnsConfig) -Profile 'supercomputer')
        $endpoint = @($results | Where-Object id -eq 'private-endpoint-pe')[0]

        $endpoint.status | Should Be 'Fail'
        $endpoint.data.succeededDnsZoneGroups | Should Be 0
        $endpoint.data.customDnsConfigCount | Should Be 0
    }
}
