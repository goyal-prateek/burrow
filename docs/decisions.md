# Decision log

## Agreed

- **Keep Burrow terminal-only.** Launch an interactive terminal UI with mouse and keyboard controls, and keep direct commands for scripts. Share the same operations and ownership checks across both entry points. See the [terminal design](terminal.md).

- **Support multiple projects on one Mac.** A developer should be able to add a second project without reconfiguring the first.
- **Make Docker optional.** Prefer containers for projects that already use Docker. Developers should also be able to publish a project without installing Docker or writing a Dockerfile.
- **Keep networking setup inside Burrow.** The developer connects a domain and chooses which project to publish. Burrow should handle the routing details.
- **Use Cloudflare-managed domains for v1.** This gives Burrow one DNS and tunnel integration to automate.
- **Support both native app modes.** Developers can let Burrow start and supervise a project or attach to a process they already manage.

## Open

- Should Burrow offer to containerize projects that lack Docker configuration?

Record future decisions here with the reason for the choice and any design or plan it changes.

## Publishing decisions from the Mac prototype

- **Reuse one tunnel per Mac and Cloudflare account.** Give each app a hostname rule and keep a final 404 for unknown hosts. A rolling connector change let the first app continue serving while we added a second.
- **Save the management credential in macOS Keychain.** The tunnel credential alone can reconnect but cannot publish DNS. Keep management access out of the running connector.
- **Check hostname availability through the Cloudflare API.** Looking up an unpublished hostname can cache a negative answer. Preserve existing records and leave overwrite disabled.
- **Report public and Mac reachability separately.** A local DNS failure can coexist with a working public URL. Use read-only diagnostics and retry verification without changing system DNS or prompting for administrator privileges.

See [live prototype findings](hosting.md#live-publishing-results) for the tests and limitations.
