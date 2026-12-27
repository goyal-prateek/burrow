# Burrow

Publish a local HTTP app from your Mac at a public HTTPS address on your domain. Burrow uses one Cloudflare Tunnel for all your apps. Its terminal dashboard checks the local server, public HTTPS, and DNS on your Mac separately.

> **Publishing requires a domain managed by Cloudflare DNS.** You can keep your current registrar. The offline demo works without a domain or a Cloudflare account.

## Install with Homebrew

On a Mac with [Homebrew](https://brew.sh/), run:

```sh
brew install goyal-prateek/tap/burrow-cli
burrow
```

Press **Enter** to explore the offline demo. Press **q** to quit. After setup, `burrow` opens the live dashboard.

![Burrow terminal dashboard showing three apps, HTTPS status, and the selected app's CPU, RAM, and recovery status](docs/images/burrow.png)

*The Burrow dashboard with sample hostnames and simulated health and usage readings.*

## Publish an app

Start an HTTP server on your Mac. Replace `3000` with its port. **Anyone with the URL can reach the app**, so check its authentication before you publish.

```sh
burrow setup
burrow publish 3000
```

During setup, sign in to Cloudflare in your browser and select your domain. Burrow stores the certificate in macOS Keychain, creates the tunnel, writes its configuration, and starts the connector.

If you selected `example.com`, Burrow prints `https://app-3000.example.com` after it creates the DNS record. To choose your own name, run `burrow publish blog 3000` instead. That publishes the app at `https://blog.example.com`. Burrow leaves existing DNS records alone.

Open `burrow` and press **a** to publish another app. To remove a public route, run `burrow remove blog.example.com` with your hostname. The local server keeps running.

## Command reference

Run `burrow help` for every command and flag. For a single command, use `burrow help publish` or `burrow help recovery manage`. You can run help before setup.

| Command | What it does |
| --- | --- |
| `burrow` | Open the dashboard. |
| `burrow demo` | Explore the dashboard offline with sample data. |
| `burrow setup` | Connect a domain or restart a stopped connector. |
| `burrow publish 3000` | Publish port 3000 under the default name. |
| `burrow publish blog 3000` | Choose the subdomain for port 3000. |
| `burrow list` | List routes and show which ones Burrow owns. |
| `burrow check blog.example.com --wait 20` | Retry public verification for up to 20 seconds, then check the Mac's lookup. |
| `burrow open blog.example.com` | Open the app in a browser. |
| `burrow resources blog.example.com` | Show CPU, memory, and disk usage where available. |
| `burrow recovery status` | Show the latest startup report. |
| `burrow remove blog.example.com` | Remove a route and its DNS record. |

See the [CLI guide](docs/cli.md) for Docker limits and recovery settings. Keep `~/.burrow` private. Burrow uses one tunnel and one Cloudflare zone per state directory. Each hostname supports one subdomain label. The Mac must stay awake and connected to serve requests.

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

## Upgrade with Homebrew

```sh
brew update
brew upgrade goyal-prateek/tap/burrow-cli
burrow help
```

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
