# Optional Cloudflare Tunnel

Create a remotely managed Cloudflare Tunnel and set its token as `TUNNEL_TOKEN` in your local `infra/.env`. Configure the intended service and hostname in Cloudflare, including the appropriate access policy before publishing it. For a dashboard hostname, allow that hostname in the Vite dev server configuration.

From the repository root, start the optional connector with:

```sh
docker compose --env-file infra/.env -f infra/docker-compose.yml --profile tunnel up -d cloudflared
```

The connector has a 128 MiB limit. For locally managed deployments, `infra/cloudflared/config.example.yml` illustrates ingress configuration.
