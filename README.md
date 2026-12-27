# Burrow

Publish local HTTP apps from your Mac on your own domain. Burrow routes multiple hostnames through one outbound Cloudflare Tunnel and shows local app health, public HTTPS, and Mac DNS side by side in the terminal.

**Prototype for macOS.** The dashboard and CLI work with an existing locally managed tunnel. Initial tunnel setup is manual. Docker is optional.

![Burrow terminal dashboard showing three apps, HTTPS status, and the selected app’s CPU, RAM, and recovery status](docs/images/burrow.png)

*The Burrow dashboard with sample hostnames and simulated health and usage readings.*

## Install on macOS

```sh
brew install goyal-prateek/tap/burrow-cli
burrow
```

Use the full formula name above. [Homebrew’s `burrow`](https://formulae.brew.sh/formula/burrow) is LinkedIn’s Kafka tool. Both provide an executable named `burrow`.

On a fresh Mac, press **Enter** to explore the dashboard or **q** to quit. Run `burrow setup` for publishing instructions. Once you have published an app, `burrow` opens your dashboard directly.

### Run from source

Use Python 3.9 or newer with curses. The CLI uses the Python standard library and macOS command-line tools.

```sh
git clone https://github.com/goyal-prateek/burrow.git
cd burrow
./burrow demo
```

### What the demo shows

The demo uses simulated data and makes no network requests. The full dashboard offers these controls once configured.

| Action | Keyboard | Mouse |
| --- | --- | --- |
| Select an app | ↑ / ↓ or j / k | Click a row |
| Inspect usage | Enter or e | Details |
| Check health | r | Check |
| Preview HTTPS | o | Open |
| Configure startup | b | Recovery |
| Publish a local app | a | + Add app |

Use Tab to focus actions, Enter to activate, Esc to go back, and q to quit the dashboard. Use a terminal at least 60 columns wide and 20 rows tall with mouse reporting enabled. The demo disables publishing and configuration changes.

## Publish an app

Use a Cloudflare-managed zone you control, a running local HTTP server, and a dedicated [locally managed Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/create-local-tunnel/). Publishing makes the service reachable from the internet. Check your app's authentication before publishing it.

1. Install cloudflared with `brew install cloudflared`. Create a private Burrow home and copy the Keychain helper. For a source checkout, replace the install line with `swiftc prototypes/keychain.swift -o "$BURROW_HOME/keychain"` and use `./burrow` for the commands below.

   ```sh
   export BURROW_HOME="$HOME/.burrow"
   mkdir -p -m 700 "$BURROW_HOME/.cloudflared"
   chmod 700 "$BURROW_HOME"
   install -m 700 "$(brew --prefix goyal-prateek/tap/burrow-cli)/libexec/keychain" "$BURROW_HOME/keychain"
   ```

2. Sign in with `cloudflared tunnel login`, select your zone, and create a dedicated tunnel with `cloudflared tunnel create burrow`. For a fresh setup, set the following values to your actual zone and tunnel ID. The Keychain save command expects a new entry. Keep the account certificate private.

   ```sh
   export BURROW_BIN="$(command -v cloudflared)"
   export DOMAIN=example.com
   export TUNNEL_ID=replace-with-your-tunnel-uuid
   "$BURROW_HOME/keychain" save "$DOMAIN" < "$HOME/.cloudflared/cert.pem"
   install -m 600 "$HOME/.cloudflared/$TUNNEL_ID.json" "$BURROW_HOME/.cloudflared/$TUNNEL_ID.json"
   echo "$TUNNEL_ID" > "$BURROW_HOME/.cloudflared/tunnel-id"
   ```

3. Create the initial connector configuration inside the private directory and start it. Leave this terminal running for the first publication.

   ```sh
   cat > "$BURROW_HOME/.cloudflared/initial.yml" <<EOF_CONFIG
   tunnel: $TUNNEL_ID
   credentials-file: "$BURROW_HOME/.cloudflared/$TUNNEL_ID.json"
   ingress:
     - service: http_status:404
   EOF_CONFIG
   "$BURROW_BIN" tunnel --config "$BURROW_HOME/.cloudflared/initial.yml" run "$TUNNEL_ID"
   ```

4. From a second terminal, export the same DOMAIN and BURROW_BIN values. Replace 3000 with the app's listening port.

   ```sh
   burrow --domain "$DOMAIN" --config initial.yml publish "blog.$DOMAIN" 3000
   burrow list
   burrow
   ```

Burrow replaces the initial connector as routes change. It records DNS ownership in `~/.burrow/routes.json`. Keep this directory private and outside the checkout. To unpublish, run `burrow remove "blog.$DOMAIN"`. This leaves the local app running.

## Operations

- **Health:** `burrow check blog.example.com` compares public HTTPS with the Mac's lookup. Use `burrow open blog.example.com` for a browser preview when local DNS is stale.
- **Resources:** Native apps expose usage readings and alerts. Burrow can apply CPU and memory caps to a local Docker container after verifying its port.
- **Recovery:** Apps are externally managed by default. Register a startup command or a container explicitly. Boot supervision requires separate launchd setup and testing. See the [CLI guide](docs/cli.md).
- **Scope:** One Mac, one tunnel, one zone, and one subdomain label per route. Availability depends on the Mac staying awake and connected.

## Development

```sh
python3 -m unittest discover -s tests
```

Start with the [documentation index](index.md), [hosting design](docs/hosting.md), and [product plan](docs/plan.md). The scripts in prototypes include early experiments that can modify live infrastructure. Use the CLI for route changes.

## License

[MIT](LICENSE) © 2026 Prateek Goyal
