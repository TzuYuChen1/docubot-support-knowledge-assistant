# Checkout Sessions overview

Source: https://docs.stripe.com/payments/checkout-sessions

Reviewed: 2026-08-13

Educational paraphrase; consult the official Stripe page for current implementation details.

The Checkout Sessions API manages a complete checkout lifecycle and is Stripe's recommended starting point for most payment integrations. It includes support for common checkout needs such as tax calculation, discounts, shipping, subscriptions, and currency-related features, reducing the amount of custom application code.

# User-interface options

A Checkout Session can support a Stripe-hosted payment page, an embedded payment form, or a custom interface built with Stripe Elements. A hosted page redirects the customer to Stripe and then returns them to the merchant site. An embedded form keeps the payment experience within the merchant's site.

# Managed checkout state

Checkout Sessions track checkout state and expiration and handle customer actions such as 3D Secure authentication. A session also helps prevent duplicate charges by managing the checkout lifecycle.

Create the Checkout Session on the server. Depending on the selected UI, the client either redirects to the hosted page or uses the session's client secret with supported client components.

# Checkout Sessions versus PaymentIntents

Source: https://docs.stripe.com/payments/checkout-sessions-and-payment-intents-comparison

Checkout Sessions cover most standard and complex checkout flows with less code. They provide built-in handling for features such as tax, discounts, subscriptions, shipping costs, address collection, order summaries, and session expiration.

PaymentIntents are a lower-level option for teams that need to control the payment flow and implement checkout features themselves. Choose PaymentIntents when that additional control is worth the extra development and maintenance. Checkout Sessions are generally the better default for a typical integration.

# Checkout metadata

Metadata can attach an internal identifier such as an order ID to a Checkout Session. This information is available in the Dashboard and reports and helps connect Stripe activity with the merchant's own records.

