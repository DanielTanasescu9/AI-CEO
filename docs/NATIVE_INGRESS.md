# Provider-authenticated channel input

This optional the extension receives bounded text directly from Telegram,
Slack, WhatsApp and Discord. It authenticates the provider transport and checks
the configured account, contact and channel before storing a receipt. The owner
then reviews the exact quotation in the existing Conversation Engine. Inbound
text cannot impersonate the owner, grant tool permission, approve a protected
action, start inference, or send a reply.

The existing authenticated normalized relay remains available, including email.
Email has no new native IMAP/SMTP inbound service in this extension. Native
Discord input means a fixed HTTP interaction command; it does not claim a Discord
Gateway connection or general channel-history subscription. Attachments and
rich message formats are unsupported. Live provider-account qualification must
be performed by the installer; local cryptographic/API tests are not that proof.

## Configuration

First configure an ordinary channel and its private transport binding following
[CHANNELS.md](CHANNELS.md). Native input can be paired with either
the native outbound adapter or the existing relay outbound adapter. Callback
authentication does not contact the outbound endpoint or resolve its DNS name.

Use exact immutable provider IDs in the channel's `sender`, `peer` and `thread`:

| Kind | `sender` | `peer` | `thread` |
|---|---|---|---|
| Telegram | Bot's numeric user ID | Accepted human user's numeric ID | Exact chat ID, including a negative group ID where applicable |
| Slack | App ID | Accepted user ID | Exact channel/DM ID |
| WhatsApp | Business phone-number ID | Accepted recipient phone ID | Same recipient phone ID |
| Discord | Application ID | Accepted guild member's user ID | Exact guild channel ID |

The single-contact scope is deliberate. This endpoint is not an account-wide
multi-contact dispatcher. Provider events for another configured account,
contact or channel are rejected. Installers with a broader provider event stream
must use an authenticated relay to perform explicit routing to the appropriate
binding. A group-channel outbound send goes to that configured group; its scope
does not narrow to the accepted individual contact.

Set `AI_CEO_CHANNEL_INGRESS_BINDINGS` privately in the API process. It is a JSON
object keyed by the exact channel UUID. Each entry has these common keys and
only the provider-specific keys shown in the following table:

```json
{
  "CHANNEL_UUID": {
    "contract_hash": "EXACT_CHANNEL_CONTRACT_SHA256",
    "version": "ingress-0001",
    "verify_env": "AI_CEO_APP_SECRET_CHANNEL_INGRESS",
    "expires_at": "YOUR_SHORT_EXPIRY_IN_ISO8601_WITH_TIME_ZONE",
    "bot_id": "YOUR_TELEGRAM_BOT_ID"
  }
}
```

This is a configuration shape, not usable credentials. Replace the placeholders
with your channel's real identifiers and a short expiry. The version has 8–100
characters from letters, digits, dots, underscores, colons and hyphens. The
fingerprint includes the exact contract, all configured provider IDs, version,
expiry and proof of the current key material. Editing configuration or rotating
keys invalidates prior inbound context before its next model dispatch or reuse.

| Kind | Additional keys | Value in `verify_env` |
|---|---|---|
| Telegram | `bot_id` | A separately generated webhook secret, 32–256 characters from letters, digits, `_` and `-` |
| Slack | `app_id`, `team_id` | The app's signing secret |
| WhatsApp | `waba_id`, `phone_number_id`, `challenge_env` | The Meta app secret |
| Discord | `application_id`, `guild_id` | The application's 64-character hexadecimal Ed25519 **public** key |

The environment-reference prefix must be `AI_CEO_APP_SECRET_CHANNEL_` even for
the Discord public key. Keys and Meta's separate verification token must be
distinct from each other and from the channel's send and relay-callback secrets.
Non-Discord keys require 32–2048 printable ASCII characters; Telegram uses the
more restrictive format above. `challenge_env` references a separately generated
Meta verification token. None of these values is entered through the owner UI,
returned by channel inspection, stored in receipt text, or forwarded to a model.

For Discord, install the optional signature-verification dependency:

```bash
python -m pip install -r requirements-channels.txt
```

The other adapters use the Python standard library for authentication. A missing
Discord cryptography library fails closed and is shown as unconfigured in channel
inspection; unrelated channels retain their existing behavior.

Expose `https://YOUR_HOST/api/channels/CHANNEL_UUID/native-callback` through the
installer's HTTPS reverse proxy. Provider verification handshakes can run while
the channel is disabled, so setup does not require premature consent. New text
requires an enabled, unexpired channel and active authorized conversation.
Configure the proxy to bound bodies and avoid logging credential-bearing request
headers. Meta puts its verification token in the GET query by protocol: redact
`hub.verify_token` in proxy/access logs. Included Uvicorn and HTTPX filters redact
that query parameter locally; they cannot configure an external proxy for you.

## Telegram

Register the exact callback URL with the bot's `setWebhook` operation and supply
the configured `verify_env` value as `secret_token`. Subscribe to `message` updates.
The API compares `X-Telegram-Bot-Api-Secret-Token` in constant time, then checks
numeric chat/user IDs and accepts human text only. The configured bot ID must
match the token's bot ID when using native outbound.

Telegram provides a shared webhook secret, not a cryptographic body signature.
Receipts identify that mechanism as `telegram_secret_header`. HTTPS and private
key handling remain necessary. Stable `update_id` receipts prevent repeat
admission. Edited updates and non-text content are ignored. Bot, anonymous
channel, forwarded and topic messages are rejected because their identities or
thread semantics differ from the supported binding. Plain group/DM text from the
exact accepted person works; topic-aware bindings are not implemented.

## Slack

Configure the app's Events API request URL and subscribe to the appropriate
message events for the exact channel/DM. The app verifies HMAC-SHA256 over the
original `v0:timestamp:raw_body` and accepts timestamps within five minutes.
Signed URL-verification challenges are supported. Events must match the configured
app ID, workspace/team ID, user and channel. Edited, deleted and bot subtypes are
ignored; nested thread replies are rejected because this binding specifies a
channel, not a Slack thread timestamp. The provider's stable `event_id` identifies
the receipt. No OAuth installer or account-wide event discovery is implied.

## WhatsApp

Configure Meta's webhook verification token using the private `challenge_env`
value. `GET` accepts exactly `hub.mode=subscribe`, that matching token, and a
numeric `hub.challenge`, returning the challenge as plain text. The `POST` route
verifies `X-Hub-Signature-256` over the original raw body using the app secret.
This is separate from the token used for GET verification.

Only the `whatsapp_business_account` object's `messages` changes are accepted.
Business account, phone-number ID and contact must match. Text messages become
reviewable receipts. Media and unsupported change fields are ignored. A request
can carry at most 20 supported events within the 16,000-byte body limit. Every
event is decoded and its scope/reference validated before the first is admitted.
Receipts commit individually; a later state conflict may require a provider
retry, which returns existing receipt IDs for the already admitted events.

`delivered`, `read` and `failed` statuses must match exactly one accepted outbound
receipt in the same channel by hashed provider message ID. A status arriving
before outbound acknowledgement settlement returns a retryable conflict rather
than inventing delivery. `sent` notifications add no delivery claim. The existing
receipt state machine prevents contradictory/regressive status changes. These
statuses are authenticated **provider reports**; AI-CEO does not independently
observe the person's device or whether a person actually read a message.

## Discord

Configure the application's Interactions Endpoint URL and its public key. The
route verifies Ed25519 over the signature timestamp followed by the exact body,
with a five-minute timestamp window. Authenticated PING produces PONG. This
adapter accepts a guild slash command with this registration shape:

```json
{
  "name": "aiceo",
  "description": "Submit text for AI-CEO owner review",
  "type": 1,
  "options": [
    {"name": "text", "description": "Text to submit", "type": 3, "required": true, "max_length": 1800}
  ]
}
```

Register that command through the installer's authorized Discord configuration.
Application, guild, channel and human user IDs must all match the binding. The
interaction ID supplies stable deduplication. The endpoint returns a fixed
ephemeral acknowledgement with mentions disabled. It discards the interaction
token and never uses it for later outbound work. Other commands, DMs, components,
modals and general Gateway events are outside this adapter's declared scope.

## Consent, provenance and recovery

Exact standalone `STOP`, `unsubscribe` or `/stop`, ignoring letter case and
surrounding whitespace, becomes a contact opt-out. This disables bindings and
cancels pending sends for the same provider/account/contact in its workspace.
Authenticated consent withdrawal can be recorded even after conversation
closure or channel expiry while the operator's private ingress binding remains
valid. It never starts inference. Opt-out is terminal under the existing contact
policy; it cannot be cleared by another incoming text.

Native receipts retain the authentication mechanism, configuration fingerprint,
request SHA-256 and a canonical per-event digest. The per-event digest makes
duplicate handling stable when a provider re-encodes JSON or re-batches an event;
changing the same event's supported meaning produces a conflict. Meta and
Telegram do not provide the Slack-style signed request timestamp: their durable
provider event IDs and exact account/secret scope prevent duplicate admission.
Provider request data is authenticated before JSON parsing, bounded to 16,000
bytes, and checked for duplicate JSON keys. Secrets appearing in normalized
message content are rejected. Credential checks, consent, classification,
existing receipt limits, source redaction and protected outbound approvals remain
authoritative. No automatic retry of an uncertain outbound action is introduced.

## Validation and primary references

Run `python -m pytest -q tests/test_milestone29_ingress.py` with the pinned project
test requirements and optional channel requirements installed. Tests use actual
HMAC and Ed25519 verification, the application API/database, canonical worker
revocation checks and a local outbound HTTP fixture. Consult the canonical master
handover and evidence for exact executed results and target-environment gaps.

Provider contracts consulted on 2026-11-26:

- [Telegram Bot API: setWebhook and Update](https://core.telegram.org/bots/api#setwebhook)
- [Slack: Verifying requests](https://docs.slack.dev/authentication/verifying-requests-from-slack/)
- [Slack: Events API](https://docs.slack.dev/apis/events-api/)
- [Meta: Webhook verification and signatures](https://developers.facebook.com/docs/graph-api/webhooks/getting-started)
- [WhatsApp: messages webhook reference](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages)
- [Discord: interaction endpoint security](https://docs.discord.com/developers/interactions/overview)
- [Discord: interaction payload and response contracts](https://docs.discord.com/developers/interactions/receiving-and-responding)
