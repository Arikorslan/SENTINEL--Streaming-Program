# Backend deployment templates

These are reviewed examples, not an automatic public deployment. Customize paths, service account, network/origin policy, storage, retention and TLS for the installation.

- `Caddyfile.example`: HTTPS private-CA proxy. Only POST `/api/agent/frame` gets a 524288-byte body allowance; other routes retain 16384 bytes. Install/trust the public CA certificate on clients, never share its signing key. Add appropriate network access controls and request time/connection limits.
- `sentinel.service`: single-process Linux backend service.
- `sentinel.env.example`: environment reference; secrets should not be committed.
- `Dockerfile`: backend container build. Persistent data and hardware mappings require deliberate host configuration.

The standalone client startup service is separately documented in `agent/services/`. It is not the backend service. Agent outbound TLS targets the reverse proxy's public/private listener, not necessarily internal port 8000. For an IP address, the certificate must include that IP in its SAN.

Use a VPN rather than exposing the backend directly to the Internet. Configure exactly the browser origins you use. Device uploads have no browser Origin header but require their own bearer token and client header. Run one backend process per data directory; do not set Uvicorn workers >1 without redesigning shared capture/lock state.

See [deployment guide](../docs/guides/DEPLOYMENT.md) and [agent instructions](../agent/README.md).
