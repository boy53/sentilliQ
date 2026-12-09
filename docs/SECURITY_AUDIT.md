# Security audit and release gates

The [repository audit](PROJECT_AUDIT.md) records code paths, impact and remediation.
The highest-priority findings are shared analysis records without ownership checks,
connection-time outbound target enforcement, and isolation of long-running analysis work.
Keep staging private with synthetic or authorized data until these gates pass.

This pass extends rate limiting to claim verification and relies on the ASGI peer set
by a trusted proxy configuration. Verify permitted proxy ranges and forwarding behavior
in the chosen host. Each API process enforces its own quota. Configure a shared
ingress limit before operating multiple replicas.

The live smoke test exposed outbound query text in HTTP client logs. The runtime now
keeps HTTPX and HTTPCore at warning or higher, preserves sanitized application-provider
warnings, and uses structured access logs without inbound query strings in the project
launch commands. Inference failures report the failure type without filesystem paths.
Treat earlier logs as sensitive because external query parameters can contain claims
and provider keys. Review existing restricted log storage and rotate any affected keys
through the operator's secret-management process.

Existing checks cover file signatures, upload bounds, UUID paths, origin configuration,
and URL address classes. SQLAlchemy handles bound data parameters. Deployment verification
still needs network egress controls, media sandboxing, dependency audits, workspace-scoped
search and cache, upload authorization, and retention policy. See the [test report](TEST_REPORT.md).

The original frontend lockfile produced 10 npm advisory findings. The updated candidate
lockfile installed cleanly on Node 24, passed the UI suite, and reported zero findings.
CI now checks high and critical frontend advisories. The local Python audit reported
12 advisories, all on pip 25.0.1. The local environment was upgraded to pip 26.3
after that version returned zero findings in an isolated package audit. Setup and
build paths now update pip before resolving dependencies. Verify the resolved
environment and base image again in staging.
