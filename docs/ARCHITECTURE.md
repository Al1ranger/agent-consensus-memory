# Architecture

Each object fixes a topic, bounded states, and 2–8 authenticated participants. Every participant accepts membership and submits one hashed public observation per round. Validators independently fetch and classify all evidence. Exact report equality is required. Unanimous known beliefs yield `SYNCED`; every other result yields `CONFLICTED`.
