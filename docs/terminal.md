# Terminal interface proposal

Run `burrow` in an interactive terminal to open the project list. With redirected input or output, show command help. Existing commands continue to work without starting the interface.

## Project list

    Burrow                                    [+ Publish]
    Project       Public HTTPS   Mac DNS     RAM          CPU
    api           Live           Ready       310/512 MiB  0.4/1 core
    blog          Live           Failed      128 MiB      0.1 core

    api.example.com    Docker    127.0.0.1:3000
    [Open]  [Check]  [Resources]  [Logs]  [Remove]

Example values illustrate the layout. Show missing metrics as unavailable. Stack details below the selected row on narrow terminals.

Click a row or use arrow keys to select it. Click an action or use Tab and Enter. Escape cancels. Use green for healthy, amber for pending or local-only problems and red for failures. Always include text labels and respect NO_COLOR. Restore terminal settings and mouse behavior on exit.

## Resources

Show current usage, configured limits and available controls for the selected project. Start with upper limits. Show a warning before applying a change that restarts an app.

- Managed containers can expose memory and CPU caps. Offer persistent storage quotas only when the backend enforces them.
- Managed native apps can offer usage alerts where measurement is available.
- For a port-only attachment, require a verified process or container association before attributing usage or offering controls.

## First prototype

Build the list and read-only details using existing route state. Run health checks in the background. Test selecting a project and checking it with both mouse and keyboard. Then connect publishing and removal to the CLI operations, showing the exact hostname and DNS change before confirmation. Add resource editing after verifying container limits under load.
