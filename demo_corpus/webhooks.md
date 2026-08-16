# Receiving webhook events

Source: https://docs.stripe.com/webhooks

Reviewed: 2026-08-13

Educational paraphrase; consult the official Stripe page for current implementation details.

A webhook endpoint receives HTTPS event notifications from Stripe. Register a publicly accessible endpoint URL and configure the event types the application needs. After processing an event, return a successful 2xx response promptly to acknowledge receipt.

# Signature verification

Source: https://docs.stripe.com/webhooks/signature

Verify that a webhook came from Stripe using the raw request body, the Stripe-Signature header, and the endpoint's signing secret. Framework middleware must not parse or modify the body before verification; changes to whitespace, encoding, or JSON structure can cause verification to fail.

Signing secrets used by Stripe CLI forwarding and Dashboard-managed endpoints are different even though both begin with `whsec_`. Use the secret belonging to the endpoint that produced the event.

# Retries and acknowledgements

In live mode, Stripe can retry failed webhook deliveries for up to three days using exponential backoff. Sandbox retries occur on a shorter schedule. A manual resend does not cancel the automatic retry schedule.

Webhook processing should be idempotent. Store event processing state so a retried or manually resent event is not applied twice. If an already processed event arrives again, skip its business action and still return a successful response.

# Event ordering

Stripe does not guarantee that webhook events arrive in the order they were created. A handler should not assume a particular sequence. When necessary, retrieve the relevant Stripe objects through the API to reconstruct missing state.

# Recovering undelivered events

Source: https://docs.stripe.com/webhooks/process-undelivered-events

The Events API can list recent events that were not successfully delivered. Filtering by event type and delivery success helps identify work to recover. Processing logic should mark an event as processing or processed to prevent duplication when a recovery job overlaps with automatic retries.

