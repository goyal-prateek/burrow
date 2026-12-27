# Burrow

Publish local HTTP apps from your Mac over HTTPS and monitor them in a terminal dashboard. Burrow shares one Cloudflare Tunnel across your apps and checks each local server, public URL, and Mac DNS lookup separately.

> **Burrow only supports domains managed by Cloudflare DNS.** You can keep your current registrar. The domain must be active in your Cloudflare account, with Cloudflare serving its DNS. You can try the offline demo without a domain or Cloudflare account.

## Install with Homebrew

On macOS with [Homebrew](https://brew.sh/) installed, run:

```sh
brew install goyal-prateek/tap/burrow-cli
burrow
```

On first launch, press **Enter** to explore the offline demo or **q** to quit. After setup, `burrow` opens your live dashboard.

![Burrow terminal dashboard showing three apps, HTTPS status, and the selected app’s CPU, RAM, and recovery status](docs/images/burrow.png)

*The Burrow dashboard with sample hostnames and simulated health and usage readings.*

## Publish an app

Start a local HTTP app, then run these commands in your terminal. Replace `3000` with the port your app uses. **Publishing makes your app publicly accessible.** Check its authentication first.

```sh
burrow setup
burrow publish 3000
```

1. **Connect once.** In the browser, sign in to Cloudflare and authorize the domain you want to use. Burrow remembers that domain, saves the certificate in macOS Keychain, creates a tunnel, writes the YAML, and starts the connector. If prompted, allow Keychain access.
2. **Publish the port.** For a domain like `example.com`, port 3000 gets `https://app-3000.example.com`. Burrow checks the local app, creates the DNS record, and checks public HTTPS and local DNS. It refuses to overwrite an existing hostname.

Prefer a custom address? Use `burrow publish blog 3000` instead of the port-only command to get `https://blog.example.com`. Full hostnames also work.

### Manage your apps

```sh
burrow                     # Open the dashboard
burrow list                # Show published apps
burrow publish api 8080    # Publish another app on the same tunnel
```

Press **a** or click **+ Add app** in the dashboard to publish another service. To remove the first public route while keeping its local server running, use `burrow remove app-3000.example.com` with your actual domain.

Burrow supports one Cloudflare DNS zone per Burrow home and one subdomain label per app. [Connect your domain to Cloudflare](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/) if you haven't already. Keep `~/.burrow` private. Run `burrow setup` again to start a stopped connector using its saved routes.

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

Use Python 3.9 or newer with curses. From a checkout, `./burrow` runs the local executable. For publishing from source, install cloudflared with `brew install cloudflared` and run `./burrow setup`. Burrow compiles its Keychain helper with Swift on first use.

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
