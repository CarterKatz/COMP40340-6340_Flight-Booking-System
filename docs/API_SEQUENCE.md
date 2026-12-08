# API and transaction sequence

The application connects only to the booking database. That database reads
static flight information from catalog nodes through postgres_fdw. Inventory,
holds, bookings, passengers and idempotency records remain in one local
transaction domain, physically replicated to the standby.

```mermaid
sequenceDiagram
    participant T as Traveler
    participant A as API
    participant P as Booking primary
    participant C as Catalog nodes
    participant S as Booking standby
    T->>A: Search route, date and party size
    A->>P: Find and rank routes with local availability
    P->>C: Indexed airport/date and connection lookups
    C-->>P: Scheduled flight legs
    P-->>A: Up to twenty available itineraries
    A-->>T: 200 search results
    T->>A: Hold itinerary
    A->>P: Begin transaction and validate legs
    P->>C: Read static leg details
    C-->>P: Flight data
    P->>P: Lock inventory in flight ID order
    P->>P: Check live holds and insert sixty-second hold
    P->>S: Stream commit WAL
    S-->>P: Applied WAL acknowledgement
    P-->>A: Commit completed
    A-->>T: 201 hold
    T->>A: Book with hold and idempotency key
    A->>P: Claim key and lock inventory and hold
    alt Same request already recorded
        P-->>A: Saved status and response
    else New valid booking
        P->>P: Update sold seats and save booking and response
        P->>S: Stream commit WAL
        S-->>P: Applied WAL acknowledgement
        P-->>A: Commit completed
    end
    A-->>T: Saved or new booking response
    T->>A: Cancel booking
    A->>P: Lock inventory and booking, release seats once
    P->>S: Stream cancellation commit WAL
    S-->>P: Applied WAL acknowledgement
    P-->>A: Commit completed
    A-->>T: 200 cancelled booking
```

Search results are advisory. Hold creation rechecks inventory while holding
ordered row locks. That is where competing travelers are serialized; a search
does not reserve seats. A declined mock payment releases the hold. Booking,
inventory and the saved idempotent response commit together.

Before failover, `synchronous_commit=remote_apply` and the named standby's `sync`
state are verified. After the old primary is stopped and inspected as fenced,
the standby is promoted. Libpq's multihost `target_session_attrs=read-write`
connection and pool connection checks allow new requests to reach the promoted
node. Unknown booking outcomes are retried with their original keys. The
failover interval runs temporarily with one surviving booking node; no continued
two-copy guarantee is claimed until a new standby has been established.
