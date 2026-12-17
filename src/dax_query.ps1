# Runs a DAX query file against the model open in Power BI Desktop (used by 12_validate_dashboard.py).
param([Parameter(Mandatory)][string]$QueryFile, [string]$OutCsv = "")
$il = (Get-AppxPackage -Name Microsoft.MicrosoftPowerBIDesktop).InstallLocation
[void][Reflection.Assembly]::LoadFrom("$il\bin\Microsoft.PowerBI.AdomdClient.dll")
$p = Get-Process msmdsrv | Select-Object -First 1
$port = (Get-NetTCPConnection -OwningProcess $p.Id -State Listen | Where-Object LocalAddress -eq "127.0.0.1" | Select-Object -First 1).LocalPort
$con = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$port")
$con.Open()
$cmd = $con.CreateCommand(); $cmd.CommandText = Get-Content $QueryFile -Raw
$r = $cmd.ExecuteReader(); $rows = @()
while ($r.Read()) { $o = [ordered]@{}; for ($i = 0; $i -lt $r.FieldCount; $i++) { $o[$r.GetName($i)] = $r.GetValue($i) }; $rows += [pscustomobject]$o }
$r.Close(); $con.Close()
if ($OutCsv) { $rows | Export-Csv $OutCsv -NoTypeInformation -Encoding UTF8; "rows: $($rows.Count)" } else { $rows | Format-Table -AutoSize | Out-String -Width 300 }
