#requires -Version 7.0
# SPDX-License-Identifier: AGPL-3.0-or-later
[CmdletBinding(DefaultParameterSetName = 'Launch')]
param(
    [ValidateRange(1024, 65535)] [int] $Port = 8898,
    [ValidatePattern('^[a-zA-Z0-9._:/@-]+$')] [string] $CmsImage = 'cms-local:f9aa7d45',
    [Parameter(ParameterSetName = 'Smoke')] [switch] $Smoke,
    [Parameter(ParameterSetName = 'Restart')] [switch] $Restart,
    [Parameter(ParameterSetName = 'Stop')] [switch] $Stop
)
$ErrorActionPreference = 'Stop'
$project = "magicp-preview-$Port"
if ($Smoke) {
    # Disposable checks never share the interactive demo's database.
    $project += '-smoke-' + [guid]::NewGuid().ToString('N').Substring(0, 10)
}
$compose = @('compose', '-f', (Join-Path $PSScriptRoot 'compose.yaml'), '-p', $project)
$url = "http://127.0.0.1:$Port"
$oldPort = $env:MAGICP_PORT
$oldImage = $env:MAGICP_CMS_IMAGE
try {
    $env:MAGICP_PORT = $Port
    $env:MAGICP_CMS_IMAGE = $CmsImage
    if ($Stop) {
        docker @compose stop
        if ($LASTEXITCODE) { throw 'Arresto della demo non riuscito.' }
        return
    }
    if ($Restart) {
        docker @compose restart web
    } else {
        docker @compose up -d --build --wait --wait-timeout 120
    }
    if ($LASTEXITCODE) {
        docker @compose logs --tail 20 web
        throw 'Avvio fallito. Controlla la porta e il nome della base CMS.'
    }
    # Compose restart returns before the CWS is ready. PowerShell's built-in
    # retry only covers status codes, not a connection closed during startup.
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            $catalog = Invoke-RestMethod "$url/magicp/portal/catalog" -TimeoutSec 5
            break
        } catch {
            if ($attempt -eq 29) {
                docker @compose logs --tail 20 web
                throw
            }
            Start-Sleep -Seconds 1
        }
    }
    if ($Smoke) {
        $training = Invoke-RestMethod "$url/magicp/portal/training"
        $archive = Invoke-RestMethod "$url/magicp/portal/standings/2"
        $competitions = Invoke-RestMethod "$url/magicp/portal/competitions"
        $trainingLeader = $training.ranking[0]
        $profile = Invoke-RestMethod "$url/magicp/portal/profile/$($trainingLeader.username)"
        $entrant = $competitions.rows | Where-Object username -CEQ $trainingLeader.username
        if ($catalog.contests.Count -ne 6 -or $training.problems.Count -ne 12 -or
            $competitions.count -ne 42 -or $competitions.tasks.Count -ne 0 -or
            $entrant.scores.Count -ne 0 -or $entrant.events -ne 4 -or
            $entrant.tier -ne $trainingLeader.tier -or $entrant.total -ne $trainingLeader.contestPoints -or
            $archive.rows.Count -ne 42 -or $training.ranking.Count -ne 42 -or
            $training.participantCount -ne 42 -or $profile.training.participants -ne 42 -or
            $profile.training.points -ne $trainingLeader.points -or $profile.history.Count -ne 4 -or
            $profile.competitions.points -ne $entrant.total) {
            throw 'Dati demo incompleti.'
        }
        Write-Host 'Verifica HTTP completata per gare, training, classifiche e profili.'
    } else {
        Write-Host "Demo MagiCP attiva su $url/ con dati fittizi, senza worker di valutazione."
    }
} finally {
    if ($Smoke) {
        docker @compose down --volumes --rmi local
    }
    $env:MAGICP_PORT = $oldPort
    $env:MAGICP_CMS_IMAGE = $oldImage
}
