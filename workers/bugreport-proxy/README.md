# Bug-Report Proxy (Cloudflare Worker)

Server-side proxy for one-click GitHub issue submission from `sendspin-bt-bridge`.
Keeps the GitHub App private key strictly on Cloudflare (never in Docker images),
enforces real server-side IP/global rate limits, and exposes a create-only
`POST /v1/issues` endpoint with fixed labels.

## Deploy & Rotate Key

1. In GitHub (`Settings -> Developer settings -> GitHub Apps -> sendspin-bug-reporter`),
   generate a **new** private key PEM file (PKCS#1 from GitHub).
2. Convert the GitHub PKCS#1 PEM to PKCS#8 (required by Web Crypto `crypto.subtle`):
   ```bash
   openssl pkcs8 -topk8 -inform PEM -outform PEM -nocrypt \
     -in sendspin-bug-reporter.private-key.pem \
     -out sendspin-bug-reporter.pkcs8.pem
   ```
3. Deploy the worker and upload the secret:
   ```bash
   cd workers/bugreport-proxy
   npx wrangler login
   npx wrangler deploy
   npx wrangler secret put GITHUB_APP_PRIVATE_KEY < sendspin-bug-reporter.pkcs8.pem
   ```
4. Verify with a test request to `https://<worker>.<subdomain>.workers.dev/health`.
5. **Revoke/delete the old exposed private key** on GitHub App `3219015` and delete
   the `BUGREPORTER_PRIVATE_KEY` secret from GitHub Actions.
