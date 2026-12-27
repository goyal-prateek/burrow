# Burrow

Publish local HTTP apps from your Mac over HTTPS and monitor them in a terminal dashboard. Burrow shares one Cloudflare Tunnel across your apps and checks each local server, public URL, and Mac DNS lookup separately.

> **Burrow only supports domains managed by Cloudflare DNS.** You can keep your current registrar. The domain must be active in your Cloudflare account, with Cloudflare serving its DNS. You can try the offline demo without a domain or Cloudflare account.

## Install with Homebrew

On macOS with [Homebrew](https://brew.sh/) installed, run:

```sh
brew install goyal-prateek/tap/burrow-cli
burrow
```

Use the full formula name. `brew install burrow` installs [LinkedIn’s Kafka tool](https://formulae.brew.sh/formula/burrow), which also uses the command `burrow`.

Press **Enter** to explore the offline demo. Press **q** to quit. Once you've published an app, `burrow` opens your live dashboard directly.

![Burrow terminal dashboard showing three apps, HTTPS status, and the selected app’s CPU, RAM, and recovery status](docs/images/burrow.png)

*The Burrow dashboard with sample hostnames and simulated health and usage readings.*

## Publish an app

**You need a Cloudflare-managed domain for this step.** If your DNS is hosted elsewhere, [set up your domain on Cloudflare](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/) first. Burrow currently supports one domain per tunnel and one subdomain per app, such as `blog.example.com`.

Run `burrow setup` for a short checklist. The first tunnel setup is manual. Start with an HTTP app running locally on port 3000, or substitute its port below. Publishing exposes the app to the internet, so check its authentication first.

### 1. Connect Cloudflare

Run these steps in the same terminal. Sign in, select your domain, and create a dedicated [locally managed tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/create-local-tunnel/).

```sh
brew install cloudflared
cloudflared tunnel login
cloudflared tunnel create burrow
```

### 2. Save the tunnel settings

Replace `example.com` with the domain you selected and paste the tunnel UUID printed by the previous command. The following commands are for a fresh setup. They save the account certificate in macOS Keychain and keep the connector credentials in a private folder.

```sh
export BURROW_HOME="$HOME/.burrow"
mkdir -p -m 700 "$BURROW_HOME/.cloudflared"
chmod 700 "$BURROW_HOME"
install -m 700 "$(brew --prefix goyal-prateek/tap/burrow-cli)/libexec/keychain" "$BURROW_HOME/keychain"
export BURROW_BIN="$(command -v cloudflared)"
export DOMAIN=example.com
export TUNNEL_ID=replace-with-your-tunnel-uuid
"$BURROW_HOME/keychain" save "$DOMAIN" < "$HOME/.cloudflared/cert.pem"
install -m 600 "$HOME/.cloudflared/$TUNNEL_ID.json" "$BURROW_HOME/.cloudflared/$TUNNEL_ID.json"
echo "$TUNNEL_ID" > "$BURROW_HOME/.cloudflared/tunnel-id"
```

### 3. Start the tunnel

Create the initial configuration and start the connector in the background. Wait until the log shows `Registered tunnel connection`.

```sh
cat > "$BURROW_HOME/.cloudflared/initial.yml" <<EOF_CONFIG
tunnel: $TUNNEL_ID
credentials-file: "$BURROW_HOME/.cloudflared/$TUNNEL_ID.json"
ingress:
  - service: http_status:404
EOF_CONFIG
"$BURROW_BIN" tunnel --config "$BURROW_HOME/.cloudflared/initial.yml" run "$TUNNEL_ID" > "$BURROW_HOME/initial.log" 2>&1 &
tail -f "$BURROW_HOME/initial.log"
```

Press **Ctrl+C** to stop following the log. The connector keeps running in the background.

### 4. Publish and verify

Choose an unused subdomain. The example below maps `blog` to port 3000. Burrow checks the local app, creates the DNS record, and verifies HTTPS.

```sh
burrow --domain "$DOMAIN" --config initial.yml publish "blog.$DOMAIN" 3000
burrow list
burrow
```

Burrow replaces the initial connector as routes change. It records DNS ownership in `~/.burrow/routes.json`. Keep this directory private and outside the checkout. To unpublish, run `burrow remove "blog.$DOMAIN"`. This leaves the local app running.

### Add another app

Press **a** or click **+ Add app**. Enter the local port and a subdomain label, review the URL, then choose **Publish**. The apps can be native processes or Docker containers.

## Dashboard controls

| Action | Keyboard | Mouse |
| --- | --- | --- |
| Select an app | ↑ / ↓ or j / k | Click a row |
| Inspect usage | Enter or e | Details |
| Check health | r | Check |
| Preview HTTPS | o | Open |
| Configure startup | b | Recovery |
| Publish a local app | a | + Add app |

Use Tab to focus actions, Enter to activate, Esc to go back, and q to quit the dashboard. Use a terminal at least 60 columns wide and 20 rows tall with mouse reporting enabled. The demo disables publishing and configuration changes.

## Operations

- **Health:** `burrow check blog.example.com` compares public HTTPS with the Mac's lookup. Use `burrow open blog.example.com` for a browser preview when local DNS is stale.
- **Resources:** Native apps expose usage readings and alerts. Burrow can apply CPU and memory caps to a local Docker container after verifying its port.
- **Recovery:** Apps are externally managed by default. Register a startup command or a container explicitly. Boot supervision requires separate launchd setup and testing. See the [CLI guide](docs/cli.md).
- **Scope:** One Mac, one tunnel, one zone, and one subdomain label per route. Availability depends on the Mac staying awake and connected.

## Run from source

Use Python 3.9 or newer with curses. From a checkout, `./burrow` runs the local executable. For publishing from source, compile the helper with `swiftc prototypes/keychain.swift -o "$BURROW_HOME/keychain"` in place of the Homebrew helper copy above.

```sh
git clone https://github.com/goyal-prateek/burrow.git
cd burrow
./burrow demo
```

## Development

```sh
python3 -m unittest discover -s tests
```

Start with the [documentation index](index.md), [hosting design](docs/hosting.md), and [product plan](docs/plan.md). The scripts in prototypes include early experiments that can modify live infrastructure. Use the CLI for route changes.

## License

[MIT](LICENSE) © 2026 Prateek Goyal
