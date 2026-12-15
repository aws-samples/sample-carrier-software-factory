// Generated from backend/ee_permissions.py (#48). Do not edit by hand:
//   uv run --no-project python src/kirocrew_ee/issue_radar/backend/ee_permissions.py --write
export const PERMISSIONS = {
  "github_names": {
    "issues": "Issues",
    "pull_requests": "Pull requests",
    "contents": "Contents",
    "checks": "Checks",
    "statuses": "Commit statuses",
    "actions": "Actions",
    "workflows": "Workflows",
    "environments": "Environments"
  },
  "github_access": {
    "read": "Read-only",
    "write": "Read and write"
  },
  "roles": {
    "operator": {
      "does": "The person's own clicks in the dashboard: comments, labels, closing and reopening, reviews and approvals.",
      "account": "the person's own account, never a bot",
      "gitlab": {
        "level": 30,
        "scopes": [
          "api"
        ],
        "level_name": "Developer"
      },
      "github_account": "token",
      "github": {
        "issues": "write",
        "pull_requests": "write",
        "contents": "read",
        "statuses": "read",
        "actions": "read"
      },
      "options": [
        {
          "id": "design",
          "when": "To design a large issue in chat (the design is pushed to a feature/ branch as you)",
          "github": {
            "contents": "write"
          }
        },
        {
          "id": "ci",
          "when": "To re-run or cancel a workflow run from the dashboard",
          "github": {
            "actions": "write"
          }
        }
      ]
    },
    "automation": {
      "does": "The app's background reads. No chat uses it since #379 (a chat that is not a crew's acts as the person); it may still comment on and label issues.",
      "account": "an account of its own",
      "gitlab": {
        "level": 30,
        "scopes": [
          "api"
        ],
        "level_name": "Developer"
      },
      "github_account": "app",
      "github": {
        "issues": "write",
        "contents": "read",
        "pull_requests": "read",
        "checks": "read",
        "statuses": "read",
        "actions": "read"
      },
      "options": []
    },
    "triager": {
      "does": "The triage crew: sets tier labels on new issues and comments on them.",
      "account": "an account of its own, never a crew's",
      "gitlab": {
        "level": 20,
        "scopes": [
          "api"
        ],
        "level_name": "Reporter"
      },
      "github_account": "app",
      "github": {
        "issues": "write",
        "contents": "read"
      },
      "options": []
    },
    "merger": {
      "does": "Merges after a person approved. The only account that is not a person and may merge.",
      "account": "an account of its own",
      "gitlab": {
        "level": 40,
        "premium_level": 30,
        "scopes": [
          "api"
        ],
        "level_name": "Maintainer",
        "premium_level_name": "Developer"
      },
      "github_account": "app",
      "github": {
        "contents": "write",
        "pull_requests": "read",
        "checks": "read",
        "statuses": "read",
        "workflows": "write",
        "environments": "read"
      },
      "options": [
        {
          "id": "factory",
          "when": "With the factory merger (it updates a branch that is behind, comments, closes the issues a merge fixes, and reads workflow runs)",
          "github": {
            "pull_requests": "write",
            "issues": "write",
            "actions": "read"
          }
        },
        {
          "id": "factory-rerun",
          "when": "With the factory merger adopting pull requests or testing the merge result (it re-runs their workflow runs, and the repo-wide-merge job when the base moved)",
          "github": {
            "actions": "write"
          }
        }
      ]
    },
    "crew": {
      "does": "Writes code: pushes a branch, opens a merge or pull request, comments, sets its own labels. Never merges.",
      "account": "one account per crew",
      "gitlab": {
        "level": 30,
        "scopes": [
          "api",
          "write_repository"
        ],
        "level_name": "Developer"
      },
      "github_account": "app",
      "github": {
        "contents": "write",
        "pull_requests": "write",
        "issues": "write",
        "checks": "read",
        "statuses": "read",
        "actions": "read",
        "workflows": "write"
      },
      "options": [
        {
          "id": "rerun",
          "when": "For a crew that re-runs a failed workflow run",
          "github": {
            "actions": "write"
          }
        }
      ]
    }
  }
} as const
