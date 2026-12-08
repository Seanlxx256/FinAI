param([string]$Python = 'D:/still/anaconda3/python.exe', [string]$ModelId = 'gpt-6.1-sol')
$ErrorActionPreference = 'Stop'
$batch = $PSScriptRoot
$repo = (Resolve-Path (Join-Path $batch '../..')).Path
do {
    $secret = Read-Host 'Paste the complete OpenAI API secret key for the dividend audit (hidden)' -AsSecureString
    $key = [System.Net.NetworkCredential]::new('', $secret).Password.Trim().Trim('"').Trim("'")
    $secret.Dispose()
    if ($key -notmatch '^sk-[A-Za-z0-9_-]{20,}$') { Write-Host 'Paste the full secret key.' -ForegroundColor Yellow }
} while ($key -notmatch '^sk-[A-Za-z0-9_-]{20,}$')
$env:CA_EVIDENCE_MODEL_API_KEY = $key
Remove-Variable key
$env:CA_EVIDENCE_MODEL_ENDPOINT = 'https://api.openai.com/v1/chat/completions'
$env:CA_EVIDENCE_MODEL_ID = $ModelId
$env:CA_EVIDENCE_MODEL_PROFILE = 'completion_tokens'
$env:CA_EVIDENCE_MODEL_TRANSPORT = 'python'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
Remove-Item Env:CA_EVIDENCE_MODEL_PRICES -ErrorAction SilentlyContinue
Push-Location $repo
try {
    $env:CA_EVIDENCE_MODEL_USAGE_DB = Join-Path $batch 'preflight-usage.sqlite'
    & $Python -c "import json; from d2d.ai.config import configure; client,status=configure(); print(json.dumps(status)); raise SystemExit(0 if client else 1)" *> (Join-Path $batch 'model-config.log')
    if ($LASTEXITCODE -ne 0) { throw 'FinAI rejected the configuration. See model-config.log.' }
    & $Python (Join-Path $batch 'run_full_audit.py') --run 2>&1 | Tee-Object -FilePath (Join-Path $batch 'batch.log')
    if ($LASTEXITCODE -ne 0) { throw 'Batch runner failed.' }
} finally {
    Remove-Item Env:CA_EVIDENCE_MODEL_API_KEY -ErrorAction SilentlyContinue
    Pop-Location
}
