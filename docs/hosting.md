# Proposed hosting design

Use one outbound Cloudflare Tunnel per Mac. Route each hostname to its project's local endpoint. For example, two projects could share one domain and tunnel.

| Public hostname | Local endpoint | How the app runs |
| --- | --- | --- |
| api.example.com | 127.0.0.1:3000 | Docker container with a port published on loopback |
| blog.example.com | 127.0.0.1:4000 | Native macOS process |

Cloudflare handles public HTTPS. The Mac initiates the tunnel connection, so developers can publish apps without configuring router port forwarding. Static assets can use a separate hostname backed by S3 and CloudFront or Cloudflare R2.

## Recovery after reboot

Burrow needs to store the hostname and endpoint for every project. For projects it manages, it also needs enough information to start the workload, such as a Compose service or a working directory and start command. For externally managed apps, Burrow can restore the route and report when the endpoint becomes reachable.

The recovery design must account for when the Docker runtime becomes available and whether a macOS login is required. A sleeping Mac or an offline home connection makes every project on that machine unavailable.


## Native app setup and recovery proposal

**Attach** asks for a local port and probes it. Burrow restores the route after reboot and waits for the external supervisor to start the app. Switching to managed mode requires a confirmed launch command.

**Manage** looks for an explicit production command in the project, such as a Procfile web entry or a package.json start script paired with the project's package manager. Show the command, working directory, runtime path, environment configuration and expected port for confirmation. Ask for missing values. Run a test launch with the service environment and verify readiness before enabling automatic startup. If the port is occupied, ask the developer to stop the existing instance before testing.

Use a macOS LaunchDaemon for boot-time supervision, running project commands as an unprivileged user. Keep project files and runtimes accessible to that user at boot. Restore each managed project independently, retry failures with backoff and surface logs. Verify the local endpoint and public URL separately. Test with the Mac restarted and nobody logged in after disk unlock.

See [Apple's launchd guide](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html).

## Proposed Cloudflare connection flow

1. Run `cloudflared tunnel login` in a Burrow-specific configuration context. Cloudflare handles sign-in, domain selection and consent in the browser. Read the zone ID from the returned certificate and request the zone name from Cloudflare. Verify the zone and account IDs match before suggesting hostnames.
2. Create a locally managed tunnel for this Mac or reuse its existing tunnel for the same account. Start the connector with only its tunnel-specific credentials.
3. Suggest a hostname from each project name. Show the local destination and public URL before publishing. Check local health and configure hostname routes with a final 404 fallback.
4. Use `cloudflared tunnel route dns` for each hostname. On a conflict, preserve the existing record and suggest another name. Track progress per project so retries reuse successful steps.
5. Check the public HTTPS response before reporting success. Show pending DNS or TLS separately from a failed local health check.

The login certificate grants account-wide tunnel management. Keep it separate from the boot service and protect it in user-only storage. Reconnecting a running tunnel after reboot needs only its own credentials. Testing alongside existing cloudflared credentials remains open.

Cloudflare references: [local tunnel setup](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/create-local-tunnel/), [permissions](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/tunnel-permissions/), [DNS routing](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/routing-to-tunnel/dns/).

### Login prototype result

The [login prototype](../prototypes/login.py) resolved the selected domain during a live login with cloudflared 2026.12.2. The developer selected the domain only in Cloudflare. The prototype used the certificate token to call GET /zones/{zone_id}, verified the zone and account IDs, and removed the temporary credentials on exit. It made no DNS or tunnel changes. A simulated HTTP 403 confirmed that the prototype reports a denied lookup separately from a missing zone ID.

### Adding a second app to a locally managed tunnel

Run the [demo](../prototypes/demo.py) with the argument `test2` for the second loopback port (18744). Generate a candidate config containing both hostname rules before the catch-all 404. Validate ingress, start a second connector with the same tunnel ID and credentials, and wait for registered connections. Keep checking the original public response throughout. Drain the original connector before adding DNS because it would return 404 for the new hostname. Use [the DNS helper](../prototypes/add_dns.py) with the isolated prototype HOME and cloudflared executable after login.

This rolling update targets availability for new HTTP requests. Test long-lived connections separately. For future updates, a stable local reverse proxy could let Burrow change routes without replacing the connector.

## Live publishing results

The four demos shared a tunnel and used loopback ports 18743 through 18746. Each returned its own page over HTTPS. During the second app rollout, 86 curl checks returned the first app's expected page. Cloudflare blocked a separate Python probe even before the rollout, so use a known working client and verify response content as well as status.

### Reusing authorization

The [Keychain helper](../prototypes/keychain.swift) stores the account certificate under Burrow.Cloudflare, keyed by domain. The [publisher](../prototypes/keychain_dns.py) verified the saved bytes, removed the login file, restarted, then published test3 from Keychain. It also published test4 without a browser login. The CLI uses a temporary private certificate file during DNS changes. The compiled helper and tunnel configuration currently live in a temporary directory, so reinstalling the helper and reboot recovery still need testing.

### DNS readiness

1. Query Cloudflare's zone DNS records by exact name before publishing. The API identified test3 as occupied and test4 as available. Keep overwrite disabled to handle a concurrent publisher.
2. Create the proxied tunnel CNAME. Wait for public DNS and verify HTTPS with the published address and original hostname before querying macOS.
3. Check the Mac's system lookup and normal HTTPS independently. If verification is pending, rerun [verify_dns.py](../prototypes/verify_dns.py) with the hostname instead of recreating the record.

The Mac saw NXDOMAIN for test2 and test3 while public DNS worked. Test4 passed on its first local check after the API preflight. That single trial cannot establish causality. A directory cache flush alone failed for test3. It recovered after a full reset, possibly alongside upstream cache expiry.


## Removing a managed app

The [removal helper](../prototypes/remove.py) is deliberately scoped to test4. With the private prototype directory as its sole argument, it reads the zone credential from Keychain and checks the exact hostname, record type, proxy flag and tunnel target. Passing `--delete-id` with the reviewed record ID repeats the checks and deletes only that record. In a product, persist the record ID at creation so another project pointing at the same tunnel cannot be mistaken for a managed record.

1. Start [response monitoring](../prototypes/watch_apps.py) for the surviving apps. Validate a candidate config that drops only the selected hostname and retains the 404 fallback.
2. Register a replacement connector on the existing tunnel. Drain the old connector after the new one is ready. Verify that the removed hostname returns 404 and the survivors still serve the expected pages. If those checks fail, restore the original connector before touching DNS.
3. Delete the verified CNAME, read back the record list, and check authoritative DNS. If deletion fails, report the stale record and retry after checking ownership again. Cached addresses can outlive the record.
4. Stop the matching Burrow-managed process. Leave externally managed processes running. Keep the shared tunnel, surviving routes, Keychain item and project source.

### Fourth demo removal

The replacement connector registered four connections. The old connector drained, test4 returned 404 before DNS deletion, Cloudflare confirmed the record was gone, and the authoritative server returned NXDOMAIN. Port 18746 had no remaining listener. The active config is three.yml. The older four.yml is a historical snapshot.

All 300 sampled HTTPS requests passed across the transition, 100 per surviving hostname. Each response returned 200 and contained its own hostname. These probes covered short requests only. WebSockets and in-flight uploads remain untested.

### Recurring DNS failures on the Mac

Both router DNS endpoints answered NXDOMAIN for test3's A query while returning valid AAAA addresses. The IPv4 endpoint also returned NXDOMAIN over TCP. Both authoritative nameservers, Cloudflare public DNS and Google public DNS supplied A and AAAA records. HTTPS with an explicit public address and normal certificate validation served the third app. The faulty answer is present on the network DNS path. The router and its upstream resolver cannot be distinguished from this test.

Burrow no longer resets system DNS. Publish checks public HTTPS first, then system DNS and ordinary HTTPS. A system miss triggers direct queries to the default network resolvers for each address family. Split DNS and VPN configurations can use different scoped resolvers. Public probes use curl --resolve for that request only. Browsers continue using their own DNS settings.
