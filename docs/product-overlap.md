# Product overlap

## ngrok

ngrok already lets developers [connect a custom domain](https://ngrok.com/docs/gateway/domains/custom-domains) and [run multiple endpoints with one agent](https://ngrok.com/docs/gateway/agent/config/v3). A developer who already manages their apps and only needs public URLs has little reason to switch.

Burrow's proposed advantage is managing several projects on one Mac through the same interface developers use to publish them. For each project, developers should be able to see whether the app started locally, whether its public URL works, and what they can do if either check fails.

### What happens after a reboot?

Imagine Burrow manages an API in Docker and a blog running directly on macOS. After a reboot, the API comes back online. The blog exits because a required environment variable is missing.

1. Burrow shows that the API is reachable at `api.example.com`.
2. The blog's status shows that startup failed and identifies the missing variable from the app's error message.
3. The developer fixes the configuration and retries just the blog. The API stays online throughout.
4. Burrow checks `blog.example.com` over HTTPS before marking the blog live.

This scenario extends the [first milestone](plan.md) to cover partial failure. It assumes Burrow starts both projects. For an externally managed process, Burrow can check reachability, but a port alone gives it no way to restart the app or explain why it exited.
