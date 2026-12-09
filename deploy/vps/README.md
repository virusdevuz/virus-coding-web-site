# VPS deployment reference

This directory is a **sanitized reference copy** of the deployment files that run
`https://coding.virusdev.uz` and `https://runner.virusdev.uz`.

Compose project name: `virus-coding`. Project path:
`/home/ubuntu/projects/virus-coding-web-site`. Django runs in the `web`,
`worker` and `beat` Compose services; there is no host virtualenv or systemd
app unit.

Source host: `92.5.127.36` (project `/home/ubuntu/projects/virus-coding-web-site`).
Synced on 2026-12-09 from the VPS working tree at Git commit `b4e01c0` plus its
uncommitted runner/XP/security updates. The local source now matches that working
tree except for documentation and deployment-reference additions. The files
contain no private keys, passwords, API keys or database credentials.

## Files

| Local file | VPS source |
| --- | --- |
| `deploy/nginx.conf` | `/etc/nginx/sites-available/virus-coding` |
| `deploy/vps/nginx/virus-runner.conf` | `/etc/nginx/sites-available/virus-runner` |
| `deploy/vps/nginx/virus-coding-limits.conf` | `/etc/nginx/conf.d/virus-coding-limits.conf` |
| `deploy/vps/letsencrypt-hooks/virus-coding-reload.sh` | `/etc/letsencrypt/renewal-hooks/deploy/virus-coding-reload.sh` |
| `deploy/vps/letsencrypt-hooks/virus-runner-reload.sh` | `/etc/letsencrypt/renewal-hooks/deploy/virus-runner-reload.sh` |

The hooks run `nginx -t` before reloading Nginx and are scoped to the matching
`RENEWED_LINEAGE`. Keep that validation if the files are copied to another host.

## Compose layering

The VPS uses the base Compose file with these overlays, in order:

```bash
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml \
  config
```

- `docker-compose.image.yml` pins the built `virus-coding-web:latest` image.
- `docker-compose.storage.yml` mounts `app_logs` and `private_media` volumes.
- `docker-compose.vps.yml` binds Django only to `127.0.0.1:8001`, sets
  `CODE_EXECUTION_MODE=judge0`, and applies memory/CPU/PID limits.
  It uses the Compose `!override` YAML tag, so Compose v2.24+ is required.

Do not commit a real `.env`; it belongs on the host with mode `600`.

## Avatar mount

Nginx serves only public avatars directly:

```nginx
location ^~ /media/avatars/ {
    alias /var/www/virus-coding-avatars/;
    autoindex off;
    disable_symlinks on;
    expires 7d;
    add_header X-Content-Type-Options nosniff;
}
location ^~ /media/ {
    return 404;
}
```

On the VPS the read-only bind mount is:

```text
/var/lib/docker/volumes/virus-coding_media/_data/avatars
  -> /var/www/virus-coding-avatars (bind, ro)
```

A reproducible fstab-style example is in
`deploy/vps/avatar-mount.fstab.example` (adjust the Compose project/volume name):

```fstab
/var/lib/docker/volumes/virus-coding_media/_data/avatars /var/www/virus-coding-avatars none bind,ro,nofail 0 0
```

Certificate PDFs and passport/teacher documents are intentionally **not** served
from this mount. They remain under protected Django views.

## Runner

- App vhost: `coding.virusdev.uz`, proxy to `127.0.0.1:8001`.
- Runner vhost: `runner.virusdev.uz`, static root `/var/www/virus-coding-runner`.
- Browser assets live in `static/runner/` and are deployed to the runner root.
- `deploy/vps/nginx/virus-runner.conf` includes a restrictive CSP for Pyodide,
  SQL.js and Web Workers, and allows framing only from `coding.virusdev.uz`.
- `deploy/nginx.conf` keeps `/api/coding/run` blocked at the edge; submission
  uses `/api/coding/submit/` with request/connection rate limits.

## SSL

The original certificates are managed by Let's Encrypt under
`/etc/letsencrypt/live/{coding,runner}.virusdev.uz/`. Only certificate paths are
referenced in the Nginx files. Private keys, ACME account data and renewal
configuration are intentionally excluded from this repository.
