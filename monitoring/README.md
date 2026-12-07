# Monitoring stack and Alertmanager delivery secrets

Alertmanager does **not** expand environment variables inside its configuration
file. `monitoring/alertmanager.yml` therefore reads its credentials from the
gitignored `monitoring/runtime-secrets/` directory (mounted at `/run/secrets`)
through the native `*_file` options:

| Runtime file                                      | Alertmanager option      | Content                          |
| --------------------- | ------------------------ | -------------------------------- |
| `monitoring/runtime-secrets/slack_webhook_url` | `slack_api_url_file` | Full Slack incoming-webhook URL |
| `monitoring/runtime-secrets/smtp_password` | `smtp_auth_password_file` | SMTP password |

## Operational rules

- `scripts/deploy_monitoring.sh` creates empty runtime files when credentials
  are unset, so Alertmanager can start and validate its configuration. Delivery
  to an unconfigured receiver is unavailable and is reported by Alertmanager.
- `scripts/deploy_monitoring.sh` materialises the real values from
  `SLACK_WEBHOOK_URL` / `SMTP_PASSWORD` into the gitignored runtime directory
  before starting the stack.
- **Never** commit a populated secret. `monitoring/runtime-secrets/` is
  gitignored; `scripts/check_sensitive_files.py` and gitleaks also run in CI.
- To configure manually, create the files with mode `0600`:

  ```bash
  mkdir -p monitoring/runtime-secrets
  printf '%s' "$SLACK_WEBHOOK_URL" > monitoring/runtime-secrets/slack_webhook_url
  printf '%s' "$SMTP_PASSWORD"     > monitoring/runtime-secrets/smtp_password
  chmod 600 monitoring/runtime-secrets/slack_webhook_url monitoring/runtime-secrets/smtp_password
  ```

- The `smtp_smarthost` / `smtp_from` / channel names in
  `monitoring/alertmanager.yml` are plain configuration values and must be
  edited to match the real deployment.
