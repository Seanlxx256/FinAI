param([string]$Python = 'D:/still/anaconda3/python.exe', [string]$ModelId = 'gpt-6.1-sol')
$ErrorActionPreference = 'Stop'
$batch = $PSScriptRoot
$repo = (Resolve-Path (Join-Path $batch '../..')).Path
$cases = @(
    @{ Id='abbv-ann'; Ticker='ABBV'; Start='2026-09-10'; End='2026-09-10' },
    @{ Id='aph-ann'; Ticker='APH'; Start='2026-08-06'; End='2026-08-06' },
    @{ Id='intc-ann'; Ticker='INTC'; Start='2024-08-01'; End='2024-08-01' },
    @{ Id='low-ann'; Ticker='LOW'; Start='2026-08-28'; End='2026-08-28' },
    @{ Id='wdc-ann'; Ticker='WDC'; Start='2026-10-22'; End='2026-10-22' },
    @{ Id='dis-ann'; Ticker='DIS'; Start='2026-11-17'; End='2026-11-17' },
    @{ Id='low-pay'; Ticker='LOW'; Start='2026-07-08'; End='2026-11-04'; PayDate='2026-11-04' }
)
$cases | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $batch 'tasks.json') -Encoding utf8
$launcher = Get-Content -Raw -LiteralPath (Join-Path $batch 'windows_research_launcher.py')
do {
    $secret = Read-Host 'Paste the complete OpenAI API secret key, then press Enter (hidden)' -AsSecureString
    $key = [System.Net.NetworkCredential]::new('', $secret).Password.Trim().Trim('"').Trim("'")
    $secret.Dispose()
    if ($key -notmatch '^sk-[A-Za-z0-9_-]{20,}$') {
        Write-Host 'The input did not look like a complete OpenAI API secret key. Paste the full key from the creation dialog.' -ForegroundColor Yellow
    }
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
$providerStopped = $null
Push-Location $repo
try {
    $env:CA_EVIDENCE_MODEL_USAGE_DB = Join-Path $batch 'preflight-usage.sqlite'
    & $Python -c "import json; from d2d.ai.config import configure; client, status = configure(); print(json.dumps(status)); raise SystemExit(0 if client else 1)" *> (Join-Path $batch 'model-config.log')
    if ($LASTEXITCODE -ne 0) {
        Get-Content -LiteralPath (Join-Path $batch 'model-config.log')
        throw 'FinAI rejected the local model configuration. See model-config.log.'
    }
    foreach ($case in $cases) {
        $out = Join-Path $batch $case.Id
        $log = "$out.log"
        $env:CA_EVIDENCE_MODEL_USAGE_DB = "$out-usage.sqlite"
        $argsModel = @('--model','required','--web-search','openai','--max-model-tokens','32000','--planner-max-tokens','16000')
        if ($providerStopped) { $argsModel = @('--model','off','--web-search','off') }
        "Running $($case.Id) | GPT blocking reason: $providerStopped"
        $launcher | & $Python - --ticker $case.Ticker --start $case.Start --end $case.End --registry data/watchlists/jglo-us-46 --progress --research-policy agent --search-index gdelt --out $out @argsModel *> $log
        $exitCode = $LASTEXITCODE
        $metadata = Select-String -LiteralPath $log -Pattern '^OPENAI_ERROR_METADATA ' | Select-Object -Last 1
        if ($metadata -and $metadata.Line -match 'insufficient_quota|billing_hard_limit_reached|invalid_api_key|model_not_found') { $providerStopped = $metadata.Line }
        [pscustomobject]@{ task=$case.Id; end_utc=[DateTime]::UtcNow.ToString('o'); exit_code=$exitCode; provider_block=$providerStopped } |
            ConvertTo-Json -Compress | Add-Content -LiteralPath (Join-Path $batch 'progress.jsonl') -Encoding utf8
        Get-Content -LiteralPath $log -Tail 1
    }
} finally {
    Remove-Item Env:CA_EVIDENCE_MODEL_API_KEY -ErrorAction SilentlyContinue
    Pop-Location
}
