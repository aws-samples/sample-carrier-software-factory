/**
 * EE (#40): the words of the setup page. Every problem code the setup, verify and
 * steps routes answer becomes one sentence (what is wrong) and one fix (what to do),
 * and every role gets a short guide to the account it needs on GitLab and GitHub.
 * Pure data, so the copy is pinned by tests.
 */
import { PERMISSIONS } from './permissions.generated'
import type { ForgeKind, RoleName } from './setupTypes'

export interface ProblemCopy {
  title: string
  fix: string
}

/** `{host}` in a fix is replaced with the forge host when one is known, `{shimdir}` with the shim directory. */
const PROBLEMS: Record<string, ProblemCopy> = {
  // GET /setup/check
  // Older backends only; since T20 crews use ee-crew on such a core.
  agent_routes_missing: {
    title: 'This Kiro Crew cannot let crews call the app: it has no app agent routes.',
    fix: 'Install the current Issue Radar EE release: its crews use the `ee-crew` command on this Kiro Crew.',
  },
  core_patch_mixed: {
    title: "This Kiro Crew's core files are half patched: neither stock nor patched.",
    fix: 'Stop the gateway, run `bash install.sh core-patch revert` (it restores the files from the backup), then start it again. If it finds no backup, reinstall Kiro Crew of this version.',
  },
  core_restart_pending: {
    title: 'The core patch on disk is not what this gateway runs.',
    fix: 'Restart the gateway, then check again.',
  },
  core_patch_unknown: {
    title: 'The core patch state could not be read.',
    fix: 'Run `bash install.sh core-patch status` from the Issue Radar EE bundle; it says which files differ.',
  },
  crew_channel_missing: {
    title: 'Crews cannot reach their ledger: the gateway is not serving the `ee-crew` command.',
    fix: 'Restart the gateway; if it stays, the gateway log says why the ee-crew inbox did not start.',
  },
  agent_not_ready: {
    title: "Kiro Crew's agent engine is not installed or not signed in, so no crew can run.",
    fix: 'Install kiro-cli and run `kiro-cli login` (or sign in from the dashboard if you use the bundled engine), then restart the gateway and check again.',
  },
  merger_not_on_gateway: {
    title: 'This repository has no merger account of its own on this gateway, so it is not merged here.',
    fix: 'Paste a token in the Merger row (or press Create there, where the row offers it) of its Merging and triage block, then turn on "Merges here". Until then approved merge requests wait.',
  },
  merger_secret_crew_readable: {
    title: "The merger's token sits where a crew can read it, so a crew could merge without a person's approval.",
    fix: 'Put the token into Settings → Secrets (for example `IR_EE_MERGER_TOKEN`), point the merger at `{kind: crew-vault, name: IR_EE_MERGER_TOKEN}` with `ee-config apply`, then delete and rotate the old token. A token typed into step 4 for the merger goes there by itself. The vault stops a crew from reading the token, not one that rewrites this gateway\'s code; the code host\'s own approval rule is the backstop for that (INSTALL.md, "The merger\'s secret").',
  },
  forge_gate_missing: {
    title: 'The code host lets the merger merge without a person\'s approval: only the app\'s own check stops it, and a crew on this gateway can change that code.',
    fix: 'Add the approval rule on the code host: step 7, "How do I add the approval rule?". Then press Check again.',
  },
  forge_gate_unavailable: {
    title: 'This code host has no approval rules (GitLab Free / Community Edition), so it cannot stop a merge by itself.',
    fix: 'A known limit: the app\'s own merger check is the only gate. Keep the default branch protected with only the merger allowed to merge, and see INSTALL.md, "Known limits".',
  },
  forge_gate_unverified: {
    title: 'Could not read whether the code host needs a person\'s approval before a merge.',
    fix: 'Set the merger in step 4 if this gateway has none (the rule is read as the merger). Otherwise check the rule by hand (step 7, "How do I add the approval rule?"); the details say what failed.',
  },
  // #713: the GitHub environment that holds the Kiro key (docs/designs/workflow-key.md, section 5).
  key_env_ok: {
    title: 'The environment `factory` lets in only the default branch: a workflow file another branch brings cannot get the Kiro key.',
    fix: 'Nothing to do. Keep it so; the reviews run from the default branch\'s workflow.',
  },
  key_env_open: {
    title: 'The environment `factory` lets in more than the default branch, so a workflow file a branch brings can get the Kiro key.',
    fix: 'On GitHub: Settings → Environments → `factory` → Deployment branches and tags: choose "Selected branches and tags" with one rule, the default branch. Do it after the pull request that adds or upgrades the factory has merged; the details name the setting.',
  },
  key_repository_secret: {
    title: 'There is no environment `factory`: the Kiro key is a repository secret, which a workflow file of any branch can read.',
    fix: 'Make `factory` where GitHub lets it, put KIRO_API_KEY there and limit it to the default branch. On a private repository of GitHub Free, GitHub documents no environments: try it anyway, and either way that limit is accepted in writing, with a key made only for the checks (go-live.md step 3).',
  },
  key_env_unverified: {
    title: 'Could not read the environment `factory`, so whether a branch\'s workflow file can get the Kiro key is not known.',
    fix: 'Give the merger\'s GitHub App Environments: Read-only (step 4), then press Check again. The details say what failed.',
  },
  merger_secret_missing: {
    title: "This gateway's vault has no merger token, so its merger merges nothing here.",
    fix: 'Expected on a second gateway that does not work the repository. Before it does, put the token under Settings → Secrets with the name in the details (on the EC2 box: `sudo ir-ee-add-gateway <name> <port> merger`).',
  },
  no_binding: {
    title: 'No repository is bound yet, so no issue goes through Issue Radar EE.',
    fix: 'Add a code host and bind a repository below, or apply a config file with `ee-config apply`.',
  },
  app_untrusted: {
    title: 'Kiro Crew does not trust Issue Radar EE yet, so the app may not run its own code in the gateway.',
    fix: 'Run `bash install.sh app` from the bundle again (it adds the app to agent.apps_trusted and keeps the others), then restart the gateway.',
  },
  git_missing: {
    title: 'No git program was found on this machine.',
    fix: 'Install git 2.31 or newer (macOS: `xcode-select --install` or `brew install git`), restart the gateway and check again.',
  },
  glab_missing: {
    title: 'No glab program was found on this machine, and its GitLab needs it.',
    fix: 'Install glab (macOS: `brew install glab`; Linux: the linux_amd64 package of the latest release from https://gitlab.com/gitlab-org/cli/-/releases), restart the gateway and check again.',
  },
  gh_missing: {
    title: 'No gh program was found on this machine, and its GitHub needs it.',
    fix: 'Install gh (macOS: `brew install gh`; Linux: https://github.com/cli/cli#installation), restart the gateway and check again.',
  },
  git_too_old: {
    title: 'git is older than 2.31; the git shim needs a newer one.',
    fix: 'Install git 2.31 or newer, restart the gateway, then press Install shims.',
  },
  shims_stale: {
    title: 'The shims point at other glab, gh or git programs than this machine has now.',
    fix: 'Press Install shims to point them at the programs found now.',
  },
  shims_unavailable: {
    title: 'This build has no shims: crews would run glab, gh and git under your own login.',
    fix: 'Install the app from the Issue Radar EE release bundle (`bash install.sh app`), not from a plain Python package.',
  },
  shims_not_installed: {
    title: 'The shims are not installed yet, so crews would run glab, gh and git under your own login.',
    fix: 'Press Install shims.',
  },
  shims_start_failed: {
    title: 'The last shim install failed, so this gateway works no bound repository until it succeeds.',
    fix: 'Fix what the details name, then press Install shims.',
  },
  shims_other_gateway: {
    title: "The shim folder belongs to another gateway, so this one did not install its shims there.",
    fix: 'Give each gateway its own EE home: unset IR_EE_HOME for this gateway (or point it elsewhere), then restart it.',
  },
  shims_not_first: {
    title: "The shim directory is not first on the gateway's PATH, so crews could reach the real glab, gh and git.",
    fix: 'Press Install shims; if the problem stays, restart the gateway.',
  },
  shims_not_first_in_login_shell: {
    title: 'A login shell finds the real glab, gh or git before the shims (often a `brew shellenv` or `path_helper` line).',
    fix: 'Put `export PATH="{shimdir}:$PATH"` as the last line of your login profile (for example ~/.zprofile), restart the gateway and check again. The gateway\'s .env does not help: Kiro Crew adds its PATH after its own.',
  },
  roles_invalid: {
    title: 'The role store (roles.json) cannot be read.',
    fix: 'Fix or remove the file named in the details. The app never overwrites a broken store.',
  },
  roles_policy: {
    title: 'The role setup breaks a safety rule.',
    fix: 'Give the roles named in the details separate credentials.',
  },
  automation_missing: {
    title: "A repository (or a code host) has no app account (automation) on this gateway: Factory Costs and the app's background reads do not work there.",
    fix: "Create one or paste one in the repository's \"App account (automation)\" row, under \"Merging and triage\" on its settings page (the details name the repository), or add the automation account in step 4.",
  },
  // #517: the answers of "Create", "Save" and "Rotate" in a row of "Merging and triage"
  account_create_refused: {
    title: 'The code host did not make the account, so nothing changed here.',
    fix: 'Read why under Details. You can make the token on the code host yourself and paste it into the row.',
  },
  token_rights: {
    title: 'This token has fewer rights than the role needs, so it was not stored.',
    fix: "Paste a token with the scopes and the project role the details name (the role's line under \"Where do I create these\" says them).",
  },
  credential_not_stored_here: {
    title: 'This token is not one the app keeps in its own place for this role alone, so it is not rotated here.',
    fix: 'Rotate it where it is kept and paste the new one with Replace.',
  },
  account_not_stored: {
    title: 'The code host made a token, but it could not be stored here.',
    fix: 'The details say whether an older token still works. Press Create in the row for a new account, or paste a token with Save.',
  },
  // POST /bindings/{id}/verify and the credential routes
  owner_login: {
    title: "No automation account: the app's background work runs under the gateway owner's login.",
    fix: 'Add the automation account in step 4.',
  },
  credential_not_found: {
    title: 'This role has no credential on this code host, so its calls are refused.',
    fix: "Add the role's account in step 4, or in step 6 for a crew.",
  },
  credential_unreadable: {
    title: "The role's secret cannot be read.",
    fix: 'Store the token again. A GitHub App also needs PyJWT with its crypto extra in the gateway\'s Python; the details name what is missing.',
  },
  credential_mode: {
    title: 'The secret file can be read by other users of this machine.',
    fix: 'Run `chmod 600` on the file named in the details, or store the token again here.',
  },
  credential_rejected: {
    title: 'The code host refused this token: it is most often expired or revoked.',
    fix: 'Make a new token where the role\'s guide in step 4 says (same name, role and scopes), then press Change on that role and paste it.',
  },
  operator_privileged: {
    title: 'Your operator token has Maintainer or Owner (GitLab), Maintain or Admin (GitHub) rights here. It is stored on this machine, where crews run too.',
    fix: 'If you can, use a token of a person with Developer (GitLab) or Write (GitHub) rights for the operator, with a short expiry; approvals still count. Expected when you own the repository and no such person is there.',
  },
  operator_cannot_publish_designs: {
    title: 'Your token cannot publish designs in this repository. Its factory.yml has design tiers, and a design is published as you.',
    fix: 'On GitHub: your fine-grained token\'s page (avatar → Settings → Developer settings → Personal access tokens → Fine-grained tokens → this token) → Repository permissions → Contents: Read and write → Save; the token itself does not change. On GitLab: your account needs the Developer role in the project (Manage → Members). Then press Verify again.',
  },
  github_app_unsupported: {
    title: "This gateway's Python cannot sign GitHub App keys, so no GitHub App role can sign in.",
    fix: 'Install Issue Radar EE from the release zip (`bash install.sh app`), which brings PyJWT; Kiro Crew already has cryptography. Then restart the gateway.',
  },
  app_refused: {
    title: "GitHub refused the App's key: the App ID and the private key do not belong together, the key was deleted, or this machine's clock is wrong.",
    fix: 'On the App\'s page (avatar → Settings → Developer settings → GitHub Apps → Edit; an organization App: organization Settings → Developer settings → GitHub Apps) check the App ID under About and generate a new key under Private keys; press Change and enter both. Also check that this machine\'s clock is set automatically.',
  },
  app_not_installed: {
    title: 'GitHub found no App with this App ID, or no installation of it with this installation ID.',
    fix: 'On the App\'s page (avatar → Settings → Developer settings → GitHub Apps → Edit) compare the App ID under About. Then Install App → the gear next to the account (or Install) → Only select repositories → this repository; the installation ID is the number at the end of that page\'s address. Press Change and enter both again.',
  },
  app_key_invalid: {
    title: 'The private key file is not a GitHub App key.',
    fix: 'Pick the .pem file GitHub downloaded under Private keys → Generate a private key (it starts with -----BEGIN RSA PRIVATE KEY-----), then Save again.',
  },
  app_repo_missing: {
    title: 'The App is installed, but not on this repository.',
    fix: 'github.com → Settings → Applications → Installed GitHub Apps → Configure next to the App (organization: Settings → GitHub Apps) → Repository access → add this repository → Save. Then verify again.',
  },
  repo_not_visible: {
    title: 'This token cannot see the repository.',
    fix: 'GitLab: add the account or token to the project or its group. GitHub: the fine-grained token must list this repository under Repository access, and the account must be a collaborator.',
  },
  repo_not_found: {
    title: 'There is no repository at this address.',
    fix: 'Check the spelling of the repository address.',
  },
  already_connected: {
    title: 'This repository is already connected.',
    fix: 'Open it from the list on the left.',
  },
  token_expiring: {
    title: 'A role\'s token expires within 14 days. When it does, that role stops working.',
    fix: 'Make a new token now where the role\'s guide in step 4 says (same name, role and scopes), then press Change on that role and paste it. A GitHub App renews its own token and never shows here.',
  },
  token_expired: {
    title: 'A role\'s token has expired, so that role cannot work.',
    fix: 'Make a new token where the role\'s guide in step 4 says (same name, role and scopes), then press Change on that role and paste it.',
  },
  credential_not_for_forge: {
    title: 'This credential belongs to another code host, or is a key, so it is not sent here.',
    fix: 'Use a reference made for this code host.',
  },
  credential_in_use: {
    title: 'This reference is still used by a role.',
    fix: 'Point those roles at another reference first.',
  },
  credential_kind_refused: {
    title: 'This kind of credential is only used to convert an old setup.',
    fix: 'Paste a token or enter a GitHub App instead.',
  },
  forge_error: {
    title: 'The code host could not be reached, or answered with an error.',
    fix: 'Check the host name and the network, then try again.',
  },
  forge_unsupported: {
    title: 'This code host is not allowed.',
    fix: 'GitLab: allow the host with `kirocrew config set dashboard.gitlab_hosts \'["{host}"]\'` (keep the hosts already listed; see them with `kirocrew config get dashboard.gitlab_hosts`) and restart the gateway. GitHub: only github.com in this version.',
  },
  forge_required: {
    title: 'There is no code host yet.',
    fix: 'Add the code host in step 3 first.',
  },
  forge_not_found: {
    title: 'This code host is not in the setup any more.',
    fix: 'Reload the page and pick the code host again.',
  },
  binding_not_found: {
    title: 'This repository is not connected any more.',
    fix: 'Reload the page and connect it again in step 5.',
  },
  binding_in_use: {
    title: 'This repository still has crews mapped to accounts.',
    fix: 'Remove the crews from step 6 first.',
  },
  tracker_unsupported: {
    title: 'This tracker cannot be set from the setup page.',
    fix: 'Redmine stays configured in trackers.json for now.',
  },
  config_invalid: {
    title: 'The change was refused because it breaks a rule of the role setup.',
    fix: 'Read the details. Usually two roles would share one credential, or a value that looks like a token was typed where a name belongs.',
  },
  unverified: {
    title: "The role's access could not be read.",
    fix: 'Check that the account is a member of the project and its token has the scope or repository access listed for its role.',
  },
  unverified_app: {
    title: "A GitHub App's rights on the repository cannot be read with its own token, so verify cannot confirm them.",
    fix: 'Check by hand: the App is installed on this repository with the permissions its role lists (the merger: Contents read and write), and the branch rule lets it merge approved pull requests.',
  },
  role_too_privileged: {
    title: 'This account has Maintainer rights or more, so it could merge or change branch protection.',
    fix: 'GitLab: lower its project role to Developer (crews, automation) or Reporter (triager) under Manage → Members, where an access token\'s bot is listed too. GitHub: give it Write (crews) or Triage (triager), not Maintain or Admin.',
  },
  // #535: Verify names a crew whose scope can take an issue the repository's factory.yml leaves out.
  crew_scope_outside_factory: {
    title: "This crew can take issues that this repository's factory does not work, so the reviews and the merger skip its merge requests.",
    fix: "On the Crews page, press Fix scope under the crew's row: it shows the scope as it is and with the factory's label (factory.yml's scope.label, `factory` by default) added to each alternative, and Apply stores it.",
  },
  role_cannot_label: {
    title: 'The triager cannot set labels.',
    fix: 'Give it at least Reporter on GitLab, or Triage (an App: Issues read and write) on GitHub.',
  },
  merger_cannot_merge: {
    title: 'The merger account cannot merge into the default branch.',
    fix: 'GitLab: make it Maintainer and add it to "Allowed to merge" of the protected default branch. GitHub: give it Write (an App: Contents read and write).',
  },
  branch_unprotected: {
    title: 'The default branch is not protected: crews can push to it directly.',
    fix: 'GitLab: Settings → Repository → Protected branches, merge: the merger only, push: no one. GitHub: a branch rule or ruleset that requires a pull request with one approval.',
  },
  automation_can_push: {
    title: 'The automation account can push to the default branch.',
    fix: 'Protect the default branch: push: no one, merge: the merger only. Automation needs no push rights.',
  },
  role_login_shared: {
    title: 'Two roles act as the same account, so the code host cannot tell who did what, and a crew could merge.',
    fix: 'Give each of these roles its own account.',
  },
  operator_login_shared: {
    title: 'A role acts as your own account.',
    fix: 'Give that role an account of its own.',
  },
  shim_install_failed: {
    title: 'The shims could not be written.',
    fix: 'The details name the file; check that ~/.issue-radar-ee belongs to you and is writable.',
  },
  owner_only: {
    title: 'Only the gateway owner can change the setup.',
    fix: 'Sign in to the dashboard as the owner.',
  },
  json_required: {
    title: 'The request was refused by the gateway.',
    fix: 'Reload the page and try again.',
  },
  bad_request: {
    title: 'A field has a value the app does not accept.',
    fix: 'Read the details and correct the field.',
  },
  'issue-radar is disabled': {
    title: 'Issue Radar EE is disabled on this gateway.',
    fix: 'Enable it: `kirocrew app enable issue-radar-ee`, then reload the page.',
  },
  not_json: {
    title: 'The gateway answered with a page instead of data: this route is missing.',
    fix: 'Update Issue Radar EE to the release that has it, restart the gateway and reload the page.',
  },
  // Steps
  step_busy: { title: 'This step is running right now.', fix: 'Wait for the run to end.' },
  step_not_found: { title: 'This step is not configured any more.', fix: 'Reload the page.' },
  triage_off: {
    title: 'Triage is off for this repository on this gateway.',
    fix: 'Turn on "Triages here" in the repository\'s Merging and triage block, on its settings page.',
  },
  triager_no_account: {
    title: 'The triager has no account of its own for this repository on this gateway, so nothing is triaged here.',
    fix: 'Paste a token in the Triager row (or press Create there, where the row offers it) of the repository\'s Merging and triage block, then turn on "Triages here".',
  },
  merger_no_account: {
    title: 'The merger has no account of its own for this repository on this gateway, so nothing is merged here.',
    fix: 'Paste a token in the Merger row (or press Create there, where the row offers it) of the repository\'s Merging and triage block, then turn on "Merges here".',
  },
  merger_no_humans: {
    title: "The built-in merger counts nobody's approval here, so it merges nothing.",
    fix: 'Name the people who approve: `humans: [<login>, ...]` on the binding in the ee-config file, then `ee-config apply` (or `merge.approvers` in the rule file).',
  },
  app_extra_permissions: {
    title: 'This GitHub App can write more than its role needs.',
    fix: "In the App's settings on GitHub remove the write permissions Details lists, then check access again.",
  },
  app_missing_permissions: {
    title: 'This GitHub App lacks a permission its role uses.',
    fix: "In the App's settings on GitHub add the permissions Details lists (GitHub then asks the account that installed it to accept), then check access again.",
  },
  app_no_workflows: {
    title: 'This GitHub App has no Workflows: Read and write, so it cannot push or merge a change to .github/workflows/.',
    fix: "Add Workflows: Read and write on the App's permissions page on GitHub (GitHub then asks the account that installed it to accept), then check access again.",
  },
  // Refusals of the repository page's two settings (who approves merges, merging on or off).
  merger_no_approvers: {
    title: 'Nobody is named to approve merges yet.',
    fix: 'Name at least one person under "Who approves merges", then turn merging on.',
  },
  merger_no_credential: {
    title: 'The merger has no working account of its own.',
    fix: 'Give the merger its own account under "Accounts" on this page, then turn merging on.',
  },
  merger_is_automation: {
    title: "The merger uses automation's account.",
    fix: 'Give the merger an account of its own under "Accounts": with a shared one a crew could merge.',
  },
  merger_is_owner: {
    title: 'The merger uses your own account.',
    fix: 'Give the merger an account of its own under "Accounts": merges must not land as you.',
  },
  merger_login_shared: {
    title: 'The merger signs in as an account another role uses.',
    fix: 'Give the merger an account of its own under "Accounts": Details names the role it shares with.',
  },
  merger_unverified: {
    title: "The merger's account could not be told apart from automation's or yours.",
    fix: 'Run "Check access" on this page so the logins are read, then try again.',
  },
  approver_is_app_account: {
    title: 'One of these names is an account this app acts through.',
    fix: 'Name people only: a crew, automation, the triager and the merger never count as approvers.',
  },
  app_accounts_unreadable: {
    title: "The names could not be checked against the app's own accounts.",
    fix: 'Run "Check access" on this page (or fix the account it names in Details), then save again.',
  },
  gateway_switches_invalid: {
    title: "This gateway's switch file cannot be read, so the factory counts as stopped here.",
    fix: 'Fix or delete the file the details name, then press Resume. Who merges and who triages each repository is in its own Merging and triage block, not in this file.',
  },
  // #538: the codes of the setup check that had no words of their own here.
  operator_secret_crew_readable: {
    title: 'Your own token sits where a crew can read it, so a crew could approve its own merge request as you.',
    fix: 'Put it into Settings → Secrets (for example `IR_EE_OPERATOR_TOKEN`), point the operator at `{kind: crew-vault, name: IR_EE_OPERATOR_TOKEN}` with `ee-config apply`, then delete and rotate the old token. A token given when a repository is connected goes into the vault by itself.',
  },
  factory_not_read_here: {
    title: 'No step of this repository runs on this gateway, so its factory files were not read here.',
    fix: "Nothing to do if another gateway runs this repository's steps. To read them here, give the repository a triager or merger step in this gateway's config, and install the shims if step 2 asks for them.",
  },
  factory_not_installed: {
    title: 'The factory is not installed in this repository: its files were not on the default branch when a step last read it.',
    fix: "Set the factory up on this repository with the factory's agent; the details name the files that are missing.",
  },
  factory_unreadable: {
    title: 'A factory file on the default branch cannot be used.',
    fix: "Fix the file the details name: factory.yml must be a text file of at most 256 KB with a mapping at the top, and the merger's file an ordinary file, not a link.",
  },
  factory_merger_no_report: {
    title: 'The merger in this repository does not report what it did.',
    fix: "Update the factory in this repository with the factory's agent, so its merger writes its report.",
  },
  // #579: the copy of the factory in the repository is older than this gateway's release
  factory_copy_behind: {
    title: "The factory's copy in this repository is older than the release this gateway runs.",
    fix: 'Say "finish the upgrade on <repository>" in this gateway\'s chat: it brings the copy to this release in one merge request.',
  },
  factory_merger_rights: {
    title: "The merger's GitHub App lacks permissions the factory's merger uses, so its runs fail.",
    fix: 'Give the App the permissions the details name on GitHub, then check access again.',
  },
  // #708: a switch that is on and lacks what it then needs
  merger_step_missing: {
    title: "Merges here is on and the factory is in the repository, but the factory's merger is not its merger step, so nothing is merged.",
    fix: "On the repository's settings page, say yes to the switch to the factory's merger.",
  },
  triage_crew_missing: {
    title: "Triages here is on and the factory's triage prompt is in the repository, but no crew triages it, so new issues get no tier.",
    fix: "Turn Triages here off and on again on the repository's settings page: it makes the Triage crew, or says why it cannot.",
  },
  glab_token_dropped: {
    title: "The glab on this computer does not pass the role's token to the code host.",
    fix: "GitLab accepts the token when asked directly, so a wrapper script named glab may be removing GITLAB_TOKEN. Put the real glab first on the gateway's PATH, restart the gateway, then check again.",
  },
  git_ssh_failed: {
    title: 'git over SSH could not read the repository, so crews and steps cannot fetch it.',
    fix: 'The details say what failed (the key, the host or the sign-in). Fix it, then press Check again.',
  },
  credential_exists: {
    title: 'A credential with this name is already there, so nothing was stored.',
    fix: 'Pick another name, or change the one that is there with Change.',
  },
  // #166: Stop, Hard stop and Resume; #575: shown as Pause, Force pause and Resume
  gateway_stopped: {
    title: 'The factory is paused on this gateway: no crew turn and no step starts here.',
    fix: 'Press Resume (Overview or step 1), or run `carrier resume <name>` (on a gateway that is no factory home, `ee-config gateway resume`).',
  },
  // A person's token an ee-config bundle left out (T19)
  credential_not_carried: {
    title: "This person's token was not brought to this gateway, so their actions here are refused.",
    fix: 'Approve and comment on the code host, or enter the token on this page if this gateway should act for the person.',
  },
  head_mismatch: {
    title: "The step's checkout does not match the default branch on the code host, so it was not run.",
    fix: 'Nothing to do if it passes on the next run; if it keeps happening, the checkout has a local commit: delete the step\'s checkout under ~/.issue-radar-ee/steps.',
  },
  rules_missing: {
    title: 'The merger found no valid rule file on the default branch, so it merged nothing.',
    fix: 'Add the rule file the step names to the default branch.',
  },
  step_dir_invalid: {
    title: "The step's working directory under ~/.issue-radar-ee/steps is not safe to use (a link, or not yours).",
    fix: 'Remove that step directory; the next run makes a fresh checkout.',
  },
  git_failed: {
    title: "git could not update the step's checkout of the default branch.",
    fix: 'Read the details; check that the automation account can read the repository.',
  },
  internal: {
    title: 'The step runner hit an unexpected error.',
    fix: 'Read the gateway log for this step; the next run tries again.',
  },
  command_not_found: { title: "The step's command could not be started.", fix: 'Check the command in the step configuration.' },
  builtin_unavailable: { title: 'This build has no built-in merger.', fix: 'Install the release bundle of Issue Radar EE.' },
}

/** The sentence and fix for *code*; an unknown code still reads as a sentence. */
/** #688: GitHub's own text of a problem, where the shared one is GitLab's or says less. The
 * merger's approval rule: GitHub Free has no branch rule or ruleset for a private repository. */
const GITHUB_FREE = 'Expected on GitHub Free with a private repository, which has no branch rules or rulesets: the app\'s own merger check is the only gate there.'
const PROBLEMS_GITHUB: Record<string, Partial<ProblemCopy>> = {
  forge_gate_missing: {
    fix: `${GITHUB_FREE} Otherwise add the approval rule on GitHub: step 7, "How do I add the approval rule?". Then press Check again.`,
  },
  forge_gate_unverified: {
    title: 'Could not read whether GitHub needs a person\'s approval before a merge.',
    fix: `${GITHUB_FREE} Otherwise set the merger in step 4 if this gateway has none (the rule is read as the merger), or check the rule by hand (step 7, "How do I add the approval rule?"); the details say what failed.`,
  },
}

/** #688: a text written for both code hosts in this host's words: the half of a fix written
 * "GitLab: … GitHub: …", and on GitHub a pull request where GitLab has a merge request. */
export function inHostWords(text: string, kind: ForgeKind): string {
  const m = /^GitLab: (.*?) GitHub: (.*)$/.exec(text)
  const half = m ? m[kind === 'gitlab' ? 1 : 2] : text
  return kind === 'github' ? half.replace(/\bmerge request(s?)\b/g, 'pull request$1').replace(/\bMerge request(s?)\b/g, 'Pull request$1') : half
}

/** *kind*: the code host the problem is about (#688); without it the text names both. */
export function problemCopy(code: string, host?: string, shimDir?: string, kind?: ForgeKind): ProblemCopy {
  const known = PROBLEMS[code]
  const base = known ?? (code
    ? { title: `Problem: ${code}.`, fix: 'Read the details below.' }
    : { title: 'The gateway answered with an error.', fix: 'Press Check again; if it stays, the details and the gateway log say more.' })
  const copy = kind === 'github' && known ? { ...base, ...PROBLEMS_GITHUB[code] } : base
  const fix = copy.fix.split('{host}').join(host || '<host>').split('{shimdir}').join(shimDir || '~/.issue-radar-ee/bin')
  return kind ? { title: inHostWords(copy.title, kind), fix: inHostWords(fix, kind) } : { title: copy.title, fix }
}

export function knownProblemCodes(): string[] {
  return Object.keys(PROBLEMS)
}

/** Where the person's own access token for the connect dialog comes from, and what
 * it must be allowed to do. Kept here with the other permission wording. */
export function connectTokenSource(kind: ForgeKind): string {
  // #679: the GitHub rights are the operator row of go-live.md, from the same table.
  return kind === 'github'
    ? 'From GitHub: a fine-grained token (Settings → Developer settings → Personal access tokens → Fine-grained tokens) '
      + `with Repository access to every repository you connect on GitHub, Repository permissions: ${githubLine(P.operator.github)}. `
      + githubOptions('operator').join(' ')
    : `From GitLab: Preferences → Access tokens, scope ${PERMISSIONS.roles.operator.gitlab.scopes.join(' and ')}.`
}

/** #679: the person's stored token cannot read the typed repository. A token given
 * here replaces the stored one for the whole code host, so it must reach both. */
export function tokenNotReached(host: string, project: string, login: string | null, others: string[]): string {
  const who = login ? `Your token for ${host} (${login})` : `Your token for ${host}`
  const keep = others.length ? ` It replaces the stored one on ${host}, so let it reach ${others.join(', ')} too.` : ''
  return `${who} does not reach ${project}. Give a token that does.${keep}`
}

/** What the one button in a connect error does. */
export type ConnectErrorAction = 'replace-token' | 'allow-host' | 'retry' | 'open-repo'

export interface ConnectErrorCopy {
  title: string
  fix?: string
  action?: { kind: ConnectErrorAction; label: string }
}

/** What the connect dialog knows when `POST /repos/connect` is refused. */
export interface ConnectErrorContext {
  kind: ForgeKind
  host: string
  /** `group/name`, as typed. */
  project: string
  /** The person's own login on the code host, when it is known. */
  login?: string
  /** HTTP status and raw reason of the refusal, where one code has several causes. */
  status?: number
  message?: string
}

/** A host name with an optional port, and nothing a shell would read as its own. */
const PLAIN_HOST = /^[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$/i

/** The terminal commands that allow a GitLab address by hand, for a gateway
 * without the allow route. `config set` replaces the list, so *listed* must be
 * the hosts the settings hold now: they are kept. Null when a host is not a plain
 * host name: the text is pasted into a shell, so nothing else may get into it. */
export function allowHostCommand(host: string, listed: readonly string[]): string | null {
  const hosts = [...listed.filter((h) => h !== host), host]
  if (!hosts.every((h) => PLAIN_HOST.test(h))) return null
  return `kirocrew config set dashboard.gitlab_hosts '${JSON.stringify(hosts)}' && kirocrew restart`
}

export const ALLOW_BY_HAND = 'This address is new. Allow it in a terminal, then check again:'

/** The same step in words, when no command can be given: the current list could
 * not be read, or the address is not a plain host name. */
export function allowByHandWithoutCommand(host: string): string {
  return PLAIN_HOST.test(host)
    ? `This address is new. Allow it in a terminal: add "${host}" to the dashboard.gitlab_hosts setting (see the list with \`kirocrew config get dashboard.gitlab_hosts\`), restart Kiro Crew, then check again.`
    : 'This is not an address that can be allowed. Check the repository address.'
}

/** The connect dialog's wording of a refused connect: the real cause in one
 * sentence, the one thing to do, and at most one button. A code this list does not
 * know falls back to the setup page's wording. */
export function connectErrorCopy(code: string, ctx: ConnectErrorContext): ConnectErrorCopy {
  const forge = ctx.kind === 'github' ? 'GitHub' : 'GitLab'
  const who = ctx.login || 'your account'
  switch (code) {
    case 'credential_rejected':
      return {
        title: `${forge} refused your access token.`,
        fix: 'It has most likely expired or was revoked. Create a new one and paste it here.',
        action: { kind: 'replace-token', label: 'Replace the token' },
      }
    case 'credential_not_for_forge':
      // A token is kept for the one address it was entered for.
      return {
        title: `This token cannot be used on ${ctx.host}.`,
        fix: `It belongs to another address, or was not entered here for ${ctx.host}. Paste an access token created on ${ctx.host}.`,
        action: { kind: 'replace-token', label: 'Replace the token' },
      }
    case 'repo_not_visible':
      return {
        title: `Your account cannot see ${ctx.project}.`,
        // GitHub answers the same for a repository that does not exist.
        fix: ctx.kind === 'github'
          ? `Check the spelling, or ask an owner of the repository to add ${who} as a collaborator, then connect again.`
          : `Ask an owner of the project to add ${who} with the Developer role, then connect again.`,
      }
    case 'bad_request':
      // The same code for a pasted token that is not one word.
      if (/^operator_token/.test(ctx.message ?? '')) {
        return {
          title: 'This does not look like one access token.',
          fix: 'Paste only the token, without spaces or line breaks.',
          action: { kind: 'replace-token', label: 'Replace the token' },
        }
      }
      return {
        title: 'This is not a repository address.',
        fix: `Type the https address of the repository page, for example https://${ctx.host}/${ctx.kind === 'github' ? 'owner/repository' : 'group/project'}.`,
      }
    case 'config_invalid':
      // Three causes share this code; the reason tells them apart.
      if (ctx.status === 409 && /^forge .* is set up for /.test(ctx.message ?? '')) {
        return { title: `${ctx.host} is already set up as another kind of code host.`, fix: `Remove the existing entry for ${ctx.host} on the Setup page, or connect the repository as that kind.` }
      }
      if (ctx.status === 400 && /person's (own )?(access token|account)/.test(ctx.message ?? '')) {
        return {
          title: "This is not a person's access token.",
          fix: `Paste your own personal access token for ${forge}, not a project, group or bot token.`,
          action: { kind: 'replace-token', label: 'Replace the token' },
        }
      }
      if (/^via is already the local sign-in proxy of /.test(ctx.message ?? '')) {
        return { title: 'This proxy address is already used for another code host.', fix: `Each code host has its own sign-in proxy: type the address of the one for ${ctx.host}.` }
      }
      if (/^via /.test(ctx.message ?? '')) {
        return { title: 'This proxy address cannot be used.', fix: 'Type an address on this computer with its port, for example http://127.0.0.1:9000.' }
      }
      return { title: "Issue Radar EE's setup data is not valid.", fix: 'Open the Setup page and press Check again; Details say what is wrong.' }
    case 'repo_not_found':
      return { title: 'There is no repository at this address.', fix: `Check the spelling: ${ctx.project}.` }
    case 'forge_unsupported':
      return ctx.kind === 'github'
        ? { title: `${ctx.host} is not an allowed address.`, fix: 'On GitHub only github.com is supported in this version.' }
        : {
            title: `${ctx.host} is not an allowed address yet.`,
            fix: 'Issue Radar EE only talks to addresses you allow.',
            action: { kind: 'allow-host', label: 'Allow this address' },
          }
    // #389: a GitLab behind single sign-on, and the local sign-in proxy that reaches it.
    case 'sign_in_page':
      return {
        title: `${ctx.host} asks for a sign-in before it takes a token.`,
        fix: `Run your local sign-in proxy for ${ctx.host} on this computer and sign in through it. Then type its address in Local sign-in proxy and connect again.`,
      }
    case 'sign_in_required':
      return {
        title: `Your sign-in for ${ctx.host} through the proxy has expired.`,
        fix: 'Sign in again the way you do for your own work, then connect again.',
        action: { kind: 'retry', label: 'Try again' },
      }
    case 'via_unreachable':
      return {
        title: 'Nothing answers at this proxy address.',
        fix: `Start the local sign-in proxy for ${ctx.host}, check its address and port, then connect again.`,
      }
    case 'via_not_gitlab':
      return {
        title: `This address does not answer as GitLab.`,
        fix: `Check that it is the local sign-in proxy for ${ctx.host}, then connect again.`,
      }
    case 'forge_error':
      return {
        title: `${ctx.host} did not answer.`,
        fix: 'Check your network connection, then try again.',
        action: { kind: 'retry', label: 'Try again' },
      }
    // #25: GitLab accepts the role's token, the glab on this computer does not pass it on.
    case 'glab_token_dropped':
      return {
        title: `The glab on this computer does not pass the role's token to ${ctx.host}.`,
        fix: "GitLab accepts the token when asked directly, so a wrapper script named glab may be removing GITLAB_TOKEN. Put the real glab first on the gateway's PATH, restart the gateway, then try again.",
        action: { kind: 'retry', label: 'Try again' },
      }
    case 'already_connected':
      return { title: 'This repository is already connected.', action: { kind: 'open-repo', label: `Open ${ctx.project}` } }
    // Refusals of "Allow this address" (`POST /forges/allow-host`).
    case 'host_invalid':
      return { title: `${ctx.host} is not an address that can be allowed.`, fix: 'Check the repository address: it starts with a host name, with a port if it has one.' }
    case 'host_not_public':
      return {
        title: `${ctx.host} is on a local or private network, so it cannot be allowed from this page.`,
        fix: `Allow it from a terminal: add "${ctx.host}" to the dashboard.gitlab_hosts setting with \`kirocrew config set\` (keep the hosts already listed; see them with \`kirocrew config get dashboard.gitlab_hosts\`), then restart Kiro Crew.`,
      }
    case 'host_unresolved':
      return { title: `${ctx.host} was not found from this computer.`, fix: 'Check the spelling and your network connection, then allow the address again.' }
    case 'host_in_use':
      return { title: `${ctx.host} is already listed in Kiro Crew as another kind of host.`, fix: 'It cannot be a GitLab address as well. Details say which list it is in.' }
    case 'too_many_hosts':
      return { title: 'The list of allowed addresses is full.', fix: 'Remove an address you no longer use from the dashboard.gitlab_hosts setting, then allow this one again.' }
    case 'host_not_applied':
      return { title: 'The address was saved, but a local settings file overrides the list.', fix: 'Add the address to dashboard.gitlab_hosts in config.local.json too, or remove that setting from it.' }
    case 'config_unwritable':
      return { title: "Kiro Crew's settings file could not be written. Nothing was changed.", fix: "Check config.json in Kiro Crew's home folder, then allow the address again." }
    case '':
    case 'not_json':
      // No answer at all, or the dashboard's own page where the route should be.
      return { title: 'Kiro Crew did not answer the connect request.', fix: 'Check that Kiro Crew is running and up to date, then try again.' }
    default:
      return problemCopy(code, ctx.host)
  }
}

/** One way to give a role its login: what the page shows when it is picked. */
export interface RoleVariant {
  /** `app`, `token` (GitHub); `group`, `project`, `user` (GitLab machine roles); `token` (operators). */
  id: string
  /** The radio label. */
  label: string
  /** One line, shown with the radio. */
  summary: string
  /** The how-to, shown only when "How do I get this?" is opened. */
  steps: string[]
  /** Which form the page shows for it. */
  form: 'token' | 'app'
}

export interface RoleGuide {
  label: string
  /** One line: what the role does. */
  what: string
  /** Suggested account name (the forge shows it on every action). */
  account: string
  /** Offer the GitHub App form (GitHub only). */
  app: boolean
  /** The ways to get this role's login, the recommended one first. */
  variants: RoleVariant[]
  /** The recommended variant's steps (`variants[0].steps`). */
  steps: string[]
  /** A short caution shown on the card (the operator's token rights). */
  note?: { line: string; steps: string[] }
}

export const ROLE_ORDER: RoleName[] = ['operator', 'automation', 'triager', 'merger']

type Role = RoleName | 'crew'

// What each role may read and write comes from ONE table, backend/ee_permissions.py
// (#48): permissions.generated.ts is generated from it. No role's GitLab level,
// token scope or GitHub permission is written out in this file.
const P = PERMISSIONS.roles
type GithubPerms = Partial<Record<keyof typeof PERMISSIONS.github_names, 'read' | 'write'>>

/** GitHub repository permissions as the App and token forms name them. */
function githubLine(perms: GithubPerms): string {
  return (Object.entries(perms) as [keyof typeof PERMISSIONS.github_names, 'read' | 'write'][])
    .map(([name, access]) => `${PERMISSIONS.github_names[name]}: ${PERMISSIONS.github_access[access]}`).join(' · ')
}

/** The permissions a role adds only for a named use, one line each. */
function githubOptions(role: Role): string[] {
  return (P[role].options as readonly { when: string; github: GithubPerms }[])
    .map((o) => `${o.when}: add ${githubLine(o.github)}. Otherwise leave it off.`)
}

/** A role's GitLab token scopes, each in backticks (or *quote*), joined by "and". */
function gitlabScopes(role: Role, quote = '`'): string {
  return P[role].gitlab.scopes.map((s) => `${quote}${s}${quote}`).join(' and ')
}

const MERGER_LEVEL = `${P.merger.gitlab.level_name} on GitLab Free / Community Edition, ${P.merger.gitlab.premium_level_name} on Premium / Ultimate`

/** What each GitLab machine role gets: its name, role and scopes. */
const GITLAB_ROLES: Record<Exclude<Role, 'operator'>, { name: string; level: string; scopes: string; extra?: string[]; short?: string }> = {
  automation: { name: 'ee-automation', level: `${P.automation.gitlab.level_name} (agents cannot push or open merge requests as it)`, scopes: gitlabScopes('automation') },
  triager: { name: 'ee-triager', level: `${P.triager.gitlab.level_name} (enough for labels; it cannot push or merge)`, scopes: gitlabScopes('triager') },
  merger: {
    name: 'ee-merger', level: `${MERGER_LEVEL} (next step)`, scopes: gitlabScopes('merger'),
    short: MERGER_LEVEL,
    extra: [
      `GitLab Free / Community Edition: role ${P.merger.gitlab.level_name}, the only machine role with it. Protect the default branch of each repository: Settings → Repository → Protected branches: "Allowed to merge" = Maintainers, "Allowed to push and merge" = No one.`,
      `GitLab Premium / Ultimate: role ${P.merger.gitlab.premium_level_name} instead, and in Protected branches set "Allowed to merge" = the merger's bot user only, "Allowed to push and merge" = No one. A Maintainer could edit the approval rules that make a person approve first (step 7).`,
    ],
  },
  crew: { name: 'ee-crew-<name>', level: P.crew.gitlab.level_name, scopes: gitlabScopes('crew'), extra: ['Make one per crew: each crew needs a login of its own.'] },
}

const EXPIRY = 'Expiration date: any date up to a year ahead (365 days by default). This page warns 14 days before it.'

function gitlabVariants(role: Exclude<Role, 'operator'>): RoleVariant[] {
  const r = GITLAB_ROLES[role]
  const extra = r.extra ?? []
  return [
    {
      id: 'group', label: 'Group access token', form: 'token',
      summary: `Recommended. Made by the group's Owner; no admin rights needed. Role ${r.short ?? r.level.split(' ')[0]}.`,
      steps: [
        'Open the group that holds the repositories you connect here (you need the Owner role in it). The token reaches every project in that group and its subgroups, so use a group or subgroup that holds only those repositories.',
        'In the group: Settings → Access tokens → Add new token.',
        `Token name: ${r.name}. GitLab shows it as a bot user named group_<id>_bot_… whose display name is ${r.name}.`,
        `Role: ${r.level}. Scopes: ${r.scopes}. ${EXPIRY}`,
        ...extra,
        'Press Create group access token, copy the token (GitLab shows it once) and paste it below.',
        'gitlab.com: access tokens need the Premium or Ultimate plan. On a free gitlab.com group use a separate user instead.',
      ],
    },
    {
      id: 'project', label: 'Project access token', form: 'token',
      summary: 'One repository only. Made by a Maintainer or Owner of the project.',
      steps: [
        'Open the project (you need Maintainer or Owner in it): Settings → Access tokens → Add new token.',
        `Token name: ${r.name}. GitLab shows it as a bot user named project_<id>_bot_….`,
        `Role: ${r.level}. Scopes: ${r.scopes}. ${EXPIRY}`,
        ...extra,
        'Press Create project access token, copy the token and paste it below.',
        "A project token's bot cannot reach any other project: for several repositories use a group token, or one project token per repository.",
        'gitlab.com: project access tokens also need the Premium or Ultimate plan.',
      ],
    },
    {
      id: 'user', label: 'Separate user', form: 'token',
      summary: 'Only on a GitLab where you are the admin.',
      steps: [
        `Admin area → Users → New user, for example ${r.name}; set a password for it.`,
        `In the project or group: Manage → Members → Invite members, pick the user, role ${r.level}.`,
        'Sign in as that user, open Edit profile → Access tokens (https://{host}/-/user_settings/personal_access_tokens) → Add new token.',
        `Scopes: ${r.scopes}. ${EXPIRY}`,
        ...extra,
        'Copy the token and paste it below.',
      ],
    },
  ]
}

const OPERATOR_NOTE_GITLAB = {
  line: 'Prefer an account with Developer rights on this repository, if you can.',
  steps: [
    'Your token is stored on this machine, and crews run as the same user of this machine. A token with Maintainer or Owner rights could unprotect the branch or merge.',
    'If your team has it, use the account of a person with Developer rights here; approvals still count. Verify warns when the operator token has Maintainer or Owner rights.',
    'Give the token a short expiry and never point a machine role at it.',
  ],
}
const OPERATOR_NOTE_GITHUB = {
  line: 'Prefer an account with Write rights on this repository, if you can.',
  steps: [
    'Your token is stored on this machine, and crews run as the same user of this machine. A token with Maintain or Admin rights could change the branch rules or merge.',
    'If your team has it, use the account of a person with Write here, and give the token only the permissions below; reviews still count. Verify warns when the operator token has Maintain or Admin rights.',
    'Give the token a short expiry and never point a machine role at it.',
  ],
}

/** Why a role's GitHub permissions are what they are, where the list alone surprises. */
const GITHUB_WHY: Partial<Record<Exclude<Role, 'operator'>, string>> = {
  // The shims refuse agents' pushes and pull requests as automation (T21).
  automation: 'Issues is Read and write so that a chat outside a crew can comment on an issue and set ordinary labels, as it did before such a chat acted as you (#379); no chat uses this account now.',
  // GitHub lists "Merge a pull request" under Contents: write; the merger only reads pull requests and reviews.
  merger: 'GitHub counts merging under Contents; the merger only reads pull requests and reviews.',
}
const GITHUB_NAME: Record<Exclude<Role, 'operator'>, string> = {
  automation: '<you>-ee-<repo>-automation', triager: '<you>-ee-<repo>-triager', merger: '<you>-ee-<repo>-merger', crew: '<you>-ee-<repo>-crew-<name>',
}

function githubVariants(role: Exclude<Role, 'operator'>): RoleVariant[] {
  const perms = githubLine(P[role].github)
  const why = GITHUB_WHY[role] ? [GITHUB_WHY[role] as string] : []
  const merger = role === 'merger' ? [
    'Protect the default branch: repository Settings → Branches → Add branch protection rule (or Rules → Rulesets): require a pull request, require review from Code Owners, require approval of the most recent push. Add a CODEOWNERS file that lists only people, so no App\'s approval counts.',
    'In an organization, also restrict who can push to the default branch to people and the merger.',
  ] : []
  const crew = role === 'crew' ? ['Make one App per crew: each crew needs a login of its own.'] : []
  const options = githubOptions(role)
  const readable = role === 'merger' || role === 'triager'
    ? ['Verify shows an App\'s access as "not readable": an installation token cannot read its own repository role. Check the permissions by hand: repository Settings → GitHub Apps → Configure.']
    : []
  return [
    {
      id: 'app', label: 'GitHub App', form: 'app',
      summary: 'Recommended. You create it in your own GitHub settings; no second account needed.',
      steps: [
        'Open https://github.com/settings/apps/new (menu: your avatar → Settings → Developer settings → GitHub Apps → New GitHub App). For a repository of an organization use https://github.com/organizations/<org>/settings/apps/new (needs the organization\'s Owner or an App manager).',
        `GitHub App name: ${GITHUB_NAME[role]} (names are unique on all of GitHub; add a suffix if it is taken). Homepage URL: your repository's address.`,
        'Webhook: untick Active.',
        `Permissions → Repository permissions: ${perms}. Metadata: Read-only is set by itself. Leave everything else at No access.`,
        ...why,
        ...options,
        'Where can this GitHub App be installed?: Only on this account. Press Create GitHub App.',
        'On the page that opens, copy the App ID (under About) into App ID below.',
        'Further down, Private keys → Generate a private key. The browser downloads a .pem file; pick it below.',
        'In the left menu, Install App → Install next to the account that owns the repository → Only select repositories → pick the repository → Install.',
        'The address of the page you land on ends with /installations/<number>: that number is the Installation ID.',
        'In an organization where you are not an Owner, GitHub shows Request instead of Install: an Owner must approve it before the installation exists.',
        ...merger,
        ...crew,
        ...readable,
        'Press Save, then Verify: it should say "Signs in as <name>[bot] (GitHub App, renews itself)".',
      ],
    },
    {
      id: 'token', label: 'Token of a second account', form: 'token',
      summary: 'Fallback when you cannot create Apps: a second, real GitHub account.',
      steps: [
        'Create or pick a second GitHub account for this role. GitHub allows one free machine account per person, so use this way for one role at most and GitHub Apps for the others.',
        `Invite it: repository Settings → Collaborators (organization: Collaborators and teams) → Add people, role ${role === 'triager' ? 'Triage (an organization offers it; on a personal repository collaborators get only Write, which verify refuses for the triager, so use the App there)' : 'Write'}. Not Maintain or Admin. Sign in as it and accept the invitation.`,
        'As that account: avatar → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token (https://github.com/settings/personal-access-tokens/new).',
        `Resource owner: the owner of the repository. Expiration: up to a year; this page warns 14 days before it. Repository access: Only select repositories → this repository. Permissions: ${perms}.`,
        ...options,
        'In an organization the token may wait for the organization\'s approval; until then GitHub refuses it.',
        'A repository under a personal account does not take fine-grained tokens of collaborators: use a classic token (https://github.com/settings/tokens, scope `repo`) there.',
        ...merger,
        ...crew,
        'Press Generate token, copy it (GitHub shows it once) and paste it below.',
      ],
    },
  ]
}

function guide(label: string, what: string, account: string, variants: RoleVariant[], note?: RoleGuide['note']): RoleGuide {
  return { label, what, account, app: variants.some((v) => v.form === 'app'), variants, steps: variants[0].steps, ...(note ? { note } : {}) }
}

const WHAT: Record<Role, [string, string]> = {
  operator: ['You (operator)', 'What you do in this dashboard: comments, labels, approvals.'],
  automation: ['Automation', "The app's background work: reading issues, claims, sync."],
  triager: ['Triager', 'The triage crew: sets tier labels on new issues.'],
  merger: ['Merger', 'Merges after a person approved. The only non-person allowed to merge.'],
  crew: ['Crew', 'Writes code: pushes a branch and opens a merge or pull request. Never merges.'],
}

const GITLAB: Record<Role, RoleGuide> = {
  operator: guide(...WHAT.operator, 'your own account', [{
    id: 'token', label: 'Your personal access token', form: 'token',
    summary: 'Your own account, not a bot: the merger counts only approvals by people.',
    steps: [
      'Use your own GitLab account, not a bot: the merger counts only approvals by people, so your approval must come from you.',
      'Open https://{host}/-/user_settings/personal_access_tokens (avatar → Edit profile → Access tokens; GitLab 15 and older: /-/profile/personal_access_tokens) → Add new token.',
      `Scopes: ${gitlabScopes('operator')}. ${EXPIRY}`,
      'Press Create personal access token, copy it and paste it below.',
    ],
  }], OPERATOR_NOTE_GITLAB),
  automation: guide(...WHAT.automation, 'a group access token named ee-automation', gitlabVariants('automation')),
  triager: guide(...WHAT.triager, 'a group access token named ee-triager', gitlabVariants('triager')),
  merger: guide(...WHAT.merger, 'a group access token named ee-merger', gitlabVariants('merger')),
  crew: guide(...WHAT.crew, 'a group access token named ee-crew-<name>', gitlabVariants('crew')),
}

const GITHUB: Record<Role, RoleGuide> = {
  operator: guide(...WHAT.operator, 'your own account', [{
    id: 'token', label: 'Your fine-grained token', form: 'token',
    summary: 'Your own account, not an App: the merger counts only approvals by people.',
    steps: [
      'Use your own GitHub account, not an App or a bot: the merger counts only approvals by people, so your review must come from you.',
      'Open https://github.com/settings/personal-access-tokens/new (avatar → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token).',
      'Token name: issue-radar-ee. Resource owner: the owner of the repository. Expiration: up to a year; this page warns 14 days before it.',
      'Repository access: Only select repositories → the repository you connect in step 5.',
      `Permissions → Repository permissions: ${githubLine(P.operator.github)} (Metadata: Read-only is set by itself). The app asks for nothing more.`,
      ...githubOptions('operator'),
      'In an organization, a fine-grained token may need the organization\'s approval (organization Settings → Personal access tokens), or the organization may block them; until then GitHub refuses it.',
      'A repository you only collaborate on under someone\'s personal account does not take fine-grained tokens: use a classic token (https://github.com/settings/tokens) with the scope `repo`.',
      'Press Generate token, copy it (GitHub shows it once) and paste it below.',
    ],
  }], OPERATOR_NOTE_GITHUB),
  automation: guide(...WHAT.automation, 'a GitHub App, e.g. <you>-ee-<repo>-automation', githubVariants('automation')),
  triager: guide(...WHAT.triager, 'a GitHub App, e.g. <you>-ee-<repo>-triager', githubVariants('triager')),
  merger: guide(...WHAT.merger, 'a GitHub App, e.g. <you>-ee-<repo>-merger', githubVariants('merger')),
  crew: guide(...WHAT.crew, 'a GitHub App, e.g. <you>-ee-<repo>-crew-alpha', githubVariants('crew')),
}

function hostIn(steps: string[], host: string): string[] {
  return steps.map((s) => s.split('{host}').join(host || '<host>'))
}

export function roleGuide(kind: ForgeKind, role: Role, host: string): RoleGuide {
  const g = (kind === 'github' ? GITHUB : GITLAB)[role]
  const variants = g.variants.map((v) => ({ ...v, steps: hostIn(v.steps, host) }))
  return { ...g, variants, steps: variants[0].steps }
}

/** What to create for one account, in one line (the repository's "what is left" block). */
export function accountHint(kind: ForgeKind, role: Role, project: string): string {
  if (kind === 'github') {
    return role === 'operator' ? 'Your personal access token for this repository.'
      : 'A GitHub App installed on this repository: its App ID, installation ID and private key file.'
  }
  const scopes = `scope${P[role].gitlab.scopes.length > 1 ? 's' : ''} ${gitlabScopes(role, '')}`
  if (role === 'operator') return `Your personal access token, ${scopes}.`
  if (role === 'crew') return `Project access token of ${project}, role ${P.crew.gitlab.level_name}, ${scopes}.`
  return `Group access token, role ${P[role].gitlab.level_name}, ${scopes}.`
}

/** Where the machine roles' accounts are made, behind "Where do I create these …?" in that block. */
export function whereToCreateAccounts(kind: ForgeKind, project: string): string {
  return kind === 'github'
    ? 'On GitHub open Settings → Developer settings → GitHub Apps → New GitHub App. Create one App per line above, install each on this repository and download its private key.'
    : `In GitLab open the group ${project.split('/')[0]} → Settings → Access tokens → Add new token. Create one token per line above. On GitLab Premium or Ultimate give the merger ${P.merger.gitlab.premium_level_name} and name it under "Allowed to merge" of the protected branch.`
}

// ───────────────────────────────────────────────────────────────────────────
// ACCOUNTS CREATED FOR YOU (GitLab): the repository block's "Create the accounts
// for me", its refusals and failures, and the words the Accounts page shares.
// Keep this block together: the Accounts page adds its own texts in another one.
// ───────────────────────────────────────────────────────────────────────────

const COUNT_WORD = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine']
/** `three`, `Three`; a number past nine stays a number. */
export function countWord(n: number, capital = false): string {
  const w = COUNT_WORD[n] ?? String(n)
  return capital ? w.charAt(0).toUpperCase() + w.slice(1) : w
}

/** `Nov 11, 2027` for a date or a time the routes answer; the value itself when it is neither. */
export function accountDate(at: string): string {
  // A plain date is a day, not midnight UTC: it must not move with the time zone.
  const d = new Date(/^\d{4}-\d\d-\d\d$/.test(at) ? `${at}T00:00:00` : at)
  return Number.isNaN(d.getTime()) ? at : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

/** The fixed words of the create-for-me lines. */
export const CREATE_COPY = {
  button: 'Create the accounts for me',
  creating: 'Creating…',
  stay: 'Stay on this page. This takes a few seconds.',
  pasteAll: 'I already have tokens: paste them instead',
  pasteOne: 'I already have a token: paste it instead',
  crewButton: 'Create its account',
  crewsButton: 'Create their accounts',
  nothingToCreate: 'Nothing to create.',
  crewAccountComes: 'Its account is created with it.',
  missingButton: 'Create the missing accounts',
} as const

/** What one account's row says on the right while the accounts are created. */
export type CreateRowState = 'todo' | 'next' | 'creating' | 'done' | 'failed'
export const CREATE_ROW_WORD: Record<CreateRowState, string> = {
  todo: '', next: 'next', creating: 'creating…', done: 'created and stored', failed: 'not created',
}

/** `Developer, scope api`; `Developer, scopes api and write_repository`. */
export function accountLevel(access: string, scopes: readonly string[]): string {
  return scopes.length ? `${access}, scope${scopes.length === 1 ? '' : 's'} ${scopes.join(' and ')}` : access
}

/** What the create routes know about where the accounts are made, and as whom. */
export interface CreateWhere {
  scope: 'group' | 'project'
  /** The group or the project the tokens belong to. */
  scopedTo: string
  login?: string
  access?: string
  /** A date as the routes answer it. */
  expiresAt?: string
}

/** The sentence under the list: what kind, where, whose rights, how far they reach, the expiry, never shown. */
export function createSentence(count: number, w: CreateWhere): string {
  const many = count !== 1
  const tokens = `${countWord(count, true)} ${w.scope} access token${many ? 's' : ''}`
  const where = w.scope === 'group' ? `in the group ${w.scopedTo}` : `in ${w.scopedTo}`
  const who = w.login ? ` (${w.login}${w.access ? `, ${w.access}` : ''})` : ''
  const reach = w.scope === 'group' ? 'for every repository of that group' : 'for this repository only'
  const expiry = w.expiresAt ? ` and expire${many ? '' : 's'} on ${accountDate(w.expiresAt)}` : ''
  return `${tokens} ${where}, made with your account${who}. ${many ? 'They work' : 'It works'} ${reach}${expiry}. `
    + `${many ? 'Each token goes' : 'The token goes'} from GitLab straight into this machine's storage and is never shown.`
}

/** The one sentence for a crew's account, in place of its token field. */
export function crewCreateSentence(account: { name: string; access: string; scopes: readonly string[] }, w: CreateWhere): string {
  const where = w.scope === 'group' ? `in the group ${w.scopedTo}` : `in ${w.scopedTo}`
  const level = account.scopes.length ? `role ${account.access}, scope${account.scopes.length === 1 ? '' : 's'} ${account.scopes.join(' and ')}` : `role ${account.access}`
  return `One ${w.scope} access token ${where} named ${account.name}: ${level}${w.expiresAt ? `, expires on ${accountDate(w.expiresAt)}` : ''}.`
}

/** `Creating the accounts: 1 of 3`. */
export function creatingTitle(done: number, total: number): string {
  return total === 1 ? 'Creating the account' : `Creating the accounts: ${done} of ${total}`
}

/** `Two of three accounts are created`. */
export function partlyCreatedTitle(done: number, total: number): string {
  return `${countWord(done, true)} of ${countWord(total)} accounts ${done === 1 ? 'is' : 'are'} created`
}

type MachineRole = Exclude<Role, 'operator'>
/** Who an account is for, as the sentences name it. */
export interface AccountOwner { role: MachineRole; crewName?: string }

const OWNER = (o: AccountOwner) => (o.role === 'crew' ? `crew ${o.crewName ?? ''}`.trim() : o.role === 'automation' ? 'automation' : `the ${o.role}`)
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
/** `a merger token`, `an automation token`, `a token for crew Gamma`. */
const tokenFor = (o: AccountOwner) => (o.role === 'crew' ? `a token for ${OWNER(o)}` : `${o.role === 'automation' ? 'an' : 'a'} ${o.role} token`)

/** What stays undone while one account is missing. */
export function missingAccountCopy(o: AccountOwner): string {
  switch (o.role) {
    case 'merger': return 'The merger is missing. Nothing is merged without it.'
    case 'automation': return 'Automation is missing. Automatic steps do not run without it.'
    case 'triager': return 'The triager is missing. New issues are not triaged without it.'
    default: return `${cap(OWNER(o))} has no account, so it cannot start.`
  }
}
export function missingAccountsCopy(count: number): string {
  return `${countWord(count, true)} accounts are missing. Issues are not picked up and nothing is merged without them.`
}
/** `Create the merger account`. */
export function createOneButton(o: AccountOwner): string {
  return o.role === 'crew' ? CREATE_COPY.crewButton : `Create the ${o.role} account`
}
/** `Paste a merger token instead`. */
export function pasteOneInstead(o: AccountOwner): string {
  return `Paste ${tokenFor(o)} instead`
}

/** The done line of accounts the app created: when, which, until when. */
export function createdLineCopy(when: string, names: readonly string[], expiresAt?: string | null): string {
  const one = names.length === 1
  return `Created ${when} and stored on this machine: ${names.join(', ')}.${expiresAt ? ` ${one ? 'It expires' : 'They expire'} on ${accountDate(expiresAt)}.` : ''}`
}

/** Not a failure: the code host allows a shorter life than the one asked for. */
export function shorterExpiryCopy(days: number, count: number, expiresAt: string): string {
  return `This GitLab allows tokens for ${days} days at most, so ${count === 1 ? 'the account expires' : 'the accounts expire'} on ${accountDate(expiresAt)}.`
}

/** What `POST /accounts/plan` knows when it answers that nothing can be created. */
export interface CannotCreateContext {
  /** `group/name`. */
  project: string
  /** How many accounts the line is about. */
  count: number
  login?: string
  /** The person's role there, when the route says it. */
  access?: string
}

const article = (word: string) => (/^[aeiou]/i.test(word) ? 'an' : 'a')

/** Why the paste fields stay (`reason` of the plan), and what to do. Null for a
 * reason that needs no box: a code host where nothing is created this way. */
export function cannotCreateCopy(reason: string | undefined, ctx: CannotCreateContext): ProblemCopy | null {
  if (reason === 'forge_unsupported') return null
  const one = ctx.count === 1
  const group = ctx.project.split('/').slice(0, -1).join('/') || ctx.project
  const tokens = one ? 'the token' : `the ${countWord(ctx.count)} tokens`
  const paste = one ? 'paste it below' : 'paste them below'
  const you = ctx.login ? `Your account ${ctx.login}` : 'Your account'
  const title = one ? 'This account cannot be created for you here.' : 'These accounts cannot be created for you here.'
  const fix = ((): string => {
    switch (reason) {
      case 'not_maintainer':
        return ctx.access
          ? `${you} is ${article(ctx.access)} ${ctx.access} in ${ctx.project}, and GitLab lets only a Maintainer or an Owner create access tokens. Ask one of them to create ${tokens}, then ${paste}.`
          : `${you} is not a Maintainer or an Owner in ${ctx.project}, and GitLab lets only them create access tokens. Ask one of them to create ${tokens}, then ${paste}.`
      case 'plan_has_no_tokens':
        return `The group ${group} is on the GitLab.com Free plan, which has no group or project access tokens. Use a separate GitLab user for ${one ? 'this' : 'each'} account and paste its token below.`
      case 'tokens_disabled':
        return `The group ${group} does not allow new access tokens (a setting of its Owner). Ask the Owner to allow them or to create ${tokens}, then ${paste}.`
      case 'operator_not_a_person':
        return `You connected with an access token of a bot, not with your own account. GitLab does not let one access token create another. Replace it with your personal access token under "Your account", or paste ${tokens} below.`
      case 'token_scope':
        return `Your access token may not create access tokens: it does not have the api scope. Create ${tokens} on GitLab yourself, then ${paste}.`
      default:
        return `Issue Radar could not find out whether your account may create access tokens in ${ctx.project}. Create ${tokens} on GitLab yourself, then ${paste}.`
    }
  })()
  return { title, fix }
}

/** What a refused or failed `POST /accounts/create` carries besides its code. */
export interface CreateFailureContext {
  /** `group/name`. */
  project: string
  /** `reason` of `account_create_refused`. */
  reason?: string
  /** `revoked` of `account_not_stored`: whether the new token was revoked again. */
  revoked?: boolean
  /** The token's name on the code host, to delete it by hand when it was not revoked. */
  name?: string
  /** `made` of `forge_error`: `no` when it is known that nothing was made on the code
   * host; `unknown` when the create call got no answer or an error, so the token may
   * exist. No field (an older gateway) reads as `unknown`. */
  made?: string
  /** The HTTP status: `credential_unreadable` is 409 for a gateway without a secrets vault
   * for the merger, 400 for an existing account that could not be checked. */
  status?: number
  /** `detail` of `account_create_refused`: the code host's own sentence, shown under the page's. */
  detail?: string
}

/** The names the app gives the GitLab tokens it creates for the roles, in the order of the block. */
export const CREATED_ROLE_NAMES: readonly string[] = (['automation', 'triager', 'merger'] as const).map((r) => GITLAB_ROLES[r].name)

/** The code host's own sentence about a refusal, as one line of plain text under the page's
 * sentence: line breaks folded, cut to 300 characters. Empty when there is none. */
export function forgeSaidCopy(detail: string | undefined): string {
  const text = (detail ?? '').replace(/\s+/g, ' ').trim()
  return text ? `GitLab's answer: ${text.length > 300 ? `${text.slice(0, 300)}…` : text}` : ''
}

/** One account that was not created: what happened, what is left on GitLab, what to do. */
export function createFailureCopy(code: string, o: AccountOwner, ctx: CreateFailureContext): ProblemCopy {
  const who = OWNER(o)
  const whose = `${who}'s`
  const group = ctx.project.split('/').slice(0, -1).join('/') || ctx.project
  const alt = tokenFor(o)
  const named = ctx.name ? ` named ${ctx.name}` : ''
  const notCreated = `${cap(whose)} account was not created.`
  switch (code) {
    case 'forge_error':
      // "Nothing was left" only when the gateway says so (`made: "no"`), and only about this try: GitLab
      // keeps listing revoked tokens, and makes a second token under a name that exists, so the page
      // never says that no token of that name exists. Otherwise the create call got no answer or an
      // error and GitLab may have made the token: the one to revoke is the active one created just now.
      return ctx.made === 'no'
        ? {
            title: `GitLab did not answer while ${whose} account was being created.`,
            fix: `GitLab made no ${o.role === 'crew' ? `token for ${who}` : `${o.role} token`} this time, so nothing was left half-made. Try again in a moment.`,
          }
        : {
            title: `GitLab did not answer, or answered with an error, while ${whose} account was being created.`,
            fix: `Nothing was stored here, but GitLab may have made the token. If GitLab lists an active token${named} created just now (Settings → Access tokens), revoke it, then try again.`,
          }
    case 'account_create_refused': {
      const why: Record<string, string> = {
        not_maintainer: `Your account may not create access tokens there: that takes a Maintainer or an Owner. Ask an Owner of ${group} to create it, or paste ${alt}.`,
        plan_has_no_tokens: `The group ${group} is on the GitLab.com Free plan, which has no group or project access tokens. Use a separate GitLab user and paste ${alt}.`,
        tokens_disabled: `The group ${group} does not allow new access tokens (a setting of its Owner). Ask the Owner to allow them, or paste ${alt}.`,
        operator_not_a_person: `You connected with an access token of a bot, and GitLab does not let one access token create another. Paste ${alt}.`,
        token_scope: `Your access token does not have the api scope. Create the token on GitLab yourself and paste it.`,
      }
      // Never "GitLab refused": most of these refusals are the gateway's own, before GitLab is asked
      // (the person's rights as the plan read them), and the answer does not say which it was.
      // A refusal without a name of its own: GitLab's own sentence is shown under this one when the answer carries it.
      return { title: `${cap(whose)} account could not be created.`, fix: why[ctx.reason ?? ''] ?? `${forgeSaidCopy(ctx.detail) ? "GitLab's answer is below." : 'Details say why.'} You can also paste ${alt}.` }
    }
    case 'credential_rejected':
      return { title: notCreated, fix: `GitLab refused an access token this needs. Details say which: replace your own under "Your account", or paste ${alt}.` }
    case 'credential_unreadable':
      // 409: this gateway has no secrets vault, so the merger is not created here. GitLab was not asked.
      return ctx.status === 409
        ? { title: notCreated, fix: `This Kiro Crew has no secrets vault to keep ${whose} token in, so it is not created here. Create the token on GitLab and paste it.` }
        : { title: notCreated, fix: `An access token stored on this machine could not be read. Details name it: store it again, or paste ${alt}.` }
    case 'config_invalid':
      // Several causes share this code (the accounts changed meanwhile, the setup data is not valid): Details say which.
      return { title: notCreated, fix: 'The setup data of this gateway did not allow it. Details say why: if the accounts of this repository changed meanwhile, try again.' }
    case 'crew_not_found':
      return { title: notCreated, fix: 'This crew is not in this repository any more. Reload the page.' }
    case 'binding_not_found':
      return { title: notCreated, fix: 'This repository is not connected any more. Reload the page.' }
    case 'account_not_stored': {
      const title = `${cap(whose)} token was created but could not be stored.`
      if (ctx.revoked) {
        return {
          title,
          fix: o.role === 'merger'
            ? "Kiro Crew's secrets vault did not take it, so the token was revoked on GitLab again: no working token is left there. Open Settings → Secrets, then try again."
            : "This machine's storage did not take it, so the token was revoked on GitLab again: no working token is left there. Try again.",
        }
      }
      return {
        title,
        fix: ctx.revoked === false
          // GitLab keeps listing revoked tokens, and several can carry one name: the one meant is active and new.
          ? `It could not be revoked on GitLab either, so a working token is still there. Revoke the active access token${named} created just now on GitLab (Settings → Access tokens), then try again.`
          // The answer did not say: the person looks.
          : `It may still work on GitLab. Look there for an active access token${named} created just now (Settings → Access tokens) and revoke it, then try again.`,
      }
    }
    default:
      return problemCopy(code)
  }
}

/** What stops when an account is removed (`effect` of the remove preview), and where. */
export type RemoveEffect = 'merging' | 'automation' | 'triage' | 'crew' | 'own_actions'

const listOf = (items: readonly string[]) => (items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`)

/** *then*: what the preview says acts in the account's place (`nothing`, `automation`, `owner_login`). Where
 * something takes over, the sentence says that and not that the work stops. */
export function removeStopsCopy(effect: RemoveEffect | null, projects: readonly string[], crewName?: string, then?: string): string {
  if (!effect || !projects.length) return 'Nothing uses it, so nothing stops.'
  const where = listOf(projects)
  if (then === 'automation') return `${effect === 'triage' ? 'Triage' : 'What this account does'} in ${where} is then done by the automation account.`
  if (then === 'owner_login') return `${effect === 'automation' ? 'The automatic steps' : 'What this account does'} in ${where} then run under this computer's own sign-in, not as this account.`
  // A word a newer gateway uses: only what is sure.
  if (then !== undefined && then !== 'nothing') return `This account is no longer used in ${where}.`
  switch (effect) {
    case 'merging': return `Merging stops in ${where}: approved merge requests stay open until a new merger account exists.`
    case 'automation': return `Automatic steps stop in ${where}: issues are no longer read or claimed.`
    case 'triage': return `Triage stops in ${where}: new issues get no tier label until a new triager account exists.`
    case 'crew': return `${crewName ? `Crew ${crewName}` : 'The crew'} stops working in ${where}: it can no longer push or open merge requests.`
    case 'own_actions': return `Your own actions stop in ${where}: comments, labels and approvals from this dashboard fail.`
    // An effect a newer gateway names.
    default: return `What this account does stops in ${where}.`
  }
}

/** The same for a use on the code host that no repository takes (the fallback account). */
export function removeStopsOnHostCopy(host: string | null, then?: string): string {
  const on = `Roles without an account of their own on ${codeHost(host)} no longer use it`
  return then === 'owner_login' ? `${on}: what they did then runs under this computer's own sign-in.` : `${on}.`
}

/** The code host by its address, or in words where the list does not know it. */
export const codeHost = (host: string | null | undefined) => host || 'the code host'

/** The state of an account in a word, and the badge colour it gets. */
export type AccountState = 'working' | 'expiring' | 'expired' | 'rejected' | 'unknown' | 'unused'
export const ACCOUNT_STATE: Record<AccountState, { word: string; badge: 'ok' | 'warn' | 'err' | 'muted' }> = {
  working: { word: 'working', badge: 'ok' },
  expiring: { word: 'expires soon', badge: 'warn' },
  expired: { word: 'expired', badge: 'err' },
  rejected: { word: 'rejected', badge: 'err' },
  unknown: { word: 'not checked', badge: 'muted' },
  unused: { word: 'not used', badge: 'muted' },
}

// ─────────────────────────── end of ACCOUNTS CREATED FOR YOU ───────────────────────────

/** The other steps of the page: one short line each, and a how-to per forge
 * shown only when opened. Keys are the page's step names. */
export type HowToStep = 'single-login' | 'check' | 'gateway' | 'shims' | 'forge' | 'repository' | 'crews' | 'verify' | 'acting' | 'steps'

/** The same on both forges: the switches are about gateways, not the code host. */
const GATEWAY_HOWTO = [
      'Crews on both gateways work at the same time and share issues through their claims.',
      'Who merges and who triages a repository is set in its own block, "Merging and triage", on its settings page, and nowhere else: a gateway does each where the row has an account of its own and its switch is on. A repository connected here starts with both off.',
      'To move one to another gateway: copy the token in that block here, paste it in the same block there, switch it on there and off here. When you upgrade, upgrade the gateways that merge no repository first and the one that merges last.',
      'Two gateways that both do it are harmless: the triager skips an issue that already has a tier or a triage comment, and the merger never merges a request twice.',
    ]

const STEP_HOWTO: Record<HowToStep, Record<ForgeKind, string[]>> = {
  'single-login': {
    gitlab: [
      'Everything runs under your own glab login. GitLab shows every comment, push and merge request as you.',
      "A crew's approval looks like yours, so the built-in merger stays off: you merge by hand.",
      'Come back to this page any time to give each role its own access token.',
    ],
    github: [
      'Everything runs under your own gh login. GitHub shows every comment, push and pull request as you.',
      "A crew's review looks like yours, so the built-in merger stays off: you merge by hand.",
      'Come back to this page any time to give each role its own GitHub App.',
    ],
  },
  check: {
    gitlab: ['Each problem below names its fix. Fix them top to bottom, then press Check again.', 'A token that expires within 14 days shows here too; renew it in step 4.'],
    github: ['Each problem below names its fix. Fix them top to bottom, then press Check again.', 'A personal token that expires within 14 days shows here too; renew it in step 4. GitHub App tokens renew themselves.'],
  },
  gateway: {
    gitlab: GATEWAY_HOWTO,
    github: GATEWAY_HOWTO,
  },
  shims: {
    gitlab: ['Press Install shims. They put small glab and git programs first on the gateway\'s PATH, which hand each crew its own token.', 'If step 1 then says a login shell finds the real programs first, add the line it shows to your login profile and restart the gateway.'],
    github: ['Press Install shims. They put small gh and git programs first on the gateway\'s PATH, which hand each crew its own App token.', 'If step 1 then says a login shell finds the real programs first, add the line it shows to your login profile and restart the gateway.'],
  },
  forge: {
    gitlab: ['Pick GitLab and type the host name only, for example gitlab.example.com (no https://, no path).', 'A host other than gitlab.com must be allowed once: the error then shows the exact `kirocrew config set dashboard.gitlab_hosts` command.'],
    github: ['Pick GitHub (github.com) and press Add. This version supports github.com only, not GitHub Enterprise Server.'],
  },
  repository: {
    gitlab: ['Copy the project path from the project page address: https://gitlab.example.com/group/sub/name → group/sub/name.', 'It is read with your operator token, so add that one in step 4 first. A project the token cannot see answers "not found".'],
    github: ['Copy owner/name from the repository address: https://github.com/acme/factorycrew → acme/factorycrew.', 'It is read with your operator token, so add that one in step 4 first; a fine-grained token must list this repository under Repository access.'],
  },
  crews: {
    gitlab: ['Create the crews on the repository\'s Crews page first; each shows up here.', `Give each crew its own access token (${P.crew.gitlab.level_name}, scopes ${gitlabScopes('crew')}); "How do I get this?" on each crew has the steps. A triage crew uses the triager's reference.`],
    github: ['Create the crews on the repository\'s Crews page first; each shows up here.', `Give each crew its own GitHub App (${githubLine(P.crew.github)}); "How do I get this?" on each crew has the steps. A triage crew uses the triager's reference.`],
  },
  verify: {
    gitlab: ['Press Verify the repository. Each role signs in with its own token; the table shows its login, its access and when its token expires.', 'Crews and automation must be below Maintainer, the triager Reporter, the merger able to merge. Each problem names its fix; fix it on GitLab, then verify again.'],
    github: ['Press Verify the repository. Each role signs in with its own App or token; the table shows its login and access.', 'An App\'s access shows as "not readable": its token cannot read its own role. Check it by hand: repository Settings → GitHub Apps → Configure. Each problem names its fix; fix it on GitHub, then verify again.'],
  },
  acting: {
    gitlab: ['This is what GitLab will show: who your actions, the background work, the merges and each crew are recorded as. Every line should name a different account, and yours only for you.'],
    github: ['This is what GitHub will show: who your actions, the background work, the merges and each crew are recorded as. Apps show as <name>[bot]; yours should appear only for you.'],
  },
  steps: {
    gitlab: ['Steps such as the merger run on a schedule under their own role. Each shows its last run; Run now runs it once.', 'A step is configured in the repository\'s config (ee-config); the merger reads its rules from a file on the default branch.'],
    github: ['Steps such as the merger run on a schedule under their own role. Each shows its last run; Run now runs it once.', 'A step is configured in the repository\'s config (ee-config); the merger reads its rules from a file on the default branch.'],
  },
}

/** How to make the code host itself need a person's approval (T18c). `gitlab-ce`:
 * GitLab Free / Community Edition, which has no approval rules. */
export type GateHowTo = ForgeKind | 'gitlab-ce'

const GATE_HOWTO: Record<GateHowTo, { line: string; steps: string[] }> = {
  github: {
    line: 'A branch ruleset that needs a code owner\'s review, with only people as code owners, and that the merger App cannot bypass. Needs admin on the repository (the owner of a personal repository has it); no organization admin.',
    steps: [
      'On the default branch, add `.github/CODEOWNERS` with the line `* @<person> @<person>`: the people listed in `humans` of the repository\'s factory.yml, never a crew, bot or App account. The last matching line wins, so every line after `*` must also name people only and never leave a path without an owner. A plain approval counts from any account with write access, crews included; a code owner\'s does not.',
      'Open the repository → Settings → Rules → Rulesets → New ruleset → New branch ruleset.',
      'Enforcement status: Active. Target branches: Add target → Include default branch.',
      'Bypass list: leave it empty. The merger App, and any crew App, must not be in it.',
      'Branch rules: turn on Require a pull request before merging, set Required approvals to 1, and tick Dismiss stale pull request approvals when new commits are pushed and Require review from Code Owners (Require approval of the most recent reviewable push is a good addition).',
      'Create. The merger App needs no Administration permission (with it, it could change the ruleset). Then press Verify the repository: the approval rule shows enforced.',
      'Branch protection (Settings → Branches) works too: the same review settings, nobody under Allow specified actors to bypass, and Do not allow bypassing the above settings ticked. Reading it needs admin, so Verify may say it could not be read.',
    ],
  },
  gitlab: {
    line: 'An approval rule only people can satisfy, which the merger can neither change nor skip (GitLab Premium or Ultimate). A project Maintainer sets it; no admin needed.',
    steps: [
      'Open the project → Settings → Merge requests → Merge request approvals → Add approval rule.',
      'Rule name: humans. Target branch: the default branch (or All protected branches). Required number of approvals: 1. Add approvers: the people listed in `humans` of the repository\'s factory.yml, as users. Not a group that holds the crews\' or other access tokens\' bots. Save.',
      'Under Approval settings tick Prevent approval by merge request creator and Prevent editing approval rules in merge requests, and choose to remove all approvals when a commit is added. Save changes.',
      'A Maintainer can change these rules, so the merger must not be one: give the merger\'s token the Developer role, and under Settings → Repository → Protected branches set the default branch to Allowed to push and merge: No one, Allowed to merge: the merger\'s bot user only.',
      'Press Verify the repository: the approval rule shows enforced.',
    ],
  },
  'gitlab-ce': {
    line: 'GitLab Free and Community Edition have no approval rules: the code host cannot stop a merge by itself. A known limit.',
    steps: [
      'What still holds: the default branch is protected and no crew, triager or automation account may merge (Settings → Repository → Protected branches: Allowed to merge: Maintainers, and none of those accounts is Maintainer). Crews cannot merge with their own tokens.',
      'What does not: the merger\'s check that one of `humans` approved is code in this gateway. Its token sits in Kiro Crew\'s vault, which crews cannot read, but a crew on this OS user can change the gateway\'s code and data (INSTALL.md, "Known limits").',
      'Where that matters, move the project to GitLab Premium or Ultimate (or GitHub) and add the approval rule there.',
    ],
  },
}

export function gateHowTo(kind: GateHowTo): { line: string; steps: string[] } {
  return GATE_HOWTO[kind]
}

export function stepHowTo(step: HowToStep, kind: ForgeKind): string[] {
  return STEP_HOWTO[step][kind]
}

/** Every (step, forge, variant) the page can show, for the coverage test. */
export function howToMatrix(): { step: string; forge: ForgeKind; variant: string; steps: string[] }[] {
  const out: { step: string; forge: ForgeKind; variant: string; steps: string[] }[] = []
  for (const forge of ['gitlab', 'github'] as const) {
    for (const step of Object.keys(STEP_HOWTO) as HowToStep[]) out.push({ step, forge, variant: '-', steps: stepHowTo(step, forge) })
    out.push({ step: 'forge-gate', forge, variant: '-', steps: gateHowTo(forge).steps })
    if (forge === 'gitlab') out.push({ step: 'forge-gate', forge, variant: 'ce', steps: gateHowTo('gitlab-ce').steps })
    for (const role of [...ROLE_ORDER, 'crew'] as const) {
      const g = roleGuide(forge, role, 'gl.test')
      for (const v of g.variants) out.push({ step: `role:${role}`, forge, variant: v.id, steps: v.steps })
      if (g.note) out.push({ step: `role:${role}:note`, forge, variant: '-', steps: g.note.steps })
    }
  }
  return out
}

// ── Accounts page (Settings → General → Accounts) ─────────────────────────
// Every word of `ee/AccountsPage.tsx` and of its row in the left rail. Keys:
// ACCOUNTS_PAGE, accountRoleName, accountsCountText, accountsAllWorking,
// accountKindText, accountUsedByNothing, accountExpiresText, accountBrokenCopy,
// accountNewLabel, accountCheckLine, accountUsedByNoRepository.

export const ACCOUNTS_PAGE = {
  nav: 'Accounts',
  title: 'Accounts',
  intro: 'Every account Issue Radar acts as, on every code host. Their tokens and keys are stored on this machine and are never shown.',
  checkAll: 'Check all',
  checking: 'Checking…',
  columns: { account: 'Account', signsInAs: 'Signs in as', usedBy: 'Used by', expires: 'Expires', state: 'State' },
  /** The state words are `ACCOUNT_STATE`. This one is `unknown` after a check that could not be done. */
  checkFailed: 'check failed',
  notSignedIn: 'not checked yet',
  noHost: 'No code host yet',
  noHostText: 'Stored here, used by nothing and never checked.',
  vault: 'vault',
  vaultTitle: "Stored in Kiro Crew's secrets vault",
  renews: 'renews itself',
  noExpiry: 'no expiry date',
  empty: 'No accounts yet. They appear here when a repository is connected.',
  loadFailed: 'The accounts could not be read',
  loadFailedText: 'Which accounts work, and which do not, is not known right now.',
  stale: 'The list could not be refreshed, so it may be out of date.',
  tryAgain: 'Try again',
  mark: 'An account is rejected or has expired',
  paste: 'Paste a token',
  pasteApp: 'Enter the App again',
  pasteClose: 'Close',
  createNew: 'Create a new one',
  creating: 'Creating…',
  replaceToken: 'Replace the token',
  replaceApp: 'Replace the App',
  fallbackHint: 'The access token of the fallback account.',
  fallbackServes: 'for roles without an account of their own',
  details: 'Details',
  brokenLabel: 'This account no longer signs in',
} as const

/** What an account is used as: a role, a crew, a code host's fallback, or nothing yet. */
type AccountRole = Role | 'fallback' | 'unknown'

/** `You`, `Merger`, `Crew Alpha`: who an account is, in the page's first column. */
export function accountRoleName(role: AccountRole, crew?: { name: string }): string {
  if (role === 'crew') return crew?.name ? `Crew ${crew.name}` : 'Crew'
  // `fallback`: named only as a code host's fallback account. `unknown`: no use is known: never
  // assigned, or taken out of use before its uses were kept.
  return { operator: 'You', automation: 'Automation', triager: 'Triager', merger: 'Merger', fallback: 'Fallback', unknown: 'Not assigned' }[role] ?? role
}

/** The label of the paste form under a broken account: `New merger token`, `New token for crew Alpha`. */
export function accountNewLabel(role: AccountRole, crew: { name: string } | undefined, app: boolean): string {
  const thing = app ? 'App' : 'token'
  if (role === 'fallback' || role === 'unknown') return `New fallback ${thing}`
  if (role === 'operator') return `Your new access ${thing}`
  if (role === 'crew') return crew?.name ? `New ${thing} for crew ${crew.name}` : `New crew ${thing}`
  return `New ${role} ${thing}`
}

/** Behind "Details" of a broken account: the reference, the code host and the code of its last check. */
export function accountCheckLine(ref: string, host: string, code: string): string {
  return `${ref} on ${host}: ${code}`
}

/** `6 accounts`, `1 account`. */
export function accountsCountText(n: number): string {
  return `${n} account${n === 1 ? '' : 's'}`
}

/** The one badge of a page without a problem. */
export function accountsAllWorking(n: number): string {
  return n === 1 ? '1 account, working' : `${n} accounts, all working`
}

/** `Group access token · northwind`: the line under the login. A project token names no scope: its row names the repository. */
export function accountKindText(kind: string, scopedTo?: string): string {
  const word = {
    pat: 'Personal access token', 'group-token': 'Group access token', 'project-token': 'Project access token', 'github-app': 'GitHub App',
  }[kind] ?? 'Not checked yet'
  return scopedTo && (kind === 'group-token' || kind === 'github-app') ? `${word} · ${scopedTo}` : word
}

/** "Used by" of an account that is in use but listed for no repository. */
export function accountUsedByNoRepository(role: AccountRole): string {
  return role === 'fallback' ? 'roles without an account of their own' : 'no repository takes it from here'
}

/** "Used by" of an account nothing uses: with what used it last, when that is known. */
export function accountUsedByNothing(role: AccountRole, crew?: { name: string }): string {
  if (role === 'unknown' || role === 'fallback') return 'nothing'
  if (role === 'crew') return crew?.name ? `nothing: crew ${crew.name} used it last` : 'nothing: a crew used it last'
  return role === 'operator' ? 'nothing: you used it last' : `nothing: the ${role} used it last`
}

const longDate = (iso: string): string => {
  // A date without a time is a calendar day, not midnight UTC.
  const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(iso)
  const d = m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// ── the Accounts page: what one account is, and its actions (accounts mockup, views D2 to D4) ──

type ManagedAccount = {
  kind: string; role: string; host: string | null; access?: string; scopes?: string[]; storage: string
  created_by: string; created_at?: string; last_check?: { at: string; ok: boolean; code?: string }
}
/** *forge*: the code host's kind from the setup, where it is known; a host of its own is not told by its address. */
const hostWord = (a: { kind: string; host: string | null }, forge?: string) =>
  (a.kind === 'github-app' || forge === 'github' || a.host === 'github.com' ? 'GitHub' : forge === 'gitlab' || a.kind === 'group-token' || a.kind === 'project-token' ? 'GitLab' : codeHost(a.host))

export const ACCOUNT_ACTIONS = {
  manage: 'Manage', close: 'Close', checkNow: 'Check now', checking: 'Checking…',
  /** The row's own button only opens the row: the renewal is explained before it runs. */
  renewOpen: 'Renew…',
  renew: 'Renew', renewing: 'Renewing…', replace: 'Replace', replaceClose: 'Close the fields',
  remove: 'Remove', cancel: 'Cancel', removing: 'Removing…', revokeAndRemove: 'Revoke and remove', removeAgain: 'Remove again',
  previewing: 'Reading what stops…', tryAgain: 'Try again',
  /** The four facts of the opened row. Each says "not known" where the list does not say. */
  role: (a: ManagedAccount, forge?: string) => {
    const on = `Role on ${hostWord(a, forge)}`
    if (a.kind === 'github-app') return `${on}: a GitHub App; what it may do is set on GitHub`
    const parts = [a.access ?? '', a.scopes?.length ? `scope${a.scopes.length === 1 ? '' : 's'} ${listOf(a.scopes)}` : ''].filter(Boolean)
    return `${on}: ${parts.length ? parts.join(', ') : 'not known until it is checked'}`
  },
  created: (a: ManagedAccount) => {
    const on = a.created_at ? `, ${longDate(a.created_at)}` : ''
    return a.created_by === 'app' ? `Created: by Issue Radar${on}` : a.created_by === 'person' ? `Created: pasted by you${on}` : 'Created: not known'
  },
  stored: (a: ManagedAccount) =>
    `Stored: ${a.storage === 'vault' ? "in Kiro Crew's secrets vault" : a.storage === 'file' ? 'in a file only you can read' : 'outside Issue Radar'}`,
  lastCheck: (a: ManagedAccount, when: string) => {
    if (!a.last_check) return 'Last check: never'
    return `Last check: ${when}, ${a.last_check.ok ? 'signs in' : `did not pass${a.last_check.code ? ` (${a.last_check.code})` : ''}`}`
  },
  /** The line under the buttons: one sentence per action the row has. */
  explainRenew: 'a new token is made for this account with your own access token, and the old one is revoked. The account then signs in as a new bot user: a protected branch or an approval rule that names the old one must name the new one.',
  explainReplace: (app: boolean) => (app ? 'enter another App’s IDs and key.' : 'paste a token you made yourself.'),
  /** What Remove does on the code host is the preview's to say: here only what holds for every account of the kind. */
  explainRemove: (a: { kind: string; created_by: string; host: string | null }) => (a.kind === 'github-app'
    ? 'forget it here. The App and its installation stay on GitHub: uninstall or delete it there.'
    : a.created_by === 'app' ? `delete it here; what stops, and whether the token is revoked on ${codeHost(a.host)}, is said before you confirm.`
      : `forget it here; what stops is said before you confirm. A token you pasted is not revoked on ${codeHost(a.host)}.`),
  /** Why a row has no Renew. It names Replace only where the row has that button. */
  noRenew: (a: ManagedAccount, has: { replace: boolean; broken: boolean }) => (has.broken ? 'This account no longer signs in: the box above replaces it.'
    : a.role === 'operator' ? 'Issue Radar never renews or revokes a person’s own token.'
      : a.kind === 'github-app' ? 'A GitHub App renews its own tokens: there is nothing to renew.'
        : a.created_by === 'app' ? 'This account is not renewed here.'
          : `Only an account Issue Radar created is renewed here.${has.replace ? ' For this one, paste a new token with Replace.' : ''}`),
  /** The fields cannot replace it: kept outside the app, or an App's key under another name. */
  replaceElsewhere: 'This account is kept in a way these fields cannot replace: change it on the Setup page.',
  removeTitle: (name: string) => `Remove ${name}?`,
  removeOperator: (projects: readonly string[]) =>
    `Your own token is in use${projects.length ? ` in ${listOf(projects)}` : ''}, so it is not removed. Replace it instead.`,
  /** A refusal the page has no sentence for. */
  removeRefused: (code: string) => `Issue Radar will not remove this account (${code}).`,
  cannotUndo: 'This cannot be undone; you can create a new account later.',
} as const

type StraysSaid = { checked: boolean; found?: number[]; held_known?: boolean } | undefined

/** Other live tokens of the account's name that this app does not hold: listed for the person, never called the app's. */
export function straysCopy(strays: StraysSaid, name: string): string {
  if (!strays) return ''
  if (!strays.checked) return `Issue Radar could not look on GitLab for other tokens named ${name}.`
  const n = strays.found?.length ?? 0
  if (!n) return ''
  const ids = listOf((strays.found ?? []).map(String))
  // The gateway could not tell its own accounts apart: one of these may be the token an account here uses, and a revoke cannot be undone.
  if (strays.held_known === false) {
    return [
      `GitLab also lists ${n} other live token${n === 1 ? '' : 's'} named ${name} (ID ${ids}).`,
      `${n === 1 ? 'It' : 'One of them'} may belong to an account of this Kiro Crew: do not revoke ${n === 1 ? 'it' : 'any of them'} until it is known whose ${n === 1 ? 'it is' : 'each is'}.`,
      'Check your accounts first (Check now).',
    ].join(' ')
  }
  return [
    `GitLab also lists ${n} other live token${n === 1 ? '' : 's'} named ${name} that this app does not hold (ID ${ids}).`,
    `${n === 1 ? 'It' : 'They'} may belong to another Kiro Crew or to a person; if one is left over from a failed attempt, revoke it on GitLab yourself.`,
  ].join(' ')
}

/** After a renewal: what is known about the new token and the old one. */
export function renewedCopy(r: {
  expires_at?: string | null; login: string | null; old_revoked: boolean; recorded: boolean
  old_token?: { id: number; expires_at: string | null }; message?: string; old_token_id?: number; new_token_id?: number; strays?: StraysSaid
}, host: string | null, name = 'this account'): string {
  const ids = r.old_token_id !== undefined && r.new_token_id !== undefined
    ? ` On ${codeHost(host)} the new token has ID ${r.new_token_id} (the old one: ID ${r.old_token_id}): when this account goes, revoke token ${r.new_token_id} there yourself.` : ''
  return [
    r.expires_at ? `Renewed. The new token expires on ${longDate(r.expires_at)}.` : 'Renewed.',
    r.login ? `It signs in as ${r.login} now.` : 'Its first check did not pass: press Check now.',
    // Which of the two tokens to revoke is the gateway's to say: its own sentence, as it is.
    r.old_revoked ? '' : r.message || `The old token could not be revoked: it stays valid on ${codeHost(host)} until its own expiry, unused. Delete it there under Settings → Access tokens.`,
    r.recorded ? '' : `The renewal could not be noted as made by Issue Radar, so the account now reads as pasted: it is not renewed here again, and Remove will not revoke it.${ids}`,
    straysCopy(r.strays, name),
  ].filter(Boolean).join(' ')
}

/** What a remove will do on the code host, said before the red button. */
export function removeForgeCopy(onForge: string, a: { kind: string; storage: string; host: string | null; name?: string; scoped_to?: string }): string {
  const from = a.storage === 'vault' ? 'from the vault' : 'from this gateway'
  if (onForge === 'revoke') {
    // Which token: the one the app made for this account, by its name and place. Its ID is said by the remove's answer.
    const which = `the access token${a.name ? ` ${a.name}` : ''} that Issue Radar made${a.scoped_to ? ` in ${a.scoped_to}` : ''}`
    return `On ${codeHost(a.host)} Issue Radar revokes ${which}, and only that one. If it cannot show that the stored token is that one, it revokes nothing there and says so, with that token's ID. The account is deleted ${from}.`
  }
  // A word a newer gateway uses: nothing is claimed.
  if (onForge !== 'none') return `The account is deleted ${from}. What happens to its token on ${codeHost(a.host)} is not known here.`
  if (a.kind === 'github-app') return `The App's key is deleted ${from}. The App and its installation stay on GitHub: uninstall or delete it there.`
  return `Nothing is revoked on ${codeHost(a.host)}: the token is deleted ${from} and stays valid there until you revoke it there.`
}

/** After a remove: what the gateway says it did. `left_token_id`: a token the app made that was NOT revoked. */
export function removedCopy(
  r: { on_forge?: string; left_token_id?: number; left_token_place?: string | null; message?: string; strays?: StraysSaid; merging_off?: readonly string[] },
  a: { name: string; kind: string; host: string | null },
): string {
  const host = codeHost(a.host)
  const app = a.kind === 'github-app'
  // Never next to "is revoked": a token is named as left only when the route did not say it revoked.
  const left = r.left_token_id === undefined || r.on_forge === 'revoked' ? ''
    // The gateway's own sentence, as it is: it names the token by its ID and place.
    : r.message || `This app could not show that the token with ID ${r.left_token_id} is the one it made, so it revoked nothing on ${host}. If ${host} still lists it${r.left_token_place ? ` (under ${r.left_token_place})` : ''}, revoke it there.`
  return [
    `Removed ${a.name}.`,
    // "Revoked" only when the route says so; a word this page does not know claims nothing.
    r.on_forge === 'revoked' ? `Its token is revoked on ${host}.`
      : left ? ''
        : r.on_forge !== 'none' ? `What happened to it on ${app ? 'GitHub' : host} is not known here.`
          : app ? 'The App and its installation stay on GitHub.' : `Nothing was revoked on ${host}.`,
    left,
    // Before the person revokes it by hand: a token is told by its ID, and another use of it would break.
    left ? `Before you revoke it, check that the token with ID ${r.left_token_id} has the name ${a.name} and that nothing else uses it.` : '',
    // What the preview named: these repositories used the account as their merger.
    r.merging_off?.length ? `Merging is now off in ${listOf(r.merging_off)}; it stays off until you switch it on again with a new merger account.` : '',
    straysCopy(r.strays, a.name),
  ].filter(Boolean).join(' ')
}

type Refusal = { code: string; message: string; extra?: { made?: string; reason?: string; revoked?: boolean; revokedWord?: string; stored?: string; left_token_id?: number; left_token_created_at?: string; on_forge?: string; detail?: string } }

/** Why a renewal did not happen, and what is true now. The old token keeps working unless said otherwise. */
export function renewFailureCopy(e: Refusal, hostName: string | null): { title: string; fix: string } {
  const title = 'The account was not renewed'
  const host = codeHost(hostName)
  switch (e.code) {
    case 'renew_unsupported':
      return { title: 'This account is not renewed here', fix: e.message || 'Replace it, or remove it.' }
    case 'credential_rejected':
      return { title, fix: `${host} refuses this account's token or your own: one of them expired or was revoked. Create a new account, or replace your own token.` }
    case 'account_create_refused': {
      const why: Record<string, string> = {
        token_scope: 'Your access token does not have the api scope, so it cannot make the new token.',
        forge_unsupported: `The address of ${host} is not one this gateway may call.`,
      }
      // Without a name of its own: the code host's sentence where the answer carries one, else the gateway's.
      const said = why[e.extra?.reason ?? ''] ?? (e.extra?.detail ? `No new token was made: the answer of ${host} is under Details.` : e.message || 'No new token was made.')
      return { title, fix: `${said} You can make a token yourself and paste it with Replace.` }
    }
    case 'forge_error': {
      // "No new token" only where the gateway says so. Its own sentence only when it names the possible
      // leftover by its creation time: by its name alone it could be the old token, which has the same name.
      if (e.extra?.made === 'no') return { title, fix: 'No new token was made. Try again.' }
      const about = e.extra?.left_token_created_at
      return { title, fix: about && e.message ? e.message
        : `${host} did not answer, or answered with an error. A token created ${about ? `about ${about}` : 'just now'} may be left there, unused; the older one of that name is the one in use.` }
    }
    case 'account_not_stored': {
      // Renew's own sentences. Which of two tokens of one name is meant is said by ID and creation time, never by name.
      const which = [e.extra?.left_token_id !== undefined ? `ID ${e.extra.left_token_id}` : '', e.extra?.left_token_created_at ? `created about ${e.extra.left_token_created_at}` : ''].filter(Boolean).join(', ')
      if (e.extra?.stored === 'unknown') {
        // One instruction only; the gateway's own sentence is under Details.
        return { title: 'It is not known which token this account uses now', fix: `A new token was made${which ? ` (${which})` : ''}, and neither it nor the old one was revoked. Delete neither yet: press Check now, then renew or replace.` }
      }
      if (e.extra?.revoked === true) return { title, fix: e.message || 'A new token was made, could not be put into use, and was revoked again. The old token is still in use and nothing changed.' }
      return { title, fix: e.message || (which
        ? `A new token was made, could not be put into use, and was not revoked. On ${host}, delete the token with ${which}, and no other token of that name: the older one is the one in use.`
        : `A new token was made, could not be put into use, and was not revoked. ${host} now lists two tokens of this name: the one created just now is the one to delete, the older one is in use.`) }
    }
    case 'credential_not_found':
      return { title: 'This account is no longer here', fix: 'The list was read again.' }
    default:
      return { title, fix: e.message || 'Try again.' }
  }
}

/** Why a remove did not happen, and what is true now. */
export function removeFailureCopy(e: Refusal, hostName: string | null): { title: string; fix: string } {
  const host = codeHost(hostName)
  const title = 'The account was not removed'
  switch (e.code) {
    case 'forge_error':
      // "Not revoked" only where the gateway says so.
      return e.extra?.revokedWord === 'no'
        ? { title: 'The token was not revoked', fix: !e.message ? 'Nothing was removed here either. Try again later.' : e.message.includes('Nothing was removed here') ? e.message : `Nothing was removed here either. ${e.message}` }
        : { title: 'It is not known whether the token was revoked', fix: `${host} did not answer, or answered with an error, and nothing was removed here. Try again later: removing again is safe.` }
    case 'account_not_removed':
      return { title: 'The account could not be removed here', fix: `${e.extra?.on_forge === 'revoked' ? `Its token is revoked on ${host} already. ` : ''}Press Remove again to finish.` }
    case 'operator_in_use':
      return { title: 'Your own token is in use', fix: `It is not removed while a repository uses it. ${e.extra?.on_forge === 'revoked' ? `Its token is revoked on ${host} already. ` : ''}Replace it instead.` }
    case 'account_host_unknown':
      return { title, fix: 'Issue Radar made this token and no longer knows its code host, so forgetting it would leave a valid token. Assign the account to a role first, or delete the token on the code host.' }
    case 'account_record_unreadable':
      return { title, fix: 'What Issue Radar noted about its accounts cannot be read, so it is not known whether it created this one. Press Check now in the row, then remove again.' }
    case 'config_invalid':
      return { title, fix: e.message || 'The setup would not be valid without this account.' }
    case 'credential_not_found':
      return { title: 'This account is no longer here', fix: 'The list was read again.' }
    default:
      return { title, fix: e.message || 'Try again.' }
  }
}

/** Why the preview of a remove could not be read. Nothing was changed. */
export function previewFailureCopy(e: Refusal): { title: string; fix: string } {
  const title = 'What stops could not be read'
  switch (e.code) {
    case 'credential_not_found':
      return { title: 'This account is no longer here', fix: 'The list was read again.' }
    case 'account_record_unreadable':
      return { title, fix: 'What Issue Radar noted about its accounts cannot be read, so it is not known whether it created this one. Press Check now in the row, then open Remove again.' }
    default:
      return { title, fix: `${e.message ? `${e.message} ` : ''}Nothing was removed.` }
  }
}

/** The "Expires" cell: `Feb 3, 2027`, `in 9 days`, `expired Nov 9, 2026`, `renews itself`. */
export function accountExpiresText(a: { state: string; expires_at: string | null; renews: boolean; days_left?: number }): string {
  if (a.renews) return ACCOUNTS_PAGE.renews
  if (!a.expires_at) return a.state === 'expired' ? ACCOUNT_STATE.expired.word : ACCOUNTS_PAGE.noExpiry
  if (a.state === 'expired') return `expired ${longDate(a.expires_at)}`
  if (a.state === 'expiring' && a.days_left !== undefined) {
    return a.days_left < 1 ? 'today' : `in ${a.days_left} day${a.days_left === 1 ? '' : 's'}`
  }
  return longDate(a.expires_at)
}

/** The box under an account that no longer signs in: what happened, and what stops until it is replaced. */
export function accountBrokenCopy(a: {
  role: AccountRole; crew?: { name: string }; kind: string; state: string; expires_at: string | null; projects: string[]
}, forge: ForgeKind): { title: string; fix: string } {
  const host = forge === 'github' ? 'GitHub' : 'GitLab'
  const app = a.kind === 'github-app'
  const thing = app ? 'App' : 'token'
  const whose = a.role === 'fallback' || a.role === 'unknown' ? "the fallback account's" : a.role === 'operator' ? 'your' : a.role === 'crew' ? (a.crew?.name ? `crew ${a.crew.name}'s` : "the crew's") : `the ${a.role}'s`
  const title = a.state === 'expired' && a.expires_at
    ? `${whose.charAt(0).toUpperCase()}${whose.slice(1)} ${thing} expired on ${longDate(a.expires_at)}.`
    : app ? `${host} refuses ${whose} App: it was removed from the repository, or its key was deleted.`
      : `${host} refuses ${whose} token: it was revoked or has expired.`
  const where = a.projects.length > 1 ? `${a.projects.slice(0, -1).join(', ')} and ${a.projects[a.projects.length - 1]}` : a.projects[0]
  if (a.role === 'fallback' || a.role === 'unknown') {
    return { title, fix: `Every role without an account of its own ${where ? `in ${where}` : 'on this code host'} fails until it is replaced.` }
  }
  if (!where) return { title, fix: 'No repository takes it from here yet.' }
  const requests = forge === 'github' ? 'pull requests' : 'merge requests'
  const fix = {
    operator: `Your own actions in ${where} fail until it is replaced.`,
    automation: `Automatic steps in ${where} do not run until it is replaced.`,
    triager: `New issues in ${where} are not triaged until it is replaced.`,
    merger: `Approved ${requests} in ${where} are not merged until it is replaced.`,
    crew: `${accountRoleName('crew', a.crew)} cannot work in ${where} until it is replaced.`,
  }[a.role]
  return { title, fix }
}

// ── GitHub: the pass that creates a repository's Apps (accounts mockup, views C1 to C4) ──

/** Who an App of the pass is for, as its row names it. */
export const passAppLabel = (a: { role: string; crew?: { name: string } }) =>
  (a.crew ? `Crew ${a.crew.name}` : a.role ? a.role[0].toUpperCase() + a.role.slice(1) : '')

/** "Accounts for automation, triager, merger and crew Epsilon". */
export const githubPassTitle = (apps: { role: string; crew?: { name: string } }[]) =>
  `Accounts for ${listOf(apps.map((a) => (a.crew ? `crew ${a.crew.name}` : a.role)))}`

const times = (n: number) => (['', 'once', 'twice', 'three times', 'four times', 'five times', 'six times'][n] ?? `${n} times`)

export const GITHUB_PASS = {
  why: 'On GitHub each account is a GitHub App, so GitHub shows who did what and a crew can never merge.',
  /** "0 of 4 created"; once all exist, "4 of 4 created, 2 of 4 ready". */
  count: (created: number, ready: number, total: number) =>
    `${created} of ${total} created${created >= total && ready < total ? `, ${ready} of ${total} ready` : ''}`,
  /** #687: the count is of the roles' Apps; a crew's App comes with the crew. */
  countNote: 'Three Apps for the roles, plus one per crew.',
  /** #687: why the merger's and a crew's App ask for Workflows: Read and write. */
  workflowsWhy: (role: 'merger' | 'crew') => (role === 'merger'
    ? 'Why Workflows: Read and write: so the merger can merge a change to .github/workflows/.'
    : 'Why Workflows: Read and write: so the crew can push a change to .github/workflows/. It still cannot merge.'),
  createButton: (n: number) => (n === 1 ? 'Create the App on GitHub' : `Create the ${n} Apps on GitHub`),
  crewButton: (n: number) => (n === 1 ? 'Create its App on GitHub' : `Create their ${n} Apps on GitHub`),
  continueButton: 'Continue on GitHub',
  /** #586: in the desktop app the pass runs in the person's own browser, signed in to GitHub. */
  inBrowserButton: 'Open this step in your browser',
  inBrowserNote: 'The Apps are made in your own browser, where you are signed in to GitHub. This page shows each one here as soon as it is made.',
  opensBrowser: '(opens your browser)',
  /** While a form is out: pressing again makes a new one. */
  againButton: 'Open the form again',
  againNote: 'A tab with the form for the next App was opened. Opening it again starts that App anew: the earlier tab then no longer counts, so close it.',
  newTab: '(opens a new tab)',
  staleRead: 'The last look at GitHub failed; this is what was known before. It is tried again by itself.',
  starting: 'Opening the form…',
  changeButton: 'Change on GitHub',
  openApp: 'Open the App on GitHub',
  openApps: 'Open your GitHub Apps',
  deleted: 'I deleted it on GitHub',
  seeTitle: (n: number) => `What you will see${n > 1 ? `, ${times(n)}` : ''}`,
  /** The pages: plain text and, at the odd places, what to press or pick (drawn bold). */
  seeCreate: (owner: string) => [`A page "Create GitHub App for ${owner}" with the name filled in. Press `, 'Create GitHub App', '.'],
  seeInstall: (repo: string) => ['A page "Install". Choose ', 'Only select repositories', ', pick ', repo, ', press ', 'Install', '.'],
  /** Before the two pages of github.com: the gateway's own page, which sends the App's settings there. */
  seeForm: ['A page of Issue Radar with one button. Press ', 'Continue on github.com', '.'],
  seeNote: 'Only a person signed in to GitHub can press these buttons; the rest is done for you. Each App’s key comes back to Issue Radar and is stored without being shown. You can close the tab at any point and continue later.',
  /** `ready` says the role has its account; how the App got there is not said by the route. */
  ready: (login?: string) => `Set for this repository.${login ? ` Acts as ${login}.` : ''}`,
  next: (permissions: string) => `Next. ${permissions}`,
  waitingInstall: (name: string, project: string) => `Waiting for you to install ${name} on ${project}…`,
  waitingInstallHow: (repo: string) => ['On GitHub choose ', 'Only select repositories', ', pick ', repo, ', press ', 'Install', '. This page notices by itself.'],
  waitingOwner: (owner: string, name: string) => `Waiting for an owner of ${owner} to approve ${name}.`,
  waitingOwnerHow: 'You are not an owner of the organization, so GitHub sent your install as a request. This page notices when it is approved.',
  /** `not_finished`: a form for this App was handed out in the last hour and GitHub has not sent the browser back. Whether it reached GitHub is not known here. */
  notFinished: (here: boolean) => (here
    ? 'The form for this App was opened in a new tab: press Continue on github.com there, then Create GitHub App on GitHub. "Open the form again" opens it anew.'
    : 'A form for this App was started in the last hour and GitHub has not sent you back yet. If its tab is still open, go on there. If the tab is closed and you did press Create GitHub App on GitHub, delete that App there first; then "Continue on GitHub" opens its form anew.'),
  refusedAll: (owner: string) => `Installed on all repositories of ${owner}.`,
  refusedAllHow: (repo: string) => ['It must reach only this one. On GitHub choose ', 'Only select repositories', ', pick ', repo, ', press ', 'Save', '.'],
  refusedOther: (repos: string[]) => (repos.length > 1
    ? `Installed on ${repos.length} repositories: ${repos.join(', ')}.`
    : repos.length ? `Installed on another repository: ${repos[0]}.` : 'Installed somewhere else than this repository.'),
  refusedOtherHow: (repo: string, many: boolean) => (many
    ? ['It must reach only this one. On GitHub select only ', repo, ', press ', 'Save', '.']
    : ['On GitHub pick ', repo, ' in place of it, press ', 'Save', '.']),
  refusedNote: 'Until an App is installed on exactly this repository, Issue Radar does not use it and stores no installation for it.',
  keyLostHow: 'Delete the App on GitHub, then continue: it is created again.',
  /** For a lost key that comes right by itself. */
  keyLostHeals: 'This clears by itself once it is put right on GitHub. If the App is gone there, say so here and it is created again.',
  forgetting: 'Forgetting…',
  crewWaits: (names: string[]) =>
    `${names.length === 1 ? `Crew ${names[0]} is added. Its GitHub App is` : `Crews ${listOf(names)} are added. Their GitHub Apps are`} created with the others above.`,
  crewWhy: (names: string[]) =>
    `${names.length === 1 ? `Crew ${names[0]} has` : `Crews ${listOf(names)} have`} no account yet. On GitHub each is a GitHub App of its own.`,
  paste: 'I already have Apps: enter their IDs and keys instead',
  /** After the return from github.com, said by the block of the repository the return was for. */
  returned: {
    // The gateway knew the repository, so the return itself was good: these are the causes left.
    ignored: { title: 'That return from GitHub changed nothing', fix: 'This account is set by now, its App was created already, or its crew is gone. Nothing was stored.' },
    failed: { title: 'GitHub sent you back, and the App cannot be used here', fix: 'Its row below says why and what to do.' },
  } as Record<string, { title: string; fix: string }>,
  /** The same, said by the page itself: the return names no repository, its repository is not connected here, or that could not be read. */
  returnedHere: (word: string, where: string): { title: string; fix: string } => {
    const title = word === 'failed' ? 'GitHub sent you back, and the App cannot be used here' : 'That return from GitHub changed nothing'
    if (where === 'gone') {
      return { title, fix: word === 'failed'
        ? 'Its repository is not connected here any more. Look in your GitHub Apps, and delete the App if it is there.'
        : 'The repository it was for is not connected here any more. Nothing was stored.' }
    }
    if (where === 'unread') {
      return { title, fix: `Which repository it was for could not be read here. ${word === 'failed' ? 'Open the settings of the repository you were creating Apps for: its row says why.' : 'Nothing was stored.'}` }
    }
    return { title, fix: word === 'failed'
      ? 'Open the settings of the repository you were creating Apps for: its row says why.'
      : 'It was not a return this dashboard was waiting for: you are not signed in as its owner here, it came from another browser, or it was not started here in the last hour, was used before, or was incomplete. Nothing was stored.' }
  },
  returnedClose: 'Close',
  /** The done line: "Created and installed today at 14:20: a, b. GitHub Apps renew their own tokens, so nothing expires." */
  doneLine: (when: string, names: readonly string[]) =>
    `Created and installed ${when}${names.length ? `: ${names.join(', ')}` : ''}. GitHub Apps renew their own tokens, so nothing expires.`,
} as const

/** Why an App that exists on GitHub cannot be used here, by the pass's `problem`. */
export function keyLostCopy(problem: string | undefined, name: string): string {
  switch (problem) {
    case 'exchange_failed':
      // Which half it was is not told: no answer, or an answer that says nothing about the code.
      return `The one-time code could not be handed in to GitHub: it did not answer, or its answer said nothing about the code. No key arrived here. An App was most likely made, and which one is not known here. Delete the App on GitHub now, in your GitHub Apps: its code may still be good. Then press "${GITHUB_PASS.deleted}": the App is created again when you continue.`
    case 'exchange_refused':
      return `GitHub did not accept the one-time code, so no key arrived here; the code is no longer good. An App may have been made, and which one is not known here: if your GitHub Apps list ${name}, delete it there. Then press "${GITHUB_PASS.deleted}" (also when there was none): the App is created again when you continue.`
    case 'key_missing':
      return `${name} exists on GitHub, but its key is no longer stored here, so it cannot sign in.`
    case 'answer_unreadable':
      return `${name} exists on GitHub without its key here: GitHub's answer could not be read.`
    case 'owner_differs':
      return `${name} was made under another account than the repository's owner, so it cannot be installed on this repository.`
    case 'permissions_differ':
      return `${name} has more rights on GitHub than were asked for, so it is not used.`
    case 'store_failed':
      return `${name} exists on GitHub, but its key could not be stored on this machine.`
    case 'app_refused':
      return `GitHub refuses ${name}'s own signature: it was deleted there, or the key here is not its key.`
    default:
      return `${name} exists on GitHub and cannot be used here.`
  }
}

/** Why a start of the pass did nothing, by the route's code. *limited*: what `github_rate_limited`
 * adds (#800), the reset time (UTC, ISO 8601) and whose allowance it was. */
export function passErrorCopy(code: string, from: 'start' | 'forget' = 'start',
  limited: { resets_at?: string; limit?: string } = {}): { title: string; fix: string } {
  switch (code) {
    case 'github_rate_limited':
      return {
        title: `GitHub's hourly limit of calls ${limited.limit === 'token' ? 'for your token' : 'for this machine’s address'} is used up`,
        fix: limited.resets_at
          ? `Nothing was started. It resets at ${limited.resets_at.slice(11, 16)} UTC: press the button again after that.`
          : 'Nothing was started. Wait up to an hour, then press the button again.',
      }
    case 'return_address_refused':
      return { title: 'GitHub cannot send you back to this address', fix: 'Open this dashboard through http://127.0.0.1:<port> or an https address, then create the Apps. The fields for Apps you already have stay below.' }
    case 'github_app_unsupported':
      return { title: 'This gateway cannot sign in as a GitHub App', fix: 'Its Python lacks what signing needs, so Apps cannot be created or used here.' }
    case 'no_vault':
      return { title: 'The merger’s key has nowhere safe to go', fix: 'This Kiro Crew has no vault, and the merger’s key is kept nowhere else. Set up the vault, then continue.' }
    case 'forge_error':
      return { title: 'GitHub did not answer, or answered with an error', fix: 'Nothing was started. Try again.' }
    case 'forge_unsupported':
      return { title: 'Apps are created on github.com only', fix: 'For this code host enter the Apps you already have below.' }
    case 'binding_not_found':
      return { title: 'This repository is no longer connected', fix: 'Connect it again, then create its Apps.' }
    case 'app_in_use':
      return { title: 'This App is the account in use', fix: 'Remove the account on the Accounts page instead.' }
    case 'app_not_found':
      return { title: 'That App is not part of this repository’s Apps any more', fix: 'The list was read again.' }
    case 'tab_closed':
      return { title: 'The new tab was closed', fix: 'Nothing was created. Press the button again and leave the new tab open.' }
    case 'popup_blocked':
      return { title: 'The browser did not open a new tab', fix: 'Allow this page to open a new tab, then press the button again. Nothing was created on GitHub.' }
    case 'owner_only':
    case 'forbidden':
      return { title: 'Only the owner of this dashboard can create accounts', fix: 'Sign in as the owner.' }
    default:
      return from === 'forget'
        ? { title: 'That did not work', fix: 'What Issue Radar keeps about the App is unchanged. Try again.' }
        : { title: 'The Apps could not be started', fix: 'Nothing was created. Try again.' }
  }
}

// ───────────────────────────────────────────────────────────────────────────
// THE LINK TO THE ACCOUNTS (#79): `?setup=accounts&repo=…` (ee/setupLink.ts),
// when it names no single repository connected here.
// ───────────────────────────────────────────────────────────────────────────

export const ACCOUNTS_LINK = {
  close: 'Close',
  /** What the shell says above the workspace when the link opens nothing. */
  notOpened: (repo: string, where: string): { title: string; fix: string } => {
    const title = repo ? `The accounts of ${repo} could not be opened` : 'That link names no repository'
    if (!repo) return { title, fix: 'The link needs repo=<owner>/<name>. Ask for the link again.' }
    if (where === 'many') return { title, fix: `More than one repository connected here is called ${repo}. Add host=<code host> to the link, or open its settings from the list.` }
    if (where === 'unread') return { title, fix: 'The repositories connected here could not be read. Reload the page to try again.' }
    return { title, fix: `${repo} is not connected here. Connect it first, then open the link again.` }
  },
} as const

/** #496: the words of "Merging and triage" (`MergeTriageBlock.tsx`), one block per repository. */
export const MERGE_TRIAGE = {
  title: 'Merging and triage',
  merger: 'Merger',
  triager: 'Triager',
  /** #517: the third row, the app's own account. */
  automation: 'App account (automation)',
  create: 'Create',
  creating: 'Creating…',
  rotate: 'Rotate',
  rotating: 'Rotating…',
  /** #517: Rotate and Replace told apart, for a screen reader and as a tooltip. */
  rotateFor: (role: 'merger' | 'triager' | 'automation') => `Rotate ${role === 'automation' ? "the app account's" : `the ${role}'s`} token: a new token for the same account, and the old one stops working`,
  replaceHint: 'Paste another token in place of this one',
  /** #517: under the row once "Rotate" worked (its expiry date may not change). */
  rotated: 'Rotated: the new token is behind the eye and Copy. A copy of the old one on another gateway no longer works.',
  /** #517, point 3: asked once when a person turns a merger's or a triager's switch on. */
  switchOnAsk: (role: 'merger' | 'triager', project: string) =>
    `Only one gateway may ${role === 'merger' ? 'merge' : 'triage'} ${project}. On the gateway that does it today, switch it off or remove the repository first.`,
  switchOnTitle: (role: 'merger' | 'triager') => (role === 'merger' ? 'Merge this repository on this gateway?' : 'Triage this repository on this gateway?'),
  switchOnConfirm: (role: 'merger' | 'triager') => (role === 'merger' ? 'Merge here' : 'Triage here'),
  /** #517: under a held merger or triager whose switch is off (as "Create" leaves it). */
  switchedOff: (role: 'merger' | 'triager') =>
    `Off for this repository on this gateway: it ${role === 'merger' ? 'merges' : 'triages'} nothing here until you turn it on.`,
  /** #708: the factory's merger plan shown under the merger's row after "Merges here", for a screen reader. */
  needsYesLabel: "The factory's merger waits for your yes",
  /** #708: "Triages here" turned on made the triage crew, or says why it made none. */
  triageCrewMade: (name: string) => `Done: the crew ${name} was made. It gives new issues their tier here.`,
  triageCrewNotMade: (note: string | null) => {
    const why: Record<string, string> = {
      no_triage_prompt: "the factory's triage prompt is not on the default branch. Upgrade the factory in this repository, which puts the prompt there, then turn Triages here off and on again",
      default_branch_unread: 'this gateway could not read the default branch. Run the access check (Setup, step 1), fix what it names, then turn Triages here off and on again',
      no_triager_account: 'the triager has no account for this repository',
      triage_name_taken: 'a crew of this repository is already named Triage; rename it, then turn Triages here off and on again',
      no_tier_labels: 'factory.yml names no tier; add the tiers to it on the default branch',
    }
    return `Triage is on, but no crew triages yet: no triage crew was made, because ${(note && why[note]) || 'the change did not go through; run the access check (Setup, step 1), which names what stops it'}.`
  },
  /** #517, point 4: asked once before "Rotate". */
  rotateTitle: (role: 'merger' | 'triager' | 'automation') => `Rotate ${role === 'automation' ? "the app account's" : `the ${role}'s`} token?`,
  /** #517: what "Create" makes, for a screen reader (the button itself says "Create", the owner's word). */
  createFor: (role: 'merger' | 'triager' | 'automation') => `Create ${role === 'automation' ? 'an app account' : `a ${role} account`} for this repository`,
  rotateAsk: 'A copy of this token on another gateway stops working: paste the new one there. The new token is behind this row\'s eye and Copy.',
  account: (name: string | null, login: string | null, expires: string | null) =>
    [name && login && name !== login ? `${name} (${login})` : login ?? name ?? 'Account not checked yet',
      expires ? `token expires ${expires}` : null].filter(Boolean).join(' · '),
  app: (name: string | null, id: number | null) => `GitHub App ${name ?? ''}${id ? ` (App ID ${id})` : ''}`.replace('  ', ' '),
  none: 'No account yet',
  switchLabel: (role: 'merger' | 'triager') => (role === 'merger' ? 'Merges here' : 'Triages here'),
  shared: (repos: string[]) => `Shared with ${repos.join(', ')}`,
  replaceShared: (role: 'merger' | 'triager' | 'automation', repos: string[]) =>
    `This ${role === 'automation' ? 'app account' : role} token is also used by ${repos.join(', ')}. Replace it for all of them?`,
  tokenOf: (role: 'merger' | 'triager' | 'automation') => (role === 'automation' ? "The app account's token" : `The ${role}'s token`),
  pastePlaceholder: 'Paste a token',
  show: 'Show the token',
  hide: 'Hide the token',
  copy: 'Copy',
  copied: 'Copied',
  copyFailed: 'Could not copy',
  replace: 'Replace',
  replaceKey: 'Replace key',
  save: 'Save',
  checking: 'Checking…',
  cancel: 'Cancel',
} as const

/** #517: the Overview's notice of a repository without an app account on this gateway. */
export const APP_ACCOUNT_NOTICE = {
  open: "Open the repository's app account row",
} as const
