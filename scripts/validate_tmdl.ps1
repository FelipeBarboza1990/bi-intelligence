# Desserializa a pasta TMDL com a biblioteca TOM que acompanha o Power BI Desktop e lista o que foi lido.
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate_tmdl.ps1 ["caminho\definition"]
param(
    [string]$Definition = (Join-Path $PSScriptRoot "..\powerbi\BI Comercial.SemanticModel\definition"),
    [string]$PowerBIBin = "C:\Program Files\Microsoft Power BI Desktop\bin"
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -Path (Join-Path $PowerBIBin "Microsoft.PowerBI.Tabular.dll")
$db = [Microsoft.AnalysisServices.Tabular.TmdlSerializer]::DeserializeDatabaseFromFolder((Resolve-Path $Definition).Path)
$model = $db.Model
$result = [ordered]@{
    compatibilityLevel = $db.CompatibilityLevel
    culture            = $model.Culture
    tables             = @($model.Tables | ForEach-Object {
        [ordered]@{
            name       = $_.Name
            columns    = $_.Columns.Count
            measures   = $_.Measures.Count
            partitions = $_.Partitions.Count
            dataCategory = $_.DataCategory
        }
    })
    relationships      = $model.Relationships.Count
    expressions        = @($model.Expressions | ForEach-Object { $_.Name })
    measuresWithFormat = @($model.Tables | ForEach-Object { $_.Measures } | Where-Object { $_.FormatString }).Count
    measures           = @($model.Tables | ForEach-Object { $_.Measures } | ForEach-Object {
        [ordered]@{ name = $_.Name; folder = $_.DisplayFolder; format = $_.FormatString; hidden = $_.IsHidden }
    })
}
$result | ConvertTo-Json -Depth 5
