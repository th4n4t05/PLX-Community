# Publication HTTPS / HTTPS deployment

PLX is private and does not provide a public catalogue or anonymous access. Use a valid TLS certificate and a trusted reverse proxy on the same host as the loopback backend. The preview installer supports a single DNS hostname on standard HTTPS port 443. Do not publish the backend port or accept arbitrary forwarded headers. No personal infrastructure is assumed.

## Example: Caddy on the Linux host

Replace `plx.example.org` with your own DNS hostname, and the port with the port selected in the installer. Configure public DNS and the certificate prerequisites first. If using another proxy or a tunnel, apply the same trust boundary and overwrite, rather than preserve, client-supplied forwarding headers. Keep TLS certificate verification enabled.

```caddyfile
plx.example.org {
    reverse_proxy 127.0.0.1:8766 {
        header_up Host {host}
        header_up X-Forwarded-Proto https
    }
}
```

Only the HTTPS proxy should access the backend. A proxy container cannot reach the host loopback address without a separately designed trusted network. Avoid shared Docker ingress networks. Add rate limiting on login and TOTP routes at the edge where available; do not cache authenticated pages, APKs, icons or API responses. Keep secret values out of the URL and logs. A Cloudflare Tunnel on the host is optional, not a requirement; apply an authenticated no-cache policy and ensure the origin sees the configured Host and HTTPS header. Test direct access to the backend is impossible from an external network.

FR : l'installateur doit être configuré en mode `https` avec le domaine exact. Les cookies sont alors sécurisés, CSRF conserve ses contrôles et les en-têtes HTTPS sont vérifiés par Django. Ne jamais exposer directement le port loopback. Valider le certificat, les redirections HTTP vers HTTPS et l'absence d'accès anonyme depuis l'extérieur. Les instructions Android imposent HTTPS avec un certificat reconnu. Une URL Plex HTTP interne n'est acceptable que sur un réseau de confiance ; le jeton serait sinon visible sur le trajet.

EN: use the same hostname in the installer and proxy. Verify redirect, TLS, secure cookies, non-cached private responses and anonymous access rejection. Never use an untrusted proxy or disable TLS verification. Internal HTTP to Plex should only be used on a trusted network.

## Anonymous audit / Audit anonyme

From a network that can reach the public site, run `python3 server/scripts/audit_public.py plx.example.org` with the actual domain. The script checks redirects, TLS (normal certificate validation), cookie flags, no-cache headers, 38 private Web routes and 12 API routes without credentials. It does not test actual public reachability of the internal port, edge rate limiting, authenticated workflows or penetration resistance.

The audit uses read-only GET requests to the explicitly supplied test host; it requires a private no-store policy and a positive, unambiguous HSTS max-age. It must not be used as evidence that write routes or authenticated access have been independently audited.
