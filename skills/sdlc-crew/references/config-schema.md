# The `.sdlc-crew.yaml` file

The workflow reads `.sdlc-crew.yaml` from the root of the repository. If the file
does not exist, the orchestrator runs the `sdlc-setup` skill first.

Read the file with a tool that shows the text. Do not assume a value that the file
does not set. Each key has the default in the table.

## Keys

| Key | Default | Meaning |
|---|---|---|
| `version` | `1` | The schema version of this file. |
| `person.experience` | `new` | `new`, `some`, or `professional`. See "Experience levels". |
| `tracker.kind` | `local` | `local`, `github`, `gitlab`, `jira`, or `bitbucket`. Selects the file in `trackers/`. |
| `tracker.url` | `""` | The base URL of a Jira site or a self-hosted GitLab. Empty for GitHub, GitLab.com, and Bitbucket Cloud. |
| `tracker.project` | `""` | The Jira project key, the GitLab project path, or the Bitbucket `workspace/repo`. Empty for `local` and `github`. |
| `tracker.statuses.todo` | `To Do` | The status name for new work. |
| `tracker.statuses.in_progress` | `In Progress` | The status name while the crew works. |
| `tracker.statuses.in_review` | `In Review` | The status name when the pull request is ready. |
| `tracker.statuses.done` | `Done` | The status name after the merge. The workflow does not set it. |
| `tracker.child_issue_type` | `Subtask` | The issue type for a child issue in Jira. Other trackers ignore it. |
| `forge.kind` | `github` | `github`, `gitlab`, `bitbucket`, or `none`. Selects the file in `forges/`. |
| `forge.repo` | `""` | `owner/name`. Empty means: read it from the `origin` remote. |
| `forge.default_branch` | `""` | Empty means: ask the forge. |
| `forge.branch_pattern` | `sdlc/{id}-{slug}` | `{id}` is the work item ID in lowercase. `{slug}` is the summary, lowercase, words joined with `-`, 40 characters or less. |
| `forge.worktree_dir` | `../{repo}-worktrees` | The directory that holds the git worktree of each work unit. `{repo}` is the directory name of the repository. A relative path starts at the repository root. Keep it outside the repository, so the tests and the tools of the project do not scan it. |
| `forge.assign_to_me` | `true` | Assign the pull request to the account that runs the workflow. |
| `models.plan` | `inherit` | The model of the architect. A model name, `inherit`, or `ask`. See `models.md`. |
| `models.build` | `inherit` | The model of the engineer. A model name, `inherit`, or `ask`. |
| `models.review` | `inherit` | The model of QA, UX, and `sdlc-review`. A model name, `inherit`, or `ask`. |
| `project.run_command` | `""` | The command that starts the application for a local test. |
| `project.test_command` | `""` | The command that runs the test suite. |
| `project.app_url` | `""` | The URL of the local application after `run_command`. |
| `project.changelog` | `none` | `none`, `keep-a-changelog`, or `towncrier`. |
| `project.screenshots` | `pr-comment` | `pr-comment`, `docs/screenshots`, or `none`. Where the UX persona puts screenshots. |
| `project.local_files` | `[".env"]` | The local files that git ignores and that the app or the tests need, for example `.env` or `config/local.yaml`. The crew copies each one into a new worktree. It does not copy a file that git does not ignore. |
| `plan_review` | `auto` | `auto`, `egm`, `fresh`, or `none`. The review of the plan by reviewers that did not see the conversation. See `plan-review.md`. |
| `limits.max_pr_lines` | `500` | The maximum count of non-generated changed lines in one pull request. |
| `limits.review_trivial_lines` | `10` | `sdlc-review` gives a diff of this count of non-generated changed lines or less the `trivial` review tier. `0` turns the tier off. See "The review tier" in `sdlc-review/references/size-limit.md`. |
| `limits.review_lite_lines` | `100` | `sdlc-review` gives a diff of this count of non-generated changed lines or less the `lite` review tier. `0` turns the tier off. |
| `limits.review_full_paths` | `[]` | Text of paths that always get the `full` review tier, for example `["billing/", "docs/api/"]`. An entry is plain text. Write each entry from the root of the repository, with no `./` or `/` at the start. `sdlc-review` adds these entries to its own list of sensitive paths. |
| `limits.max_qa_rounds` | `3` | The maximum count of QA review and fix rounds for one pull request. |
| `limits.max_ci_rounds` | `3` | The maximum count of CI check and fix rounds for one pull request before the crew asks the person. |
| `loop.ready_label` | `status:ready` | The label that the `sdlc-loop` script puts on an item when all its blockers are closed. |
| `loop.skip_labels` | `["needs-human", "type:epic"]` | The loop never picks an item with one of these labels. |
| `loop.needs_human_label` | `needs-human` | The label that the loop adds when an item needs a decision of a person. The item keeps the ready label, and goes back to the queue when a person removes this label. |
| `loop.human_merge_label` | `human-merge` | The loop opens the pull request of an item with this label, but never turns on auto-merge. A person reviews and merges it. |
| `loop.max_waiting_for_person` | `3` | The loop stops when this count of crew pull requests waits for a person: the pull requests of `loop.human_merge_label` items, and the pull requests that the merge gate left for a person. |
| `loop.auto_merge` | `false` | `true` lets the loop turn on auto-merge. The loop does it only when the base branch has required status checks and the item does not have `loop.human_merge_label`. With `false`, a person merges each pull request. |
| `loop.merge_method` | `squash` | `squash`, `merge`, or `rebase`. The method of the auto-merge that the loop turns on. |
| `loop.order` | `[milestone, priority, number]` | The order in which the loop picks ready items. `milestone` is the lowest open milestone first. `priority` follows `loop.priority_labels`. `number` is the lowest item number first. |
| `loop.priority_labels` | `["priority:p0", "priority:p1", "priority:p2"]` | The priority labels, the highest priority first. An item with none of them comes after the others. |
| `loop.lock_stale_hours` | `6` | The age in hours after which the loop reports the lock of a pass as stale. The loop does not remove a stale lock. |

## Experience levels

The `person.experience` value changes the behavior of every persona:

| Behavior | `new` | `some` | `professional` |
|---|---|---|---|
| Explain a technical term the first time | Yes | Uncommon terms only | No |
| Options in one question | 2 or 3 | 2 to 4 | 2 to 4 |
| State the recommended option and the reason | Yes | Yes | Yes |
| Add missing project basics: `.gitignore`, README, license, tests, CI | Yes, and say so in one sentence | Yes, and say so | Ask first |
| WARNING gate before an action that deletes data, spends money, or pushes to a shared branch | Yes | Yes | Yes |
| Plain-language lesson at the end of the retrospective | Yes | Yes | Optional |

## Read the file

Read the file with the file tool of the harness, or with `cat .sdlc-crew.yaml`. Parse
it by eye. The file is small. Do not install a YAML parser for it.

If a key is missing, use the default. If a value is not in the accepted set, stop and
tell the person which key is wrong and which values are accepted.

The three `limits.review_*` keys are an exception to that rule. `sdlc-review` reads
them from the copy of the base branch.
A value that is not valid does not stop the review.
It gives the `full` review tier, and the tier line names the key.
With `loop.auto_merge: true`, each review of the crew gets the `full` review tier.
`sdlc-review` also reads `loop.auto_merge` from the `.sdlc-crew.yaml` of the main checkout.

## Environment variables for tokens

A tracker or a forge that has no CLI needs a token. The references name these
variables. Never write a token into `.sdlc-crew.yaml` or into any file in the
repository.

| Variable | Used by |
|---|---|
| `GITHUB_TOKEN` | GitHub REST fallback, when `gh` is not installed |
| `GITLAB_TOKEN` | GitLab REST fallback, when `glab` is not installed |
| `JIRA_EMAIL`, `JIRA_API_TOKEN` | Jira Cloud REST fallback |
| `JIRA_PAT` | Jira Server or Data Center REST fallback |
| `BITBUCKET_USER`, `BITBUCKET_APP_PASSWORD` | Bitbucket Cloud REST |
