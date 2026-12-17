# Payments Team: Card Dispute Handling

> Fictional demo document for ExpertBridge AI. It does not describe a real company. Shared only with the Payments team.

Use this guide when a customer's bank disputes a card payment.

## Deadlines

We have 7 calendar days to respond to a new card dispute. The deadline is shown in the dispute queue of the payments console. A dispute that is not answered in time is lost automatically.

## Evidence to collect

1. The order record, with the delivery confirmation.
2. The customer's sign-in history for the day of the payment.
3. Any messages with the customer about the order.

Never attach full card numbers or passwords to a dispute. The console masks card numbers for you.

## Who decides

A dispute above 500 euros needs a second review by the Payments team lead before it is submitted. Below that amount, the developer on dispute duty submits it.

## Common mistakes

- Answering with evidence for a different order with the same customer.
- Waiting for the customer to reply before collecting the evidence.
- Refunding the customer while the dispute is still open, which pays them twice.
