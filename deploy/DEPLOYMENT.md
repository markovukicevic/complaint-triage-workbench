# Public demo deployment handoff

Status: deployment files and server-side limits are prepared. The app has not been deployed. The first deployment is a manual VPS operation by the project owner.

## Layout

- One Docker container runs Streamlit on port 8501. Compose publishes it only on `127.0.0.1:8501`.
- The existing host Caddy service should proxy `triage.markovu.com` to that loopback port. WebSocket forwarding is handled by Caddy's `reverse_proxy`.
- Cloudflare should proxy the hostname with the same origin-protection policy used for the existing CRO SIP host. Direct requests to the VPS origin must not be able to forge `CF-Connecting-IP`; verify this before enabling public analysis.
- SQLite stores only keyed hashes of client IPs, request timestamps, and temporary concurrency leases. Complaint text and model outputs are not written there. Keep the named `complaint-triage_quota` volume across ordinary updates.

Example Caddy site block (merge into the existing Caddy configuration and preserve the CRO SIP origin-authentication settings):

```caddyfile
triage.markovu.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8501
}
```

Do not reload Caddy until the Cloudflare origin policy for this hostname is set up and `caddy validate` succeeds. Test that the public hostname works through Cloudflare and that direct origin access is rejected. This deployment package does not configure DNS, Caddy, the VPS firewall, or Cloudflare.

## Required secrets

Create `/home/marko/.config/complaint-triage/demo.env` on the VPS with mode `0600`. Do not put this file in Git or pass secret values as command-line arguments.

```dotenv
OPENROUTER_GLM_API_KEY=...
EVIDENCE_MODE=span
TURNSTILE_SITE_KEY=...
TURNSTILE_SECRET_KEY=...
TURNSTILE_EXPECTED_HOSTNAME=triage.markovu.com
QUOTA_HMAC_KEY=...
```

Create a Cloudflare Turnstile widget restricted to `triage.markovu.com`. The app requests the `triage` action and verifies the token server-side, including hostname and action. Generate a separate high-entropy `QUOTA_HMAC_KEY` (at least 32 characters). The API key remains server-side.

## Enforced analysis limits

When Compose sets `PUBLIC_ABUSE_CONTROLS=1`, the app requires a successful one-use Turnstile verification and enforces these limits before contacting OpenRouter:

- 12,000 complaint characters (also enforced by the input field).
- Three analyses per IP address per 10 minutes and 20 per IP address per UTC day.
- 100 analyses globally per UTC day.
- Two active analyses globally.

The quota is shared by containers using the same volume, but this design is for one VPS and one app instance. IP limits depend on Cloudflare setting a truthful `CF-Connecting-IP` header and on the origin being inaccessible except through the protected proxy. People behind one shared IP share the same per-IP quota, and IP-based limits can be evaded by changing addresses. The quota counts analyses, not dollars; an analysis can make a classification call, one repair retry, and a separate evidence call. Set an OpenRouter account spending limit and alert as a second independent cap. The app does not have a dollar-denominated circuit breaker.

## First VPS setup

1. Prepare and review a clean source release locally. The deployment script refuses tracked or untracked changes in the VPS checkout.
2. Clone the GitHub repository to `/home/marko/complaint-triage-workbench` using the user's existing Git setup.
3. Create the private environment file above and configure DNS, Cloudflare origin protection, and the Caddy site block. Validate the Caddy configuration before reloading it.
4. On the VPS, run:

   ```bash
   cd /home/marko/complaint-triage-workbench
   bash deploy/deploy-public.sh --apply
   ```

   To deploy a specific release, provide its full 40-character commit hash. The helper fetches `origin/main`, requires a clean `main` checkout and fast-forward history, builds the image, starts the service, and checks its local health endpoint and restart policy. It preserves the previous image tag before an update. It does not configure the public proxy and does not roll back automatically.

5. Open `https://triage.markovu.com`, verify the fictional example without making a model request, then complete Turnstile and make one live test only after checking the provider spending limit. Confirm analysis, evidence fallback, download, and the app's privacy text in a browser.

If the helper fails, inspect the current container image and `complaint-triage:rollback-<old-commit>` before retrying. For a container-only rollback, set `OLD_COMMIT` to the full old commit hash printed by the helper:

```bash
OLD_COMMIT=replace-with-full-old-commit-hash
sudo docker tag "complaint-triage:rollback-${OLD_COMMIT}" complaint-triage:local
sudo docker compose --env-file /home/marko/.config/complaint-triage/demo.env -p complaint-triage -f compose.deploy.yaml up -d --no-deps complaint-triage
```

Run those commands from `/home/marko/complaint-triage-workbench`. Do not reset the checkout or remove the quota volume as a first recovery step. A health check does not verify the browser flow, Turnstile dashboard configuration, origin restrictions, model behavior, cost settings, or VPS reboot recovery.
