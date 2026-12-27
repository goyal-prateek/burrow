# Burrow

Publish local HTTP apps from your Mac on your own domain. Burrow routes multiple hostnames through one outbound Cloudflare Tunnel and shows local app health, public HTTPS, and Mac DNS side by side in the terminal.

**Prototype for macOS.** The dashboard and CLI work with an existing locally managed tunnel. Initial tunnel setup is manual. Docker is optional.

![Burrow terminal dashboard showing three apps, HTTPS status, and the selected app’s CPU, RAM, and recovery status](docs/images/burrow.png)

*The Burrow dashboard with sample hostnames and simulated health and usage readings.*

## Try the dashboard

Use Python 3.9 or newer with curses. The CLI uses the Python standard library and macOS command-line tools.

```sh
git clone https://github.com/goyal-prateek/burrow.git
cd burrow
./burrow demo
```

### Run `burrow` from anywhere

`./burrow` runs the executable in the current directory. To use `burrow` from any directory, link it into a folder on your shell’s `PATH`. From the cloned checkout, run:

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/burrow" "$HOME/.local/bin/burrow"
export PATH="$HOME/.local/bin:$PATH"
burrow demo
```

If that directory isn't already on your PATH, add the export line to `~/.zshrc` for future sessions. Keep the checkout in place so the link stays valid.

### What the demo shows

The demo uses three example hostnames and live probes. To bring up the first local origin, run `python3 prototypes/demo.py test` in another terminal. Use `test2` and `test3` for the other two. The example.com hostnames are placeholders, so public checks can fail in demo mode.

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

1. Install cloudflared and the Xcode command line tools. Create a private Burrow home and compile the Keychain helper.

   ```sh
   export BURROW_HOME="$HOME/.burrow"
   mkdir -p -m 700 "$BURROW_HOME/.cloudflared"
   chmod 700 "$BURROW_HOME"
   swiftc prototypes/keychain.swift -o "$BURROW_HOME/keychain"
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

4. From a second terminal in the checkout, export the same DOMAIN and BURROW_BIN values. Replace 3000 with the app's listening port.

   ```sh
   ./burrow --domain "$DOMAIN" --config initial.yml publish "blog.$DOMAIN" 3000
   ./burrow list
   ./burrow
   ```

Burrow replaces the initial connector as routes change. It records DNS ownership in `~/.burrow/routes.json`. Keep this directory private and outside the checkout. To unpublish, run `./burrow remove "blog.$DOMAIN"`. This leaves the local app running.

## Operations

- **Health:** `./burrow check blog.example.com` compares public HTTPS with the Mac's lookup. Use `./burrow open blog.example.com` for a browser preview when local DNS is stale.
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
