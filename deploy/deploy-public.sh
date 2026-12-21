#!/usr/bin/env bash
# First install or guarded update of the Complaint Triage Workbench on the VPS.
set -Eeuo pipefail
umask 077

REPO="${TRIAGE_DEPLOY_REPO:-$HOME/complaint-triage-workbench}"
ENV_FILE="/home/marko/.config/complaint-triage/demo.env"
EXPECTED="${2:-}"

if [[ "${1:-}" != "--apply" || $# -gt 2 || ( $# -eq 2 && ! "$EXPECTED" =~ ^[0-9a-f]{40}$ ) ]]; then
  echo "Usage: bash deploy/deploy-public.sh --apply [full-40-character-commit]" >&2
  exit 2
fi

stage="preflight"
trap 'rc=$?; echo "FAILED during $stage (exit $rc). Inspect the checkout and container before retrying; no automatic rollback was performed." >&2; exit "$rc"' ERR

for tool in git sudo docker curl python3; do command -v "$tool" >/dev/null; done
cd "$REPO"
test -r "$ENV_FILE"
test "$(git branch --show-current)" = main
if [[ -n "$(git status --porcelain --untracked-files=all)" ]]; then
  echo "Checkout has tracked or untracked changes; stop and inspect before deployment." >&2
  exit 1
fi
sudo docker info >/dev/null

python3 - "$ENV_FILE" <<'PY'
import sys
values = {}
for line in open(sys.argv[1], encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
required = ("OPENROUTER_GLM_API_KEY", "TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY", "TURNSTILE_EXPECTED_HOSTNAME", "QUOTA_HMAC_KEY")
missing = [key for key in required if not values.get(key)]
if missing:
    print("Missing required settings: " + ", ".join(missing), file=sys.stderr)
    raise SystemExit(1)
if len(values["QUOTA_HMAC_KEY"]) < 32:
    print("QUOTA_HMAC_KEY must contain at least 32 characters.", file=sys.stderr)
    raise SystemExit(1)
PY

compose=(sudo docker compose --env-file "$ENV_FILE" -p complaint-triage -f compose.deploy.yaml)
stage="fetch and validation"
git fetch origin main
old="$(git rev-parse HEAD)"
target="$(git rev-parse FETCH_HEAD)"
if [[ -n "$EXPECTED" && "$target" != "$EXPECTED" ]]; then
  echo "Fetched commit differs from the requested commit; stop." >&2
  exit 1
fi
git merge-base --is-ancestor "$old" "$target" || { echo "Branch is not a fast-forward; stop." >&2; exit 1; }
echo "Current: $old"
echo "Target:  $target"
if [[ "$old" == "$target" ]]; then
  echo "Checkout already at target. Continuing to reconcile and verify the service."
fi

if sudo docker inspect complaint-triage >/dev/null 2>&1; then
  old_image="$(sudo docker inspect --format '{{.Image}}' complaint-triage)"
  sudo docker tag "$old_image" "complaint-triage:rollback-$old"
  echo "Preserved running image as complaint-triage:rollback-$old"
fi

stage="checkout and image build"
if [[ "$old" != "$target" ]]; then git merge --ff-only "$target"; fi
"${compose[@]}" build

stage="container start"
"${compose[@]}" up -d --no-deps complaint-triage

stage="service checks"
ready=0
for _ in {1..30}; do
  if curl -fsS --max-time 3 -o /dev/null http://127.0.0.1:8501/_stcore/health; then ready=1; break; fi
  sleep 2
done
[[ "$ready" == 1 ]]
state="$(sudo docker inspect --format '{{.State.Status}} {{.HostConfig.RestartPolicy.Name}}' complaint-triage)"
echo "complaint-triage: $state"
[[ "$state" == "running unless-stopped" ]]
echo "Local health check passed for $target. Verify the public hostname and browser flow manually."
echo "Quota data is stored in the Compose volume complaint-triage_quota; do not remove it during ordinary updates."
