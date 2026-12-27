# Product plan

Burrow is for developers who want to serve their apps from a Mac they own. Connecting a domain should be the main setup step. Developers should be able to repeat the same flow for each project.

## Terminal experience

Run `burrow` to manage projects interactively. Keep direct commands for automation. The [terminal design](terminal.md) covers navigation, status and per-app resource controls.

## Proposed first milestone

1. Connect a domain once and authorize Burrow to configure DNS.
2. Select one or more projects. For each, confirm the detected container service or local port and choose a hostname.
3. Publish the projects and verify each public HTTPS address.
4. Show each project's URL and health so the developer can tell which app needs attention.

The milestone passes when two projects, one in Docker and one running directly on macOS, respond at separate hostnames under the same domain. Restarting one project should keep the other reachable. After a Mac reboot, Burrow should restore routing and restart the apps it manages.

## Later milestones

Add Git-based deployments, rollback, and off-site database backups with tested restores.
