param(
    [Parameter(Mandatory)][string]$Ticker,
    [Parameter(Mandatory)][string]$Start,
    [Parameter(Mandatory)][string]$End,
    [Parameter(Mandatory)][string]$RunName,
    [string]$ModelId,
    [string]$Python = 'D:/still/anaconda3/python.exe'
)
$ErrorActionPreference = 'Stop'
if ($RunName -notmatch '^[A-Za-z0-9_-]+$') { throw 'Use a simple run name.' }
$batch = $PSScriptRoot
$repo = (Resolve-Path (Join-Path $batch '../..')).Path
$log = Join-Path $batch "$RunName.log"
$out = Join-Path $batch $RunName
if ((Test-Path -LiteralPath $log) -or (Test-Path -LiteralPath $out)) { throw 'Use a new run name.' }
$names = 'CA_EVIDENCE_MODEL_ENDPOINT','CA_EVIDENCE_MODEL_ID','CA_EVIDENCE_MODEL_API_KEY','CA_EVIDENCE_MODEL_PROFILE','CA_EVIDENCE_MODEL_USAGE_DB','CA_EVIDENCE_MODEL_PRICES','CA_EVIDENCE_MODEL_TRANSPORT','PYTHONDONTWRITEBYTECODE','PYTHONIOENCODING'
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
Push-Location $repo
try {
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    $modelArgs = @('--model','off','--web-search','off')
    if ($ModelId) {
        $secret = Read-Host 'Authorized OpenAI API key (hidden, process only)' -AsSecureString
        if ($secret.Length -eq 0) { throw 'An authorized provider credential is required.' }
        $env:CA_EVIDENCE_MODEL_ENDPOINT = 'https://api.openai.com/v1/chat/completions'
        $env:CA_EVIDENCE_MODEL_ID = $ModelId
        $env:CA_EVIDENCE_MODEL_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
        $secret.Dispose()
        $env:CA_EVIDENCE_MODEL_PROFILE = 'completion_tokens'
        $env:CA_EVIDENCE_MODEL_TRANSPORT = 'python'
        $env:CA_EVIDENCE_MODEL_USAGE_DB = Join-Path $batch "$RunName-usage.sqlite"
        Remove-Item Env:CA_EVIDENCE_MODEL_PRICES -ErrorAction SilentlyContinue
        $modelArgs = @('--model','required','--web-search','openai','--max-model-tokens','32000','--planner-max-tokens','16000')
    }
    $launcher = Get-Content -Raw -LiteralPath (Join-Path $batch 'windows_research_launcher.py')
    $launcher | & $Python - --ticker $Ticker --start $Start --end $End --registry data/watchlists/jglo-us-46 --progress --research-policy agent --search-index gdelt --out $out @modelArgs *> $log
    if ($LASTEXITCODE -ne 0) { throw "FinAI exited with $LASTEXITCODE. See $log." }
    Get-Content -LiteralPath $log -Tail 2
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
    Pop-Location
}
