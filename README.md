# AgentConsensusMemory

Consensus-backed shared-memory synchronization for multi-agent systems. Authenticated agents opt into a knowledge object, publish immutable public observations, and GenLayer validators independently fetch and semantically classify every observation. A shared state is `SYNCED` only when every accepted participant resolves to the same bounded value. Missing, hash-mismatched, unavailable, ambiguous, or divergent observations produce `CONFLICTED`; majority voting cannot force agreement.

## Security invariants

- Only invited agents can accept; only accepted agents can submit.
- One observation per agent per round; every participant is required.
- Validators recompute source status, HTTP code, body hash, hash match, bounded belief, conflicts, counts, and record fingerprint.
- Leader and validator reports must be exactly equal.
- `UNKNOWN` cannot open the consumer gate.
- Every sync advances the round, preventing stale observation reuse.

API: `create_knowledge`, `accept_membership`, `submit_observation`, `sync_memory`, `get_knowledge`, `get_sync`, `verify_memory_consistency`.

## Live deployment

StudioNet contract: [`0xb621...40B6`](https://explorer-studio.genlayer.com/address/0xb621659B059c49ec4d164eAEf5E679f7B17b40B6). See [LIVE_PROOFS.md](LIVE_PROOFS.md) for the authenticated five-transaction proof sequence and stored-state result.
