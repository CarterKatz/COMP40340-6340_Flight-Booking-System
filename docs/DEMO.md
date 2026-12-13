# Demonstration operator notes

Use the final README to start the Project 3 airline on port 18081. Confirm health
with the documented bearer key, then start the existing Gradio UI with
`FLIGHT_API_URL=http://localhost:18081`. The UI defaults to BOI–JFK on 2027-03-15.

## Live UI sequence

1. Search for one traveler. Explain that legs can come from different catalog
   nodes while availability comes from local booking inventory.
2. Select an itinerary, enter a demo passenger name, and click **Hold seats and
   book**. This UI combines those two API calls; it does not expose a separate
   hold-only screen.
3. Show the returned booking ID and confirmed status.
4. Cancel the booking and show the cancelled status. Do not run graded tests on
   this same airline at the same time: Flight Control audits its own ledger.

The existing UI was verified against the isolated scale lab on port 18080.
Screenshots are saved in `docs/figures/ui-search.jpg`, `ui-booked.jpg` and
`ui-cancelled.jpg`. Its one test booking was cancelled and only those owned test
records were removed; the production and graded-test laboratories were untouched.

## Explain the measurements

- Use `catalog-comparison.png`: identical responses, one node approximately
  97 searches/s and two approximately 73 for this warm-cache workload. The extra
  remote work is a plausible overhead; the experiment does not isolate every
  cause or demonstrate scaling at larger sizes.
- Show one coordinator and one node plan from the archived JSON. Connection
  time bounds are sent to the remote lookup and node indexes are present.
- Use the final A/B and recovery charts only after their measured JSON exists.
  Do not substitute the application restart test for a primary failure test.
- In the recovery result, show the synchronous state before failure, the fenced
  primary, promotion timestamp, first fresh booking acknowledgement and the
  reconciliation count of lost confirmations. Distinguish uncertain requests
  that were replayed from acknowledged bookings that had to survive.

The host-side Project 3 run scored 0.50 on rush and 1.00 on last-seat, restart and
audit. Its audit had 1,862/1,862 correct travelers. Final paired Linux-client
results are separate and should be explained using their own saved metadata.

## Keep the demonstration predictable

Use generated 2027 dates, a known route and mock payment token. Do not reset an
airline while someone is using it. Run the failure script on its own fresh
recovery project, not on the live demo or preserved baseline. The recovery script
retains stopped volumes and leaves the normal airline available.

These are operator notes, not a claim of compliance with any unseen Canvas
presentation rubric. Confirm the team's allotted presentation length and roles.
