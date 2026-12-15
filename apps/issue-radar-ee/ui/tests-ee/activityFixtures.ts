/**
 * #710: the answer of `GET /activity` after a short evening on one repository, written from the
 * backend's own answer (`tests/ee/test_ee_activity.py`, `scenario`). That test fails when the two
 * differ; write the scenario's answer here again rather than editing this by hand.
 */
export const ACTIVITY = {
  "last": {
    "check": null,
    "merger": {
      "at": "2026-12-11T21:52:00Z",
      "ok": true,
      "text": "1 merged, 1 waiting"
    },
    "step": {
      "at": "2026-12-11T21:51:00Z",
      "ok": true,
      "text": "northwind-storefront merger: ok"
    },
    "wake": {
      "at": "2026-12-11T21:50:00Z",
      "ok": true,
      "text": ""
    },
    "watcher": {
      "at": "2026-12-11T21:49:00Z",
      "ok": true,
      "text": "northwind/storefront: ok"
    }
  },
  "open": [
    {
      "binding": "northwind-storefront",
      "crew_id": "c_gamma",
      "event": "wake_refused",
      "process": "wake",
      "reason": "not_run_here",
      "seen_at": "2026-12-11T21:45:00Z",
      "since": "2026-12-11T21:45:00Z",
      "text": "wake refused: this gateway does not run crew Gamma (signal)"
    },
    {
      "binding": "northwind-storefront",
      "crew_id": "c_beta",
      "event": "wake_dropped",
      "kind": "issue",
      "number": 140,
      "process": "wake",
      "reason": "mid_turn",
      "seen_at": "2026-12-11T21:44:00Z",
      "since": "2026-12-11T21:44:00Z",
      "text": "wake dropped: the crew is in a turn (#140 pr-comment)"
    },
    {
      "binding": "northwind-storefront",
      "event": "step_run",
      "process": "step",
      "reason": "ok",
      "ref": "r_20261211_2142",
      "seen_at": "2026-12-11T21:42:00Z",
      "since": "2026-12-11T21:42:00Z",
      "text": "merger: ok"
    },
    {
      "binding": "northwind-storefront",
      "event": "not_merged",
      "kind": "mr",
      "number": 58,
      "process": "merger",
      "reason": "draft",
      "seen_at": "2026-12-11T21:48:00Z",
      "since": "2026-12-11T21:41:00Z",
      "text": "!58 not merged: draft"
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
      "at": "2026-12-11T21:47:00Z",
      "binding": "northwind-storefront",
      "event": "merged",
      "kind": "mr",
      "number": 61,
      "process": "merger",
      "text": "!61 merged (approved by maria.keller)"
    },
    {
      "at": "2026-12-11T21:46:00Z",
      "binding": "northwind-storefront",
      "event": "pass_recovered",
      "process": "watcher",
      "reason": "crew_sweep",
      "since": "2026-12-11T21:40:00Z",
      "text": "northwind/storefront: the pass works again"
    },
    {
      "at": "2026-12-11T21:45:00Z",
      "binding": "northwind-storefront",
      "crew_id": "c_gamma",
      "event": "wake_refused",
      "process": "wake",
      "reason": "not_run_here",
      "text": "wake refused: this gateway does not run crew Gamma (signal)"
    },
    {
      "at": "2026-12-11T21:44:00Z",
      "binding": "northwind-storefront",
      "crew_id": "c_beta",
      "event": "wake_dropped",
      "kind": "issue",
      "number": 140,
      "process": "wake",
      "reason": "mid_turn",
      "text": "wake dropped: the crew is in a turn (#140 pr-comment)"
    },
    {
      "at": "2026-12-11T21:43:00Z",
      "binding": "northwind-storefront",
      "crew_id": "c_alpha",
      "event": "woken",
      "kind": "issue",
      "number": 131,
      "process": "wake",
      "reason": "started",
      "text": "woken (#131 ci-changed): turn started"
    },
    {
      "at": "2026-12-11T21:42:00Z",
      "binding": "northwind-storefront",
      "event": "step_run",
      "process": "step",
      "reason": "ok",
      "ref": "r_20261211_2142",
      "text": "merger: ok"
    },
    {
      "at": "2026-12-11T21:41:00Z",
      "binding": "northwind-storefront",
      "event": "not_merged",
      "kind": "mr",
      "number": 58,
      "process": "merger",
      "reason": "draft",
      "text": "!58 not merged: draft"
    },
    {
      "at": "2026-12-11T21:40:00Z",
      "binding": "northwind-storefront",
      "event": "pass_failed",
      "process": "watcher",
      "reason": "crew_sweep",
      "text": "northwind/storefront: the crew sweep part of the pass failed"
    }
  ]
}
