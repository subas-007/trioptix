Your own certificate goes here, for the own-cert mode:

  cert.pem   the certificate with its full chain (server certificate first)
  key.pem    its private key, not protected by a passphrase

Caddy reads them at start and does not renew them. When you replace them, run:
  ./trioptix restart          (Windows: .\trioptix.ps1 restart)

Other modes leave this folder empty.
