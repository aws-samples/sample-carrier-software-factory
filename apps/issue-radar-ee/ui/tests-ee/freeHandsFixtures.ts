/**
 * #512: `GET /crews/coverage` as the route answers it for the gateway of the issue's mockup
 * (2026-11-28), recorded from `ee_coverage.build` on that gateway's crews and open issues
 * (`tests/ee/test_ee_coverage.py`, `MOCKUP_CREWS` and `MOCKUP_ISSUES`).
 */
import type { Coverage } from '../apps/issue-radar-ee/ee/coverageApi'

export const MOCKUP_COVERAGE: Coverage = {
  "gateway": {"name": "kirocrew-factory", "stopped": false},
  "crews_running": 10,
  "crews_total": 11,
  "slots": {"free": 28, "total": 30},
  "default_family": "tier::",
  "cuts": [
    {"family": "tier::", "rows": [
      {"kind": "label", "label": "tier::2", "waiting": 1, "in_progress": 1, "no_crew": 0, "also_needs": ["factory"], "crews": ["Fireworks", "Grus", "Cigar"], "notes": [{"kind": "without", "labels": ["factory"], "crews": ["Cigar"]}, {"kind": "with", "labels": ["factory::urgent"], "crews": ["Carina"]}], "slots": {"free": 8, "total": 9}, "verdict": "hands_free"},
      {"kind": "label", "label": "tier::3", "waiting": 0, "in_progress": 0, "no_crew": 15, "also_needs": ["factory", "factory::urgent"], "crews": ["Cigar"], "notes": [], "slots": {"free": 3, "total": 3}, "verdict": "only_extra"},
      {"kind": "label", "label": "tier::4", "waiting": 0, "in_progress": 0, "no_crew": 3, "also_needs": ["factory", "factory::urgent"], "crews": ["Carina", "Cigar"], "notes": [], "slots": {"free": 6, "total": 6}, "verdict": "only_extra"},
      {"kind": "label", "label": "tier::5", "waiting": 0, "in_progress": 0, "no_crew": 0, "also_needs": ["factory"], "crews": ["Draco", "Cocoon"], "notes": [{"kind": "with", "labels": ["factory::urgent"], "crews": ["Carina", "Cigar"]}], "slots": {"free": 6, "total": 6}, "verdict": "hands_free"},
      {"kind": "none", "family": "tier::", "waiting": 0, "in_progress": 0, "no_crew": 39, "also_needs": ["factory", "factory::urgent"], "crews": ["Carina", "Cigar"], "notes": [], "slots": {"free": 6, "total": 6}, "verdict": "only_extra"},
      {"kind": "own", "labels": ["e2e"], "excludes": [], "waiting": 1, "in_progress": 1, "no_crew": 0, "also_needs": [], "crews": ["Medusa", "E2eeg", "Fornax", "Leo"], "notes": [], "slots": {"free": 11, "total": 12}, "verdict": "hands_free"},
    ]},
    {"family": "factory::", "rows": [
      {"kind": "label", "label": "factory::for_triage", "waiting": 0, "in_progress": 0, "no_crew": 1, "also_needs": null, "crews": [], "notes": [], "slots": {"free": 0, "total": 0}, "verdict": "nobody"},
      {"kind": "label", "label": "factory::urgent", "waiting": 0, "in_progress": 0, "no_crew": 0, "also_needs": ["factory"], "crews": ["Carina", "Cigar"], "notes": [], "slots": {"free": 6, "total": 6}, "verdict": "hands_free"},
      {"kind": "none", "family": "factory::", "waiting": 0, "in_progress": 0, "no_crew": 56, "also_needs": null, "crews": [], "notes": [], "slots": {"free": 0, "total": 0}, "verdict": "nobody"},
      {"kind": "own", "labels": ["e2e"], "excludes": [], "waiting": 1, "in_progress": 1, "no_crew": 0, "also_needs": [], "crews": ["Medusa", "E2eeg", "Fornax", "Leo"], "notes": [], "slots": {"free": 11, "total": 12}, "verdict": "hands_free"},
      {"kind": "own", "labels": ["factory", "tier::5"], "excludes": [], "waiting": 0, "in_progress": 0, "no_crew": 0, "also_needs": [], "crews": ["Draco", "Cocoon"], "notes": [], "slots": {"free": 6, "total": 6}, "verdict": "hands_free"},
      {"kind": "own", "labels": ["factory", "tier::2"], "excludes": [], "waiting": 0, "in_progress": 1, "no_crew": 0, "also_needs": [], "crews": ["Fireworks", "Grus"], "notes": [], "slots": {"free": 5, "total": 6}, "verdict": "hands_free"},
      {"kind": "own", "labels": ["tier::2"], "excludes": [], "waiting": 1, "in_progress": 0, "no_crew": 0, "also_needs": [], "crews": ["Cigar"], "notes": [], "slots": {"free": 3, "total": 3}, "verdict": "hands_free"},
    ]},
  ],
  "crews": [
    {"crews": ["Medusa", "E2eeg", "Fornax", "Leo"], "scope": "e2e", "state": "running", "too_long": false, "slots": {"free": 11, "total": 12}},
    {"crews": ["Draco", "Cocoon"], "scope": "all of factory, tier::5", "state": "running", "too_long": false, "slots": {"free": 6, "total": 6}},
    {"crews": ["Carina"], "scope": "all of factory, factory::urgent, !tier::3", "state": "running", "too_long": false, "slots": {"free": 3, "total": 3}},
    {"crews": ["Fireworks", "Grus"], "scope": "all of factory, tier::2", "state": "running", "too_long": false, "slots": {"free": 5, "total": 6}},
    {"crews": ["Cigar"], "scope": "either (factory::urgent, factory) OR (tier::2) -- one of these is enough; inside the brackets every one holds", "state": "running", "too_long": false, "slots": {"free": 3, "total": 3}},
    {"crews": ["Butterfly"], "scope": "either (factory::urgent, factory, !tier::3) OR (tier::2) -- one of these is enough; inside the brackets every one holds", "state": "paused", "too_long": false, "slots": {"free": 3, "total": 3}},
  ],
}
