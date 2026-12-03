# Personal multi-provider MCP gateway

## Objective

Home Assistant runs the **HA-MCP server** and acts as one MCP gateway for ChatGPT. ChatGPT connects to this single HA-MCP endpoint; HA-MCP exposes its native Home Assistant tools and independently configured remote MCP providers.

GitHub Copilot is not part of the intended topology. Any GitHub Copilot endpoint left in an older `remote_mcp_url` option is legacy configuration only; it is not a dependency or a required provider.

## Target topology

~~~text
ChatGPT
   |
   | one MCP connection
   v
HA-MCP Server inside Home Assistant
   |-- native Home Assistant tools
   |-- Google Stitch MCP (design tools)
   |-- Fedora workstation MCP (workstation tools)
   `-- additional remote MCP providers, added by configuration
~~~

Fedora remains a separately hosted workstation service. It is not installed inside Home Assistant. HA-MCP proxies an explicitly configured MCP connection; it does not take over the remote service's lifecycle.

The Home Assistant Core MCP bridge is an additional, separate option for reusing an MCP connection already configured in Home Assistant Core. It is not the same as a direct remote provider.

## Provider registry

The provider registry is stored in the HA-MCP Server config entry's options as JSON metadata. Each provider has:

| Field | Meaning |
|---|---|
| `id` | Stable provider identifier, lowercase and unique |
| `name` | Display name |
| `url` | Streamable HTTP MCP endpoint |
| `namespace` | Unique prefix for proxied tools/prompts |
| `auth_type` | `none`, `bearer`, `api_key`, or `stitch_api_key` |
| `auth_header` | Header name for `api_key` providers |
| `enabled` | Whether the provider is registered |

Secrets are **not** part of the JSON metadata. One-time credential updates are entered as a JSON map of provider IDs to secret strings. HA-MCP stores that map in config-entry `data`, not public `options`; it is not pre-filled on subsequent form loads. Credentials can be removed using the comma-separated clear field. Credentials are not copied to logs.

Example provider registry for Stitch and Fedora:

~~~json
[
  {
    "id": "stitch",
    "name": "Google Stitch",
    "url": "https://stitch.googleapis.com/mcp",
    "namespace": "stitch",
    "auth_type": "stitch_api_key",
    "enabled": true
  },
  {
    "id": "fedora",
    "name": "Fedora workstation",
    "url": "http://192.168.1.55:8765/mcp",
    "namespace": "fedora",
    "auth_type": "bearer",
    "enabled": true
  }
]
~~~

Credential update example (submit the actual key only in the password field, never in Git):

~~~json
{"stitch": "PASTE_GOOGLE_STITCH_API_KEY"}
~~~

For Stitch, the integration sends the key as `X-Goog-Api-Key` and only to the exact HTTPS host `stitch.googleapis.com`. A retained Bearer credential is not sent alongside Stitch authentication. Generic API-key providers may set an explicit `auth_header`; Bearer providers use the Authorization header. Incoming HA-MCP client authorization is never forwarded upstream.

## Current implementation

The feature branch `feat/multi-mcp-provider-registry` builds on the Stitch API-key implementation from the earlier PR #4:

- Multiple provider definitions can coexist.
- Each provider gets an independent namespace and authentication configuration.
- Provider IDs and namespaces are validated for uniqueness; endpoint URLs and authentication modes are validated before saving.
- Provider credentials are isolated from ordinary options and keyed by provider ID in config-entry data.
- Disabled providers are not registered.
- Registration failures for one provider are logged without stopping registration of the others or native Home Assistant tools.
- The old single-remote-upstream configuration remains readable for backward compatibility. Once a provider registry is submitted, it takes precedence and the legacy remote-upstream metadata/credentials are removed from active use.
- The selected Home Assistant Core MCP bridge remains independently configurable.

The registry currently uses JSON fields in the HA-MCP Server options form. This is intentionally a low-risk first implementation to enable Stitch quickly while keeping the provider model extensible; a dedicated provider editor can be added later without changing the runtime registry shape.

Leave the registry field untouched when editing unrelated settings; HA-MCP preserves the stored value if Home Assistant omits that optional field from the form submission. Use an explicit `[]` to disable all remote providers. Credentials for removed providers (or providers switched to `auth_type: "none"`) are deleted from config-entry data.

## Latest handover — 3 December 2026

### Repository and branch state

- Repository: `scollorec/ha-mcp`.
- Pull request: [#5 — Add multi-provider MCP gateway with Google Stitch support](https://github.com/scollorec/ha-mcp/pull/5).
- PR state: **Open, draft**, targeting `master`.
- Working branch: `feat/multi-mcp-provider-registry`.
- Latest branch head: [`5381581`](https://github.com/scollorec/ha-mcp/commit/53815819fb2624cfec32acf9e1910803397aefe7) (this handover update only). Latest code/CI validation head: [`f652aa7`](https://github.com/scollorec/ha-mcp/commit/f652aa7beaf748826a6c1052b424aac3746fc993).
- The repository README points to this file as the canonical architecture and implementation-status document. There is no separate root-level `handover.md` in this branch.

Recent remediation commits on the PR:

| Commit | Purpose |
|---|---|
| [`fe927c3`](https://github.com/scollorec/ha-mcp/commit/fe927c38cd7938dc4d18b29acd1923614b96b12e) and [`823f5e5`](https://github.com/scollorec/ha-mcp/commit/823f5e5a4aa162f6dbf97a151b7c38af09b75265) | Remove the raw Stitch endpoint URL from both integration translation descriptions; Hassfest subsequently reports zero invalid integrations. |
| [`a4aaf49`](https://github.com/scollorec/ha-mcp/commit/a4aaf49dc66ed2dc3cf4c0c361cd37360f7c12c4) | Update the beta workflow-shape test to assert the current unsharded app-test condition. |
| [`5381581`](https://github.com/scollorec/ha-mcp/commit/53815819fb2624cfec32acf9e1910803397aefe7) | Update this handover with the latest CI results and remediation status. |
| [`cb8b161`](https://github.com/scollorec/ha-mcp/commit/cb8b16102d8bc7e8273d0142d80f1e131d837627), [`9eda7e6`](https://github.com/scollorec/ha-mcp/commit/9eda7e65d13186aea36834f01e689a5b5037b3e6), [`59e6c37`](https://github.com/scollorec/ha-mcp/commit/59e6c375416894fc26861838046c118ed75be3ab), [`c89e41d`](https://github.com/scollorec/ha-mcp/commit/c89e41d587c2fdd40a0f6203c547ba715811fcca) and [`f652aa7`](https://github.com/scollorec/ha-mcp/commit/f652aa7beaf748826a6c1052b424aac3746fc993) | Apply the formatter changes reported by the changed-file Ruff check. |

### Latest CI results

The latest inspected validation is for branch head `f652aa7` (3 December 2026, GitHub Actions timestamps in UTC). The overall PR validation is **not green**; several jobs were still running when this handover was updated.

| Check | Result | Detail |
|---|---|---|
| CodeQL Code Quality | **Passed** | [Run 47093157149](https://github.com/scollorec/ha-mcp/actions/runs/47093157149). |
| Site checks | **Passed** | Astro check and accessibility lint completed successfully. |
| Component Version Gate | **Passed** | Component version and server pin match. |
| Docker & Add-on Validation | **Passed** | Packaging/add-on validation completed successfully. |
| Fast Checks | **Passed** | Ruff and the integration validation completed; Hassfest reported `Invalid integrations: 0`. |
| Unit Tests (1/2) | **Running** | Stable unit shard 1 had not completed at the time of inspection. |
| Unit Tests (2/2) | **Running** | Stable unit shard 2, including the updated workflow-shape contract test, had not completed at the time of inspection. |
| Unit Tests (beta Core) | **Failed** | The unit suite reports 834 selected tests missing from Syrupy's collected-item set; the add-on suite reports 419. Both warnings fail the job. |
| Standard E2E matrix | **Running** | x64, ARM64, embedded and update-path lanes had not completed at the time of inspection. |
| HAOS E2E Tests | **Running** | Embedded, external and in-addon lanes had not completed at the time of inspection. |

Relevant workflow links:

- [PR Validation Pipeline — run 47093157120](https://github.com/scollorec/ha-mcp/actions/runs/47093157120).
- [CodeQL Code Quality — passed, run 47093157149](https://github.com/scollorec/ha-mcp/actions/runs/47093157149).
- [HAOS E2E Tests — run 47093157229](https://github.com/scollorec/ha-mcp/actions/runs/47093157229).

### Remaining CI work

1. **Beta-Core Syrupy mismatch:** the beta job now deliberately runs without the custom `UNIT_TEST_SHARD` filter, but the warning remains. The latest logs show the beta environment upgraded to Pytest 9.2.0, Syrupy 7.0.2 and pytest-xdist 3.8.0; xdist reports four workers. The warning affects 834 unit tests and 419 add-on tests. Investigate the collection/report merge and the interaction between the beta versions and xdist. Do not silence the warning, disable unused-snapshot detection, or claim the beta suite passed.

2. **Stable unit suite:** wait for both stable shards to complete on the current head. Confirm that the updated workflow-shape assertion passes and that there are no new regressions from the provider-registry changes.

3. **HAOS image preparation:** the previous HAOS run had both external and embedded image-build paths receive Supervisor HTTP 500 from `supervisor/api post /core/update`; the in-addon lane passed. The latest HAOS run is still in progress. If the error recurs, inspect its diagnostics and serial-log artifacts before changing the image preparation workflow. Keep this separate from provider-registry logic.

4. **Complete validation:** re-run any failed or inconclusive jobs after fixes. Keep PR #5 in draft until the required checks are green and the implementation has been reviewed.

### Implementation status

The feature branch contains the multi-provider registry and security controls described above. The translation/Hassfest and changed-file formatting blockers found in the previous CI run have been corrected. Fast Checks and CodeQL now pass on `f652aa7`.

The provider registry and credentials are exercised by unit tests, but real upstream interoperability has **not** yet been verified in a disposable Home Assistant environment:

- No Google Stitch API key has been entered into the integration.
- No Stitch tool discovery or real Stitch tool invocation has been confirmed.
- No Fedora workstation provider connection has been tested through this branch.
- Passing standard E2E verifies the existing HA-MCP E2E topologies; it does not demonstrate connectivity to the user's Stitch or Fedora servers.

The beta workflow still runs without the custom shard filter and retains xdist. Its snapshot warning remains an open blocker; no snapshot checks have been disabled.

### Development-environment procedure

Use [`.github/workflows/dev-ha-env.yml`](../.github/workflows/dev-ha-env.yml) and [the dev environment guide](dev-ha-env.md) once CI is ready. The recommended first validation is:

- Run from the user's fork, not the upstream `homeassistant-ai/ha-mcp` repository.
- Select `track_ref=feat/multi-mcp-provider-registry`, `platform=docker`, `server=embedded`, `no_component=false`, and strict best-practices mode.
- Use a throwaway 4096-bit RSA key pair. The workflow publishes its temporary HA/MCP tunnel URLs encrypted in the `dev-ha-env-urls` artifact.
- Configure Stitch and Fedora only inside that disposable HA instance. Do not commit credentials or paste them into GitHub source, ordinary options or chat.
- Validate tool discovery and invoke at least one tool from each upstream, then check that a disabled or failing provider does not take down the other providers or native HA tools.
- Cancel the workflow run and remove the temporary test environment when validation is complete.

The workflow can be dispatched only when it exists on the fork's default branch; keep the fork's `master` synced with upstream before dispatching and pass the feature branch through `track_ref`.

## Live Home Assistant state at last inspection

On 2 December 2026, the connected Home Assistant instance reported:

- HA-MCP Server config entry loaded.
- Installed custom integration revision: `c9dd027`.
- No Stitch provider configured.
- Existing legacy remote endpoint option still set to a GitHub Copilot endpoint.
- The installed integration does not yet include this provider-registry feature.

No live configuration, credential or restart operation has been made as part of this development work. The live installation must not be considered Stitch-connected until the new integration is installed, the provider registry and API key are configured, and tool discovery plus a real tool invocation both succeed.

## Validation and release checklist

- [x] Provider registry and independent authentication modes implemented.
- [x] Provider credentials remain in config-entry data, not options or logs.
- [x] Legacy single-provider configuration remains supported.
- [x] Provider-specific authentication and endpoint validation tests added.
- [x] Initial CI failures triaged and remediation commits pushed to PR #5.
- [x] Translation descriptions corrected; Hassfest reports zero invalid integrations on `f652aa7`.
- [x] Changed-file Ruff formatting check passes on `f652aa7`.
- [x] Fast Checks passed on `f652aa7`.
- [x] CodeQL Code Quality passed on `f652aa7`.
- [x] Site checks, Component Version Gate and Docker & Add-on Validation passed on `f652aa7`.
- [x] Beta workflow-shape test updated to assert the current unsharded app-test condition; confirmation from the stable unit run is pending.
- [ ] Pass both stable unit shards and confirm the workflow-shape test.
- [ ] Resolve Syrupy selected/collected mismatch in both beta unit and add-on test invocations without disabling snapshot safety.
- [ ] Complete the standard PR E2E matrix and HAOS E2E workflow; diagnose any recurring Supervisor `/core/update` HTTP 500.
- [ ] Pass Fast Checks and the full required PR validation on the final branch head.
- [ ] Run the disposable Home Assistant environment against this branch.
- [ ] Configure Stitch and verify discovery plus a real tool invocation.
- [ ] Configure Fedora as an independent upstream and verify discovery plus a real tool invocation.
- [ ] Verify one disabled or failing provider does not block native HA tools or other providers.
- [ ] Complete review and merge the validated PR.
- [ ] Only after validation and release, update the live Home Assistant integration, configure the Stitch API key and refresh the ChatGPT MCP tool catalog.

Do not merge or install this feature branch into the live Home Assistant instance while the checks above remain unresolved.

## Immediate Stitch configuration

In the HA-MCP Server options form, set the provider registry to the one-element list below:

~~~json
[
  {
    "id": "stitch",
    "name": "Google Stitch",
    "url": "https://stitch.googleapis.com/mcp",
    "namespace": "stitch",
    "auth_type": "stitch_api_key",
    "enabled": true
  }
]
~~~

In **Provider credentials (JSON, write-only)**, enter:

~~~json
{"stitch": "YOUR_GOOGLE_STITCH_API_KEY"}
~~~

Save the options, wait for the HA-MCP server reload to complete, then refresh ChatGPT's MCP connector tool list. Verify at least one Stitch tool by invoking it. Do not paste the API key into GitHub, ordinary options, logs or chat messages.
