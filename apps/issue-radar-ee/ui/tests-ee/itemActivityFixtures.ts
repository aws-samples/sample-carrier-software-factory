/**
 * #711: the answer of `GET /activity` the issue and merge request pages read, written from the
 * backend's own answer (`tests/ee/test_ee_should.py`, `item_scenario`). That test fails when the
 * two differ; write the scenario's answer here again rather than editing this by hand.
 */
export const ITEM_ACTIVITY = {
  "last": {
    "check": {
      "at": "2026-12-11T21:48:00Z",
      "ok": true,
      "text": "northwind-storefront: ok"
    },
    "merger": {
      "at": "2026-12-11T21:47:00Z",
      "ok": true,
      "text": "0 merged, 1 waiting"
    },
    "step": {
      "at": "2026-12-11T21:46:00Z",
      "ok": true,
      "text": "northwind-storefront merger: ok"
    },
    "wake": {
      "at": "2026-12-11T21:45:00Z",
      "ok": true,
      "text": ""
    },
    "watcher": {
      "at": "2026-12-11T21:44:00Z",
      "ok": true,
      "text": "northwind/storefront: ok"
    }
  },
  "open": [
    {
      "binding": "northwind-storefront",
      "event": "cannot",
      "kind": "issue",
      "number": 136,
      "process": "check",
      "reason": "no_crew_covers",
      "seen_at": "2026-12-11T21:43:00Z",
      "since": "2026-12-11T21:43:00Z",
      "text": "No crew takes this: no scope covers `tier::2`."
    },
    {
      "binding": "northwind-storefront",
      "event": "cannot",
      "kind": "issue",
      "number": 131,
      "process": "check",
      "reason": "waiting",
      "seen_at": "2026-12-11T21:42:00Z",
      "since": "2026-12-11T21:42:00Z",
      "text": "Waiting: Cigar is at its limit of 3, Butterfly is in a turn."
    },
    {
      "binding": "northwind-storefront",
      "event": "not_merged",
      "kind": "mr",
      "number": 58,
      "process": "merger",
      "reason": "no_human_approval_on_the_head_commit",
      "seen_at": "2026-12-11T21:40:00Z",
      "since": "2026-12-11T21:40:00Z",
      "text": "!58 not merged: no human approval on the head commit"
    }
  ],
  "repos": {
    "northwind-storefront": {
      "host": "gitlab.example.com",
      "owner": "northwind",
      "provider": "gitlab",
      "repo": "storefront"
    }
  },
  "rows": [
    {
      "at": "2026-12-11T21:43:00Z",
      "binding": "northwind-storefront",
      "event": "cannot",
      "kind": "issue",
      "number": 136,
      "process": "check",
      "reason": "no_crew_covers",
      "text": "No crew takes this: no scope covers `tier::2`."
    },
    {
      "at": "2026-12-11T21:42:00Z",
      "binding": "northwind-storefront",
      "event": "cannot",
      "kind": "issue",
      "number": 131,
      "process": "check",
      "reason": "waiting",
      "text": "Waiting: Cigar is at its limit of 3, Butterfly is in a turn."
    },
    {
      "at": "2026-12-11T21:41:00Z",
      "binding": "northwind-storefront",
      "crew_id": "c_cigar",
      "event": "woken",
      "kind": "issue",
      "number": 140,
      "process": "wake",
      "reason": "started",
      "text": "woken (#140 scope-label): turn started"
    },
    {
      "at": "2026-12-11T21:40:00Z",
      "binding": "northwind-storefront",
      "event": "not_merged",
      "kind": "mr",
      "number": 58,
      "process": "merger",
      "reason": "no_human_approval_on_the_head_commit",
      "text": "!58 not merged: no human approval on the head commit"
    }
  ]
}
