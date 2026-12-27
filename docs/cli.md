# Burrow CLI prototype

Use the [CLI](../burrow) from the repository root with Python 3.9+ on macOS. This prototype attaches to running HTTP apps. Start the app separately and keep it running while published.

Burrow defaults to `~/.burrow` and uses the connector at `~/.burrow/cloudflared` when present. Override with `BURROW_HOME` and `BURROW_BIN` for isolated environments. The directory needs the compiled Keychain helper, .cloudflared/tunnel-id and the running connector's local configuration. Use the same path spelling as the running process. The initial config must use Burrow's indentation, a tunnel ID on the first line and the 404 fallback on the last line.

```sh
./burrow --domain example.com --config initial.yml publish blog.example.com 3000 --expect 'My blog'
./burrow list
./burrow remove blog.example.com
```

Supply the zone and running config on the first publication. Subsequent commands read routes.json in the private directory. The CLI supports a single zone and tunnel per directory and a single hostname label under the zone. Legacy routes appear as external and cannot be removed by this CLI. Keep the state file with the tunnel configuration.

Publishing checks DNS conflicts and local HTTP health, rolls the connector, creates a proxied CNAME and saves its ID. The root URL must serve a successful response. Use --expect to verify distinctive text. If verification is pending, retry with python3 prototypes/verify_dns.py followed by the hostname.

Removal checks the saved DNS ID, hostname, proxy status and tunnel target before rolling out the reduced config. It leaves the local process running. If DNS deletion fails, rerun remove to retry. A failed DNS creation triggers an ingress rollback. Interrupted changes or ambiguous API timeouts may require manual reconciliation. The prototype starts background connectors without reboot supervision.

## Interactive project list

The dashboard checks every app every 30 seconds. Press r for an immediate check of the selected app. Active checks never overlap for the same app.

Run `burrow` in a mouse-enabled terminal. The dashboard reads all hostname routes, including external projects, then releases the route lock. Reopen it after publishing or removing routes. Click a row to select it and recheck its health. Arrow keys or j/k move the selection. Enter opens details. Press r or click Check to refresh health. Click [Open] or press o to launch the selected hostname in your default browser when reachable, with a separate Chrome fallback. Press q to quit.

Origin checks the local HTTP service. HTTPS uses public DNS and validates the certificate. Mac DNS shows whether the system resolves the hostname. Each column updates independently. Set NO_COLOR to disable colors. Running without a terminal prints help.

## Checking a published app

Run `./burrow check test3.example.com --expect 'Hello from the third app' --wait 20` without tunnel credentials. The optional wait sets a public retry window in seconds. The check queries Cloudflare and Google DNS, verifies HTTPS against a returned address with the original hostname, then tries the system lookup and HTTPS. A successful public probe confirms one working path.

Exit 0 means both paths passed. Exit 2 from verification means public HTTPS passed but the local path failed. Exit 1 means public verification did not succeed. After a successful DNS write, rerun check instead of republishing. The check never changes the Mac's DNS settings.

## Browser preview on macOS

Run `./burrow open test3.example.com` or press o in the dashboard. When the normal HTTPS probe succeeds, Burrow opens your default browser. Otherwise it checks a public address and launches a temporary Chrome profile with a loopback proxy for the selected hostname only. Chrome validates TLS directly. The helper exits when the preview browser quits.

## App details

**Pending verification — Docker CPU and RAM limits.** We tested the update command with a simulated container. Run a real container under CPU and memory load, apply limits through the dashboard and CLI, and verify enforcement while the other apps stay responsive.

Select an app and press Enter or click Details. The view refreshes every four seconds. Native apps show listener CPU and resident RAM. Existing directory measurements and alerts remain visible. Esc returns to the list.

- **Docker (d)** links a running local container by name and verifies its published TCP port. Enter the CPU cap in cores and RAM in MiB. Tab moves between fields. Review and confirm with Enter twice. The swap-inclusive cap equals the memory cap. Lowering it can terminate the workload. Linked containers can be edited directly with Edit limits.

The CLI still supports `burrow resources test.example.com` for readings and native alert thresholds. For a Docker app, `burrow resources api.example.com --docker api --cpu 1 --ram 512` applies limits immediately. Storage is measured for an explicitly configured data directory and supports alerts only.

## Add an app from the dashboard

Click **+ Add app** or press **a** on the first screen. Enter the local HTTP port, press Tab, then type a subdomain such as blog. Review the mapping before choosing Publish. Esc cancels. The selected app keeps its existing route.

Digits 1–9 select dashboard rows. Enter opens details, Esc goes back and q quits from the dashboard. Inside a field, digits enter values. Set Docker limits is only for a container already serving the selected port. It changes CPU and RAM caps while keeping the hostname and port.

## Reboot recovery prototype

Run `burrow recovery prepare "$HOME/.burrow"` once from the running prototype to create a private snapshot. Choose a new directory. This copies the tunnel credentials, connector, ingress and route state. The generated LaunchDaemon is inactive. Keep the CLI checkout and Python installation accessible at boot. The original prototype wrapper still points to its old directory.

Use the durable directory and executable for all subsequent operations:

    export BURROW_HOME="$HOME/.burrow"
    export BURROW_BIN="$BURROW_HOME/cloudflared"
    burrow recovery manage api.example.com --cwd /absolute/project -- /absolute/python3 server.py
    burrow recovery manage blog.example.com --container blog
    burrow recovery detach api.example.com
    burrow recovery status

Options go before the host. Only register trusted foreground commands. Arguments are saved in managed.json, so keep secrets out of them. Docker registration requires a running container with the matching published port. Detach stops future supervision and leaves the process alone. Unregistered routes default to external.

After retiring the old connector, run `burrow recovery run` to reconcile the current config, then check status. Exit 2 signals partial health. The per-host logs and recovery.json live in BURROW_HOME. Existing DNS records are reused. Reconciliation checks the listener before starting a managed workload and never replaces an occupied port. Verify the responding app separately when port ownership is uncertain.

For boot integration, review the generated io.burrow.recovery.plist and its executable paths before installing a root-owned copy under /Library/LaunchDaemons with administrator approval. The job runs as the preparing user after disk unlock, at load and every minute, with backoff for failed launches. Docker Desktop may require login. Before switching, plan a maintenance window for connector handoff. The snapshot excludes the Keychain helper used for later DNS edits. Actual reboot, Docker startup and unattended execution still need live testing.

### Recovery dashboard

Select a row and press **b** or click **Recovery**. The same action is available inside Details. The owner column reflects the saved launch plan for this exact hostname and origin. External apps receive health checks only.

Choose **n** for a foreground command and its working directory or **d** for an existing Docker container that publishes the app port. Tab moves between fields. Review the entries and confirm with Enter again. Native commands use argument splitting without a shell. Use absolute paths and omit secrets. **x** disables future launches after confirmation. Neither action stops a running process. Settings apply to the current Burrow home. Configure the durable home and startup job described above before relying on boot recovery.

The Recovery column shows the most recent reconciler health check for the current boot. Unchecked means there is no matching result for this boot, route and plan. Checking means probes are pending. Online requires both origin and public HTTPS success. Local fail, HTTPS fail and Error identify unsuccessful checks. The panel shows when the check ran and the startup outcome. Online establishes reachability, even if another supervisor started the app. The separate dashboard checks refresh live health every 30 seconds.

## Split-pane dashboard

Run `burrow` with the active tunnel home. Use `burrow demo` to preview the three example hostnames with live probes and read-only routing. Example origins can show Down when the demo servers are stopped.

Click a hostname or use ↑/↓, j/k or 1–9 to change the right pane. From the list, Enter opens Details. Tab or → moves to actions. Use arrows to highlight an action and Enter to run it. Esc or ← returns focus to the list. Each bracketed action is clickable. The dashboard needs at least 60 columns and 20 rows.
