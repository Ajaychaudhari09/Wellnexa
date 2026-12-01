# Hosting Cost Analysis (Render Docker Hosting)

Grounded in [Render Pricing](https://render.com/pricing) and [Render Docker Hosting](https://render.com/hosting/docker):

| Tier | Monthly Cost | Capabilities | Known Restrictions |
| --- | --- | --- | --- |
| **Render Free** | **$0/mo** | 750 free hours/month, managed HTTPS/TLS, Docker build | Spins down after 15 min idle; ephemeral disk (resets on redeploy); no persistent disk or separate background workers |
| **Render Starter + 1 GB Disk** | **From $7/mo** (+ disk) | Always-on web service (no spin-down), persistent SSD disk mounted at `/var/lib/wellnexa` | Single-instance SQLite concurrency; separate workers/Postgres billed additionally if added later |

For an academic demonstration with synthetic data, **Render Free ($0/mo)** works out of the box via `render.yaml`. For persistent user records across redeploys, upgrade to a **paid Starter web service ($7/mo+)** and uncomment the `disk` block in `render.yaml`.
