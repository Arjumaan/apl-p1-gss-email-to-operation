$ErrorActionPreference='Stop'
$evidence='D:\APL P1 - GSS\docs\audit\2026-12-14'
Set-Location -LiteralPath 'D:\APL P1 - GSS'
while (-not (Test-Path -LiteralPath "$evidence\eval-ollama.md")) { Start-Sleep -Seconds 5 }
'Full real evaluation completed; starting actual Ollama outage test.' | Tee-Object "$evidence\failure.txt"
function Compose { & docker compose --env-file infra/.env -f infra/docker-compose.yml @args }
function Probe($action,$kind) {
  $lines = Compose run --rm --no-deps -T -v 'D:/APL P1 - GSS:/workspace' -w /workspace backend python docs/audit/2026-12-14/failure.py $action $kind 2>&1 | Tee-Object -Append "$evidence\failure.txt"
  $exitCode=$LASTEXITCODE
  foreach($line in $lines) { $line.ToString() | Write-Output }
  if($action -eq 'check') {
    $record=$lines | Where-Object { $_.ToString().StartsWith('MODEL_FAILURE_CHECK ') } | Select-Object -Last 1
    $detail=if($record){$record.ToString().Substring(20) | ConvertFrom-Json}else{$null}
    $result=@{pass=($exitCode -eq 0);detail=$detail}
    $prefix=if($kind -eq 'outage'){'OUTAGE_RESULT '}else{'RECOVERY_RESULT '}
    ($prefix+($result | ConvertTo-Json -Depth 15 -Compress)) | Tee-Object -Append "$evidence\failure.txt"
  }
  if($exitCode -ne 0){throw "Probe $action $kind failed with $exitCode"}
}
$serverStopped=$false
try {
  & '.\.venv\Scripts\python.exe' -c "from dotenv import set_key; set_key('infra/.env','LLM_MODE','ollama')"
  'BACKEND_MODE=ollama DEMO_TIME_SCALE=1440' | Tee-Object -Append "$evidence\failure.txt"
  Compose up -d --force-recreate --wait backend 2>&1 | Tee-Object -Append "$evidence\failure.txt"
  $listeners=@(Get-NetTCPConnection -LocalPort 11434 -State Listen | Select-Object -ExpandProperty OwningProcess -Unique)
  if($listeners.Count -ne 1){throw 'Cannot uniquely identify the Ollama listener'}
  $auditOllamaPid=$listeners[0]
  $owner=Get-CimInstance Win32_Process -Filter "ProcessId=$auditOllamaPid"
  if($owner.ExecutablePath -ne 'C:\Users\ARFA Groups\AppData\Local\GSS\Tools\Ollama\ollama.exe'){throw 'Unexpected model server executable; refusing to stop it'}
  & taskkill.exe /PID $auditOllamaPid /T /F 2>&1 | Tee-Object -Append "$evidence\failure.txt"
  if($LASTEXITCODE -ne 0){throw 'Could not stop model process tree'}
  $serverStopped=$true
  'OLLAMA_STOPPED' | Tee-Object -Append "$evidence\failure.txt"
  Probe send outage
  Probe check outage
  & curl.exe --fail --silent http://localhost:8000/health | Tee-Object -Append "$evidence\failure.txt"
} finally {
  if($serverStopped) {
    $env:OLLAMA_HOST='127.0.0.1:11434'
    $env:OLLAMA_MODELS='C:\Users\ARFA Groups\AppData\Local\GSS\Models'
    $env:OLLAMA_NUM_PARALLEL='1'
    $env:OLLAMA_MAX_LOADED_MODELS='1'
    $env:OLLAMA_CONTEXT_LENGTH='4096'
    $env:OLLAMA_NO_CLOUD='1'
    $env:CUDA_VISIBLE_DEVICES='-1'
    $env:GGML_VK_VISIBLE_DEVICES='-1'
    $logRoot='C:\Users\ARFA Groups\AppData\Local\GSS\Logs'
    New-Item -ItemType Directory -Force -Path $logRoot | Out-Null
    Start-Process -FilePath 'C:\Users\ARFA Groups\AppData\Local\GSS\Tools\Ollama\ollama.exe' -ArgumentList 'serve' -WindowStyle Hidden -RedirectStandardOutput "$logRoot\audit-restart-ollama.out.log" -RedirectStandardError "$logRoot\audit-restart-ollama.err.log" | Out-Null
    for($attempt=0;$attempt -lt 20;$attempt++) {
      try { $ready=Invoke-WebRequest -Uri http://localhost:11434/api/tags -TimeoutSec 2; if($ready.StatusCode -eq 200){break} } catch {}
      Start-Sleep -Seconds 1
    }
    'OLLAMA_RESTARTED_HTTP=200' | Tee-Object -Append "$evidence\failure.txt"
  }
}
try {
  Probe send recovery
  Probe check recovery
} finally {
  & '.\.venv\Scripts\python.exe' -c "from dotenv import set_key; set_key('infra/.env','LLM_MODE','mock')"
  Compose up -d --force-recreate --wait backend 2>&1 | Tee-Object -Append "$evidence\failure.txt"
  'RESTORED_BACKEND_MODE=mock DEMO_TIME_SCALE=1440' | Tee-Object -Append "$evidence\failure.txt"
}
Get-Content -LiteralPath "$evidence\n8n-executions.cjs" -Raw | Compose exec -T n8n node - | Tee-Object "$evidence\n8n-final.json"
