/**
 * #711: the answer of `GET /needs-you` with "Merges here" and "Triages here" on and nothing merging
 * or triaging, written from the backend's own answer (`tests/ee/test_ee_needs_you.py`,
 * `role_idle_answer`). That test fails when the two differ; write the answer here again rather
 * than editing this by hand.
 */
export const NEEDS_YOU_ROLE_IDLE = {
  "as_of": "2026-12-11T21:50:00Z",
  "counts": {
    "fix": 0,
    "issues": 0,
    "pulls": 0,
    "route": 0,
    "stopped": 2,
    "total": 2
  },
  "designs": {},
  "groups": [
    {
      "count": 2,
      "key": "stopped",
      "rows": [
        {
          "action": {
            "label_key": "open_settings",
            "target": {
              "view": "repo_settings"
            },
            "type": "repair"
          },
          "kind": "role_idle",
          "reason": "Merging is on here and nothing merges: the app's shims are not installed on this gateway (see the Setup page), so no step runs",
          "ref": null,
          "stopped": {
            "code": "merging_shims_down",
            "consequence": "Nothing merges in this repository until a merger runs for it",
            "who": "merger"
          },
          "title": "Merger"
        },
        {
          "action": {
            "label_key": "open_settings",
            "target": {
              "view": "repo_settings"
            },
            "type": "repair"
          },
          "kind": "role_idle",
          "reason": "Triage is on here and nothing is triaged: no crew with the role triager exists for this repository",
          "ref": null,
          "stopped": {
            "code": "triage_no_crew",
            "consequence": "No issue is triaged until a triage crew runs for it",
            "who": "triager"
          },
          "title": "Triager"
        }
      ]
    }
  ],
  "headline": "merging_stopped",
  "merger_report": "no_runs",
  "parts": {},
  "scope_label": null,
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
    "crews": 0,
    "merging": true,
    "setup_done": true,
    "setup_left": 0
  }
}
