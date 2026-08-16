# PaymentIntents overview

Source: https://docs.stripe.com/payments/payment-intents

Reviewed: 2026-08-13

Educational paraphrase; consult the official Stripe page for current implementation details.

A PaymentIntent represents the lifecycle of one payment. A typical integration creates one PaymentIntent for each shopping cart or customer session. It records the amount, currency, supported payment methods, and state of the payment. Create it on the server, and send only its client secret—not the entire object—to the client.

# Creation and reuse

Create a PaymentIntent when the amount becomes known, often when checkout begins. If the amount changes, update the same PaymentIntent. If checkout is interrupted and later resumes, reuse the existing object when practical so its state retains the history of attempts for that cart or session.

Use an idempotency key when creating a PaymentIntent to avoid accidentally creating duplicates for the same purchase. A cart or customer-session identifier is a practical basis for that key.

# Payment lifecycle

Source: https://docs.stripe.com/payments/paymentintents/lifecycle

A new PaymentIntent can require a payment method and then confirmation. If additional customer authentication such as 3D Secure is needed, its state can require action. Asynchronous methods can enter processing, while a successful completed payment reaches succeeded. A failed attempt can return to requires payment method so another attempt can be made.

When authorization and capture are separate, a PaymentIntent can require capture. A succeeded PaymentIntent means the payment flow is complete and the merchant can fulfill the order. Refunds are handled separately through Stripe's Refunds API.

# Metadata and sensitive information

Metadata can associate a business identifier such as an internal order ID with a PaymentIntent. It is visible in the Stripe Dashboard and reports and can help reconciliation. Metadata does not determine whether a payment is approved, declined, or blocked by fraud controls.

Do not place sensitive personal information or card details in PaymentIntent metadata or descriptions.

# PaymentIntent versus SetupIntent

Source: https://docs.stripe.com/payments/setup-intents

Use a PaymentIntent to collect money now. Use a SetupIntent to save and prepare a payment method for possible future use without creating a charge. Saving a method for later use requires the customer's permission and compliance with applicable rules. The intended on-session or off-session usage affects how Stripe prepares the payment method and may influence later authentication requirements.

