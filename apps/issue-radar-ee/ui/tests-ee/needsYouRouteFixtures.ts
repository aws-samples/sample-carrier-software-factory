/**
 * The answers of `GET /needs-you` and `GET /needs-you/numbers` as the backend
 * itself gives them: written out from the route's own test setup
 * (`tests/ee/test_ee_needs_you.py`: views 1, 12 and 13 of the mockup, an old cache,
 * no cache) and not edited. `NeedsYou.test.tsx` renders the page on them, so a
 * field the route sends differently from what the page reads fails here. The
 * hand-written `needsYouFixtures.ts` stays for the states the backend's setup does
 * not build and for the screenshots (its times are relative to now).
 */
import type { NeedsYou, NeedsYouNumbers } from '../apps/issue-radar-ee/ee/needsYouApi'

export const LIST1: NeedsYou = {
  "as_of": "2026-11-11T15:06:09Z",
  "counts": {
    "issues": 4,
    "pulls": 2,
    "stopped": 0,
    "total": 6
  },
  "groups": [
    {
      "count": 2,
      "key": "approve",
      "rows": [
        {
          "action": {
            "label_key": "approve",
            "type": "approve"
          },
          "approve": {
            "additions": 14,
            "changed_files": 2,
            "checks": {
              "passed": 6,
              "state": "success",
              "total": 6
            },
            "deletions": 0,
            "head_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "reviews": [],
            "screenshot_urls": [],
            "screenshots": 0,
            "summary": "Adds the version from package.json to the footer, and one test for it.",
            "tier": "tier::1",
            "url": "https://gitlab.stand.test/northwind/storefront/-/merge_requests/58"
          },
          "at": "2026-11-07T23:40:00Z",
          "closes": 129,
          "crew": {
            "id": "c_alpha",
            "name": "Alpha"
          },
          "kind": "approve",
          "reason": "",
          "ref": {
            "number": 58,
            "type": "pull"
          },
          "title": "Show the app version in the footer"
        },
        {
          "action": {
            "label_key": "approve",
            "type": "approve"
          },
          "approve": {
            "additions": 182,
            "changed_files": 5,
            "checks": {
              "passed": 1,
              "state": "success",
              "total": 1
            },
            "deletions": 23,
            "head_sha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            "reviews": [],
            "screenshot_urls": [],
            "screenshots": 0,
            "tier": "tier::2",
            "url": "https://gitlab.stand.test/northwind/storefront/-/merge_requests/61"
          },
          "at": "2026-11-07T23:40:00Z",
          "closes": 126,
          "kind": "approve",
          "reason": "",
          "ref": {
            "number": 61,
            "type": "pull"
          },
          "title": "Retry failed webhook deliveries"
        }
      ]
    },
    {
      "count": 2,
      "key": "answer",
      "rows": [
        {
          "action": {
            "label_key": "answer",
            "target": {
              "number": 131,
              "view": "issue"
            },
            "type": "answer"
          },
          "at": "2026-11-07T22:00:00Z",
          "crew": {
            "id": "c_beta",
            "name": "Beta"
          },
          "kind": "answer",
          "reason": "UTF-8 with a byte order mark, or without?",
          "ref": {
            "number": 131,
            "type": "issue"
          },
          "tier": "tier::2",
          "title": "CSV export drops names with accents"
        },
        {
          "action": {
            "label_key": "set_tier",
            "target": {
              "number": 139,
              "view": "issue"
            },
            "type": "set_tier"
          },
          "at": "2026-11-07T22:00:00Z",
          "kind": "set_tier",
          "reason": "the report has no steps to reproduce",
          "ref": {
            "number": 139,
            "type": "issue"
          },
          "title": "Checkout is slow sometimes"
        }
      ]
    },
    {
      "count": 2,
      "key": "design",
      "rows": [
        {
          "action": {
            "label_key": "design",
            "target": {
              "number": 142,
              "view": "issue"
            },
            "type": "design"
          },
          "at": "2026-11-07T22:00:00Z",
          "kind": "design",
          "reason": "Tier 3: too large to build without a design",
          "ref": {
            "number": 142,
            "type": "issue"
          },
          "tier": "tier::3",
          "title": "Offline mode for the cart"
        },
        {
          "action": {
            "label_key": "design",
            "target": {
              "number": 137,
              "view": "issue"
            },
            "type": "design"
          },
          "at": "2026-11-07T22:00:00Z",
          "kind": "design",
          "reason": "Tier 4: changes how sign-in works, a person decides",
          "ref": {
            "number": 137,
            "type": "issue"
          },
          "tier": "tier::4",
          "title": "Move sessions from cookies to tokens"
        }
      ]
    }
  ],
  "stale": false,
  "tiers": {
    "auto": [
      "tier::1",
      "tier::2",
      "tier:T1",
      "tier:T2"
    ],
    "design": [
      "tier::3",
      "tier::4",
      "tier:T3",
      "tier:T4"
    ],
    "part": null
  },
  "with_crews": [
    129
  ],
  "working": {
    "binding": true,
    "crews": 2,
    "merging": true,
    "setup_done": true,
    "setup_left": 0
  }
}

export const LIST12: NeedsYou = {
  "as_of": "2026-11-11T15:06:09Z",
  "counts": {
    "issues": 0,
    "pulls": 0,
    "stopped": 0,
    "total": 0
  },
  "groups": [],
  "stale": false,
  "tiers": {
    "auto": [
      "tier::1",
      "tier::2",
      "tier:T1",
      "tier:T2"
    ],
    "design": [
      "tier::3",
      "tier::4",
      "tier:T3",
      "tier:T4"
    ],
    "part": null
  },
  "with_crews": [],
  "working": {
    "binding": true,
    "crews": 2,
    "merging": true,
    "setup_done": true,
    "setup_left": 0
  }
}

export const LIST13: NeedsYou = {
  "as_of": "2026-11-11T15:06:09Z",
  "counts": {
    "issues": 0,
    "pulls": 1,
    "stopped": 2,
    "total": 3
  },
  "groups": [
    {
      "count": 2,
      "key": "stopped",
      "rows": [
        {
          "action": {
            "label_key": "replace_token",
            "target": {
              "view": "repo_settings"
            },
            "type": "repair"
          },
          "kind": "account_broken",
          "reason": "The merger's access token expired on Nov 9",
          "ref": null,
          "stopped": {
            "code": "token_expired",
            "consequence": "Approved merge requests are not merged until it is replaced",
            "who": "merger"
          },
          "title": "Merger"
        },
        {
          "action": {
            "label_key": "open_crew",
            "target": {
              "crew": "c_beta",
              "view": "crew"
            },
            "type": "repair"
          },
          "crew": {
            "id": "c_beta",
            "name": "Beta"
          },
          "kind": "crew_paused",
          "reason": "Crew Beta is paused",
          "ref": null,
          "stopped": {
            "code": "crew_paused",
            "consequence": "It could not read its instructions from the main branch: factory/triage-prompt.md is missing",
            "who": {
              "crew": {
                "id": "c_beta",
                "name": "Beta"
              }
            }
          },
          "title": "Crew Beta"
        }
      ]
    },
    {
      "count": 1,
      "key": "approve",
      "rows": [
        {
          "action": {
            "label_key": "open",
            "target": {
              "number": 58,
              "view": "pull"
            },
            "type": "open"
          },
          "at": "2026-11-07T23:40:00Z",
          "checks_state": "success",
          "closes": 129,
          "crew": {
            "id": "c_alpha",
            "name": "Alpha"
          },
          "kind": "approved_blocked",
          "reason": "",
          "ref": {
            "number": 58,
            "type": "pull"
          },
          "title": "Show the app version in the footer"
        }
      ]
    }
  ],
  "headline": "merging_stopped",
  "stale": false,
  "tiers": {
    "auto": [
      "tier::1",
      "tier::2",
      "tier:T1",
      "tier:T2"
    ],
    "design": [
      "tier::3",
      "tier::4",
      "tier:T3",
      "tier:T4"
    ],
    "part": null
  },
  "with_crews": [
    129
  ],
  "working": {
    "binding": true,
    "crews": 1,
    "merging": true,
    "setup_done": false,
    "setup_left": 2
  }
}

export const STALE_CACHE_OLD: NeedsYou = {
  "as_of": "2026-11-11T15:06:09Z",
  "counts": {
    "issues": 0,
    "pulls": 0,
    "stopped": 0,
    "total": 0
  },
  "groups": [],
  "stale": true,
  "stale_reason": "cache_old",
  "tiers": {
    "auto": [
      "tier::1",
      "tier::2",
      "tier:T1",
      "tier:T2"
    ],
    "design": [
      "tier::3",
      "tier::4",
      "tier:T3",
      "tier:T4"
    ],
    "part": null
  },
  "with_crews": [],
  "working": {
    "binding": true,
    "crews": 2,
    "merging": true,
    "setup_done": true,
    "setup_left": 0
  }
}

export const STALE_NO_CACHE: NeedsYou = {
  "as_of": null,
  "counts": {
    "issues": 0,
    "pulls": 0,
    "stopped": 0,
    "total": 0
  },
  "groups": [],
  "stale": true,
  "stale_reason": "no_cache",
  "tiers": {
    "auto": [
      "tier::1",
      "tier::2",
      "tier:T1",
      "tier:T2"
    ],
    "design": [
      "tier::3",
      "tier::4",
      "tier:T3",
      "tier:T4"
    ],
    "part": null
  },
  "with_crews": [],
  "working": {
    "binding": true,
    "crews": 2,
    "merging": true,
    "setup_done": true,
    "setup_left": 0
  }
}

export const NUMBERS1: NeedsYouNumbers = {
  "in_progress": {
    "approved_not_merged": 0,
    "coding": 2,
    "in_review": 1,
    "total": 5,
    "waiting_approval": 2
  },
  "on_its_own": {
    "items": [
      {
        "at": "2026-11-11T12:00:00Z",
        "number": 51,
        "title": "",
        "type": "merged"
      },
      {
        "at": "2026-11-11T11:00:00Z",
        "number": 50,
        "title": "",
        "type": "merged"
      },
      {
        "at": "2026-11-11T10:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 58,
        "title": "Show the app version in the footer",
        "type": "opened"
      },
      {
        "at": "2026-11-11T10:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 61,
        "title": "Retry failed deliveries",
        "type": "opened"
      },
      {
        "at": "2026-11-11T10:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 66,
        "title": "",
        "type": "opened"
      },
      {
        "at": "2026-11-11T08:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 129,
        "title": "Show the app version in the footer",
        "type": "taken"
      },
      {
        "at": "2026-11-11T08:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 140,
        "title": "Sort the invoice table by date",
        "type": "taken"
      },
      {
        "at": "2026-11-11T08:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 126,
        "title": "",
        "type": "taken"
      },
      {
        "at": "2026-11-11T08:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 143,
        "title": "",
        "type": "taken"
      }
    ],
    "merged": 2,
    "opened": 3,
    "since": "2026-11-11",
    "taken": 4
  }
}

export const NUMBERS12: NeedsYouNumbers = {
  "in_progress": {
    "approved_not_merged": 0,
    "coding": 3,
    "in_review": 2,
    "total": 5,
    "waiting_approval": 0
  },
  "on_its_own": {
    "items": [],
    "merged": 0,
    "opened": 0,
    "since": "2026-11-11",
    "taken": 0
  }
}

export const NUMBERS13: NeedsYouNumbers = {
  "in_progress": {
    "approved_not_merged": 1,
    "coding": 1,
    "in_review": 0,
    "total": 2,
    "waiting_approval": 0
  },
  "on_its_own": {
    "items": [
      {
        "at": "2026-11-11T10:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 58,
        "title": "Show the app version in the footer",
        "type": "opened"
      },
      {
        "at": "2026-11-11T08:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 129,
        "title": "Show the app version in the footer",
        "type": "taken"
      }
    ],
    "merged": 0,
    "opened": 1,
    "since": "2026-11-11",
    "taken": 1
  }
}

/** No Approve rows on a guess: merging is on, and nothing has recorded the default branch yet. */
export const DEFAULT_BRANCH_UNKNOWN: NeedsYou = { ...LIST12, stale: true, stale_reason: 'default_branch_unknown' }

/**
 * A factory install (issue #79): the merger is a `command` step that reports in fields.
 * Written out from the setup of `tests/ee/test_ee_merger_report.py`, not edited. FACTORY_*:
 * two changes wait for an approval (`waiting`) and two were merged today (`merged`).
 * SILENT_*: the same repository before its merger reports anything.
 */
export const FACTORY_LIST: NeedsYou = {
  "as_of": "2026-11-12T07:27:03Z",
  "counts": {
    "issues": 0,
    "pulls": 2,
    "stopped": 0,
    "total": 2
  },
  "designs": {},
  "groups": [
    {
      "count": 2,
      "key": "approve",
      "rows": [
        {
          "action": {
            "label_key": "approve",
            "type": "approve"
          },
          "approve": {
            "additions": 41,
            "changed_files": 3,
            "checks": {
              "passed": 0,
              "state": "success",
              "total": 0
            },
            "deletions": 6,
            "head_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "reviews": [],
            "screenshot_urls": [],
            "screenshots": 0,
            "tier": "tier::1",
            "url": "https://gitlab.stand.test/northwind/storefront/-/merge_requests/58"
          },
          "at": "2026-11-07T23:40:00Z",
          "closes": 129,
          "crew": {
            "id": "c_alpha",
            "name": "Alpha"
          },
          "kind": "approve",
          "reason": "",
          "ref": {
            "number": 58,
            "type": "pull"
          },
          "title": "Show the app version in the footer"
        },
        {
          "action": {
            "label_key": "approve",
            "type": "approve"
          },
          "approve": {
            "additions": 88,
            "changed_files": 5,
            "checks": {
              "passed": 0,
              "state": "success",
              "total": 0
            },
            "deletions": 12,
            "head_sha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            "reviews": [],
            "screenshot_urls": [],
            "screenshots": 0,
            "tier": "tier::2",
            "url": "https://gitlab.stand.test/northwind/storefront/-/merge_requests/61"
          },
          "at": "2026-11-07T23:40:00Z",
          "closes": 126,
          "kind": "approve",
          "reason": "",
          "ref": {
            "number": 61,
            "type": "pull"
          },
          "title": "Retry failed webhook deliveries"
        }
      ]
    }
  ],
  "merger_report": "ok",
  "parts": {},
  "stale": false,
  "tiers": {
    "auto": [
      "tier::1",
      "tier::2",
      "tier:T1",
      "tier:T2"
    ],
    "design": [
      "tier::3",
      "tier::4",
      "tier:T3",
      "tier:T4"
    ],
    "part": null
  },
  "with_crews": [
    129
  ],
  "working": {
    "binding": true,
    "crews": 2,
    "merging": true,
    "setup_done": true,
    "setup_left": 0
  }
}

export const FACTORY_NUMBERS: NeedsYouNumbers = {
  "in_progress": {
    "approved_not_merged": 0,
    "coding": 0,
    "in_review": 0,
    "total": 1,
    "waiting_approval": 1
  },
  "merger_report": "ok",
  "on_its_own": {
    "items": [
      {
        "at": "2026-11-12T10:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 58,
        "title": "Show the app version in the footer",
        "type": "opened"
      },
      {
        "at": "2026-11-12T10:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 54,
        "title": "",
        "type": "opened"
      },
      {
        "at": "2026-11-12T10:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 55,
        "title": "",
        "type": "opened"
      },
      {
        "at": "2026-11-12T10:00:00Z",
        "closes": 126,
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 55,
        "title": "Retry failed webhook deliveries",
        "type": "merged"
      },
      {
        "at": "2026-11-12T09:00:00Z",
        "closes": 124,
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 54,
        "title": "",
        "type": "merged"
      },
      {
        "at": "2026-11-12T08:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 129,
        "title": "Footer should show the app version",
        "type": "taken"
      },
      {
        "at": "2026-11-12T08:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 124,
        "title": "",
        "type": "taken"
      },
      {
        "at": "2026-11-12T08:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 126,
        "title": "Retry failed webhook deliveries",
        "type": "taken"
      }
    ],
    "merged": 2,
    "opened": 3,
    "since": "2026-11-12",
    "taken": 3
  }
}

export const SILENT_LIST: NeedsYou = {
  "as_of": "2026-11-12T07:27:03Z",
  "counts": {
    "issues": 0,
    "pulls": 0,
    "stopped": 0,
    "total": 0
  },
  "designs": {},
  "groups": [],
  "merger_report": "none",
  "parts": {},
  "stale": false,
  "tiers": {
    "auto": [
      "tier::1",
      "tier::2",
      "tier:T1",
      "tier:T2"
    ],
    "design": [
      "tier::3",
      "tier::4",
      "tier:T3",
      "tier:T4"
    ],
    "part": null
  },
  "with_crews": [
    129
  ],
  "working": {
    "binding": true,
    "crews": 2,
    "merging": true,
    "setup_done": true,
    "setup_left": 0
  }
}

export const SILENT_NUMBERS: NeedsYouNumbers = {
  "in_progress": {
    "approved_not_merged": 0,
    "coding": 0,
    "in_review": 0,
    "total": 1,
    "waiting_approval": 1
  },
  "merger_report": "none",
  "on_its_own": {
    "items": [
      {
        "at": "2026-11-12T10:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 58,
        "title": "Show the app version in the footer",
        "type": "opened"
      },
      {
        "at": "2026-11-12T10:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 54,
        "title": "",
        "type": "opened"
      },
      {
        "at": "2026-11-12T10:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 55,
        "title": "",
        "type": "opened"
      },
      {
        "at": "2026-11-12T08:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 129,
        "title": "Footer should show the app version",
        "type": "taken"
      },
      {
        "at": "2026-11-12T08:00:00Z",
        "crew": {
          "id": "c_alpha",
          "name": "Alpha"
        },
        "number": 124,
        "title": "",
        "type": "taken"
      },
      {
        "at": "2026-11-12T08:00:00Z",
        "crew": {
          "id": "c_beta",
          "name": "Beta"
        },
        "number": 126,
        "title": "Retry failed webhook deliveries",
        "type": "taken"
      }
    ],
    "merged": 0,
    "opened": 3,
    "since": "2026-11-12",
    "taken": 3
  }
}
