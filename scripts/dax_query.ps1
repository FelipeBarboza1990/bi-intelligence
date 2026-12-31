# Executa consultas DAX no modelo aberto no Power BI Desktop (instância local do Analysis Services).
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dax_query.ps1 -File consultas.json
#   consultas.json: {"nome": "EVALUATE ...", ...}  ->  imprime {"nome": [linhas...], ...} em JSON (UTF-8)
param(
    [Parameter(Mandatory = $true)][string]$File,
    [int]$Port = 0,
    [string]$PowerBIBin = "C:\Program Files\Microsoft Power BI Desktop\bin"
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[void][System.Reflection.Assembly]::LoadFrom((Join-Path $PowerBIBin "Microsoft.PowerBI.AdomdClient.dll"))

if ($Port -eq 0) {
    # O Desktop grava a porta da instância local em msmdsrv.port.txt (UTF-16); usa o workspace mais recente.
    $workspaces = Join-Path $env:LOCALAPPDATA "Microsoft\Power BI Desktop\AnalysisServicesWorkspaces"
    $portFile = Get-ChildItem -Path $workspaces -Recurse -Filter msmdsrv.port.txt |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $portFile) { throw "Nenhuma instância do Power BI Desktop encontrada. Abra o .pbip antes." }
    $Port = [int]([System.IO.File]::ReadAllText($portFile.FullName, [System.Text.Encoding]::Unicode).Trim())
}

$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection "Data Source=localhost:$Port"
$conn.Open()
try {
    $text = Get-Content -Raw -Encoding UTF8 $File
    $queries = $text | ConvertFrom-Json
    $result = [ordered]@{}
    foreach ($q in $queries.PSObject.Properties) {
        $cmd = $conn.CreateCommand()
        $cmd.CommandText = $q.Value
        $reader = $cmd.ExecuteReader()
        $rows = New-Object System.Collections.ArrayList
        while ($reader.Read()) {
            $row = [ordered]@{}
            for ($i = 0; $i -lt $reader.FieldCount; $i++) {
                $value = $reader.GetValue($i)
                if ($value -is [DBNull]) { $value = $null }
                $row[$reader.GetName($i)] = $value
            }
            [void]$rows.Add($row)
        }
        $reader.Close()
        $result[$q.Name] = $rows
    }
    $result | ConvertTo-Json -Depth 6 -Compress
}
finally {
    $conn.Close()
}
