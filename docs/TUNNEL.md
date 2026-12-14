# Protected Ollama tunnel for GSS

Use a **named Cloudflare Tunnel plus Cloudflare Access** for
`llm.arfentra.com`. Run cloudflared natively on the same machine as Ollama.
The backend connects over HTTPS; the connector reaches the local loopback API.

**Ollama stays bound to 127.0.0.1:11434. Never bind it to 0.0.0.0 to fix
container connectivity. Never use a quick trycloudflare tunnel with real data.
Only synthetic emails may pass through this tunnel.** The health probe sends a
fixed synthetic instruction, not email content. Access protection does not
change the synthetic-data-only rule.

## 1. Install and check the origin

Install Ollama from its [official Windows distribution](https://docs.ollama.com/windows)
or the appropriate official package for the model host. Install cloudflared:

```powershell
winget install --id Cloudflare.cloudflared --exact
cloudflared --version
```

macOS: `brew install cloudflared`. Debian/Ubuntu:

```sh
sudo mkdir -p --mode=0755 /usr/share/keyrings
curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null
echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main" | sudo tee /etc/apt/sources.list.d/cloudflared.list
sudo apt-get update
sudo apt-get install cloudflared
```

See [Cloudflare downloads](https://developers.cloudflare.com/tunnel/downloads/)
for other platforms and current supported releases.

From the repository root, create the health-check Python environment.
PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "pydantic>=2,<3" "python-dotenv>=1,<2"
```

POSIX shell:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'pydantic>=2,<3' 'python-dotenv>=1,<2'
```

The wrapper automatically uses this environment. It also accepts a PYTHON
environment variable pointing to another interpreter with these dependencies.

Set Ollama's environment before starting it. On Windows, quit an existing
Ollama instance before changing its bind address. For a foreground server:

```powershell
$env:OLLAMA_HOST = "127.0.0.1:11434"
$env:OLLAMA_NUM_PARALLEL = "1"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:OLLAMA_CONTEXT_LENGTH = "4096"
$env:OLLAMA_NO_CLOUD = "1"
$env:CUDA_VISIBLE_DEVICES = "-1"
ollama serve
```

The installed portable runtime on this workstation is under
`%LOCALAPPDATA%\GSS\Tools\Ollama\ollama.exe`, with model files under
`%LOCALAPPDATA%\GSS\Models`. Its server was started with that model directory
and CPU-only settings. It must be restarted after a reboot unless configured
for automatic startup.

Ollama's default is already loopback; keep that restriction. Verify it with
`Get-NetTCPConnection -State Listen -LocalPort 11434` on Windows or
`ss -ltnp | grep 11434` on Linux. Expect 127.0.0.1, not a public interface.
[Ollama binding and proxy documentation](https://docs.ollama.com/faq#how-can-i-expose-ollama-on-my-network).

Keep the model tag only in LLM_MODEL in the environment or local infra/.env.
Read the configured tag and download it, without putting a second default in a
script:

```powershell
$llmModel = & .\.venv\Scripts\python.exe -c "from scripts.llm_health import load_config; print(load_config()['LLM_MODEL'])"
ollama pull $llmModel
& "C:\Program Files\Git\bin\sh.exe" scripts/check_llm.sh --local --mode ollama
```

Use the full portable executable path in place of ollama if it is not on PATH.

## 2. Authenticate and create a named tunnel

The Cloudflare zone must be active in your account. Run these on the model
host, and authorize arfentra.com in the browser:

```sh
cloudflared tunnel login
cloudflared tunnel create gss-ollama
cloudflared tunnel list
```

Login saves cert.pem in the user's .cloudflared directory. Tunnel creation
saves a UUID-named credentials JSON. Keep both outside Git. The account
certificate manages tunnels; the tunnel JSON lets a connector run that tunnel.
If the CLI expires while waiting, repeat login before approving in the browser.
Do not infer that a browser success message means the local file exists.

Create a private config.yml from
[config.example.yml](../infra/cloudflared/config.example.yml), replacing the
UUID and credentials path:

```yaml
tunnel: REPLACE_WITH_TUNNEL_UUID
credentials-file: C:/Users/YOUR_USER/.cloudflared/REPLACE_WITH_TUNNEL_UUID.json
ingress:
  - hostname: llm.arfentra.com
    service: http://localhost:11434
    originRequest:
      httpHostHeader: localhost:11434
  - service: http_status:404
```

Use an absolute credentials path. On Linux this can be
/etc/cloudflared/TUNNEL_UUID.json. The httpHostHeader preserves the host value
Ollama expects. The final ingress rule rejects unmatched hostnames.
Validate before starting:

```sh
cloudflared tunnel --config /absolute/path/config.yml ingress validate
cloudflared tunnel --config /absolute/path/config.yml ingress rule https://llm.arfentra.com/api/chat
```

[Named tunnel procedure](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/),
[origin parameters](https://developers.cloudflare.com/tunnel/reference/origin-parameters/#httphostheader).

The optional Docker Compose tunnel profile is a separate remotely managed
connector. It does not consume this local YAML. Do not use a container's
localhost for this loopback-only origin; run the connector on the Ollama host.

## 3. Protect the hostname before publishing DNS

In the Cloudflare account, open **Zero Trust > Access controls**. If Cloudflare
requires plan activation, the account owner must complete it. Review the terms
and any authorization to charge for usage beyond the included allowance;
do not assume a free base plan removes every possible usage charge.

1. Open **Service credentials > Service Tokens > Create Service Token**.
   Name it **GSS Backend LLM**, choose a 720-hour (30-day) duration, and generate
   it. Save its Client ID and one-time Client Secret only in ignored local
   configuration or a secret manager.
2. Open **Applications > Add an application > Self-hosted**.
   Name it **GSS Ollama**, with the exact public hostname llm.arfentra.com and
   all paths protected.
3. Add a policy named **GSS backend only**, action **Service Auth**, with an
   **Include > Service Token** rule selecting GSS Backend LLM. Do not add an
   Everyone, Bypass, or broad Allow policy.
4. Save the application and policy. Confirm the exact hostname is protected
   before routing DNS or starting a public connector.

Service Auth is required for unattended service-token authentication.
[Cloudflare service-token instructions](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/).

Put the real values in ignored infra/.env, never in the dashboard or VITE
variables:

```dotenv
LLM_MODE=ollama
LLM_BASE_URL=https://llm.arfentra.com
CF_ACCESS_CLIENT_ID=<generated-client-id>
CF_ACCESS_CLIENT_SECRET=<generated-client-secret>
```

Keep LLM_MODEL set to the installed tag. The backend's
[HTTPClient](../backend/app/services/llm/client.py) adds
CF-Access-Client-Id and CF-Access-Client-Secret whenever CF_ACCESS_CLIENT_ID is
set. Both Ollama and OpenAI-compatible clients use this shared header code.
LLM_API_KEY, when set, is a separate optional Authorization bearer header.

Keep the running backend on its previous settings while validating the candidate.
Only after the health checks and evaluation pass, recreate it to load the new env:

```sh
docker compose --env-file infra/.env -f infra/docker-compose.yml up -d --no-deps --force-recreate backend
```

Renew/rotate the Access token before expiry, update local configuration, and
recreate the backend. Never print these headers or commit credential files.

## 4. Route DNS and run

Only after the Access application is saved:

```sh
cloudflared tunnel route dns gss-ollama llm.arfentra.com
cloudflared tunnel --config /absolute/path/config.yml run gss-ollama
```

The DNS command creates the tunnel CNAME. Check for an existing record and
resolve any conflict deliberately; do not overwrite another service's DNS.
[DNS routing and run commands](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/#5-start-routing-traffic).

Verify the public edge denies unauthenticated access, then run the credentialed
probe. Do not use curl -L or disable certificate verification:

```sh
curl -sS -o /dev/null -w '%{http_code}\n' https://llm.arfentra.com/api/tags
sh scripts/check_llm.sh --mode ollama --base-url https://llm.arfentra.com
```

Without a service token, expect denial (401/403 or an Access login redirect),
not an Ollama 200 response. A credentialed probe must return HTTP 200 with
json_valid=true and schema_valid=true. HTML, a redirect, a transport failure,
or valid JSON with the wrong schema is a failure.

## 5. Run as a service

### Linux

Use the native connector config, with credentials readable only by its service
identity. Pass the absolute path because sudo changes the home directory:

```sh
sudo cloudflared --config /etc/cloudflared/config.yml service install
sudo systemctl enable --now cloudflared
sudo systemctl status cloudflared
```

Ensure Ollama's own systemd environment keeps OLLAMA_HOST=127.0.0.1:11434 and
Ollama starts automatically.
[Cloudflare Linux service guide](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/as-a-service/linux/).

### Windows

Use an **Administrator PowerShell**, after testing the foreground connector.
If a Cloudflared service already exists for another product, stop and inspect
it rather than replacing its ImagePath.

Copy cloudflared.exe into a protected location such as
C:\Program Files\GSS\cloudflared.exe. Put the service config and tunnel JSON in
C:\ProgramData\GSS\cloudflared, and edit credentials-file to that absolute JSON
path. The service needs the scoped tunnel JSON, not the account-wide cert.pem.
Restrict these files to Administrators and SYSTEM.

```powershell
$serviceExe = "C:\Program Files\GSS\cloudflared.exe"
$serviceConfig = "C:\ProgramData\GSS\cloudflared\config.yml"
& $serviceExe service install
sc.exe config cloudflared binPath= ('"' + $serviceExe + '" --config "' + $serviceConfig + '" tunnel run') start= auto
Start-Service cloudflared
Get-Service cloudflared
```

The explicit ImagePath avoids the service looking in the wrong user profile.
Configure the Ollama host to start too; a running tunnel does not start the
model server. Administrator approval is required for service installation.
[Cloudflare Windows service guide](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/as-a-service/windows/).

## 6. Health check behavior and outputs

```sh
sh scripts/check_llm.sh --local --mode ollama
sh scripts/check_llm.sh --base-url https://llm.arfentra.com --mode ollama
```

The wrapper uses scripts/llm_health.py. It safely reads env examples, local
infra/.env (or --env-file), and then process environment overrides; it never
sources shell code. --local always probes loopback and omits Access headers.
Remote service-token requests require HTTPS, and redirects are not followed.

The fixed prompt requests only {"ok": true}, with a JSON schema. Temperature
is zero and Ollama num_ctx is 4096. Pydantic rejects incorrect values and extra
fields. Invalid JSON/schema gets one retry; HTTP/transport failures do not.
Output includes model, endpoint, total latency_ms, attempts, http_status,
json_valid and schema_valid. It never prints credential values or response
bodies. Exit codes: 0 valid, 1 failed probe, 2 configuration error.
--timeout defaults to 60 seconds per request.

The older scripts/check_llm.py remains the separate three-email classification
check; it is not the new shell health probe.

## 7. Model swap: 4B or 12B on a stronger host

Keep the same pipeline and prompts. In local infra/.env, change only the
installed model tag and endpoint as needed:

```dotenv
LLM_MODE=ollama
LLM_MODEL=<installed-4b-quantized-tag>
LLM_BASE_URL=https://llm.arfentra.com
```

For a 12B deployment, use that host's installed 12B tag instead. Keep the model
tag in LLM_MODEL; do not modify Python/prompts to select a model. Provision
enough RAM/VRAM for the quantization and 4096-token context, leaving room for
the OS. Measure with ollama ps and the health/evaluation timings.

On the stronger machine, bind Ollama to 127.0.0.1 and run its native protected
connector there. If moving the same tunnel, stop the old connector so requests
cannot be split between different model hosts. If using another protected
hostname, change LLM_BASE_URL and the associated Access credentials. For an
OpenAI-compatible server set LLM_MODE=openai_compat; the health checker accepts
that mode and uses /v1/chat/completions.

Before enabling the replacement for new tasks:

```sh
sh scripts/check_llm.sh --local --mode ollama
sh scripts/check_llm.sh --base-url https://llm.arfentra.com --mode ollama
make eval LLM_MODE=ollama
```

make eval uses a one-off container that reads the candidate env; the running
backend keeps its previous configuration until it is recreated. Review
eval_report.md and require category accuracy at least 0.85; make eval exits 1
below that threshold. Compare extraction, Needs Review share and p95 latency
as well. Only after a pass, recreate the backend using the command in section 3.
If evaluation fails, restore the previous env without enabling the replacement. The current synthetic dataset has ten samples, so
this does not establish accuracy on the eventual 100-email dataset.

## Workstation verification, 9 December 2026

The configured 3B model was installed and its loopback probe returned:

```json
{"attempts":1,"endpoint":"http://127.0.0.1:11434/api/chat","http_status":200,"json_valid":true,"latency_ms":7800,"mode":"ollama","schema_valid":true}
```

The model name is reported at runtime from LLM_MODEL. The private named-tunnel
configuration passed cloudflared ingress validation. The tunnel hostname has
not been published yet: the account requires Zero Trust plan activation before
an Access application can be created. Tunnel generation output cannot honestly
be reported as a success until that protection and the remote probe pass.
