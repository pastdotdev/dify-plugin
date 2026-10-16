# Publishing to the Dify Marketplace

This file tells how to submit the plugin to the Dify Marketplace. The Marketplace takes a pull
request to [langgenius/dify-plugins](https://github.com/langgenius/dify-plugins) that adds one
`.difypkg` file. Dify reviews the request. After the merge, Dify uploads the package to the
Marketplace. The `.difyignore` file keeps this file, the tests and the scripts out of the package.

Dify's own guide: https://docs.dify.ai/en/develop-plugin/publishing/marketplace-listing/submit-plugin-to-marketplace

## Before the pull request

The owner of the `pastdotdev` GitHub organization must approve each item below before the
submission. Each one makes something public.

1. Publish this folder as the public repository `github.com/pastdotdev/dify-plugin`. The manifest,
   the README and the pull request link to it, and Dify reviewers read the source there.
2. Submit the package to the Marketplace. The listing shows the name "past dev", the logo, the
   README, `PRIVACY.md` and the contact `louis@past.dev` to all Dify users.
3. Agree to the Dify Plugin Developer Agreement. The pull request template asks for it.
4. Choose the GitHub account that opens the pull request, and keep watching the pull request for
   reviewer comments. Use an account that is a member of the `pastdotdev` organization, so the
   organization can claim the plugin later in the Dify Creator Center (https://creators.dify.ai).

Also do these checks:

1. Test the plugin on Dify Cloud and on the current Dify Community Edition. The template asks for
   both. Use remote debugging (see `README.md`) or install the `.difypkg` file.
2. Make sure that `version` in `manifest.yaml` does not exist on the Marketplace. For an update,
   increase it.
3. Make sure that `created_at` in `manifest.yaml` is not in the future.

## Build and validate the package

Run these commands from the folder above this one. The CLI is the
[Dify plugin CLI](https://docs.dify.ai/en/develop-plugin/getting-started/cli), version 0.6.11
or later.

```bash
dify plugin package ./dify-plugin -o pastdotdev-0.1.0.difypkg
git clone https://github.com/langgenius/dify-marketplace-toolkit.git
python3 dify-marketplace-toolkit/validator/validate-difypkg.py pastdotdev-0.1.0.difypkg \
  --pr-body-file dify-plugin/pr-body.md --output-dir validation-report
```

The validator needs `yq`. Save the pull request text below as `pr-body.md` before you run it. Exit
code 0 means that no blocking finding exists. Read `validation-report/summary.md` for the warnings.

The package must contain only these files:

```text
LICENSE
PRIVACY.md
README.md
_assets/icon.svg
main.py
manifest.yaml
past_client/__init__.py
provider/pastdotdev.py
provider/pastdotdev.yaml
pyproject.toml
requirements.txt
tools/delete_data_point.py
tools/delete_data_point.yaml
tools/ingest.py
tools/ingest.yaml
tools/recall.py
tools/recall.yaml
```

## Open the pull request

Use a fork of `langgenius/dify-plugins`. The package goes in `<author>/<plugin-name>/`, so the path
is `pastdotdev/pastdotdev/pastdotdev-0.1.0.difypkg`. Submit one package in each pull request.

```bash
git clone https://github.com/<your-account>/dify-plugins.git
cd dify-plugins
git remote add upstream https://github.com/langgenius/dify-plugins.git
git fetch upstream
git switch main
git merge --ff-only upstream/main
git switch -c add-pastdotdev-0.1.0
mkdir -p pastdotdev/pastdotdev
cp ../pastdotdev-0.1.0.difypkg pastdotdev/pastdotdev/
git status --short
git add pastdotdev/pastdotdev/pastdotdev-0.1.0.difypkg
git commit -m "add pastdotdev 0.1.0"
git push -u origin HEAD
```

Open the pull request from the fork to `langgenius/dify-plugins:main`, with the title
`add pastdotdev 0.1.0`. Keep the template. Use the text below as the body, and change the
**Local validation** section to the result of your own run.

## Pull request text

```markdown
# Plugin Submission

## Plugin information

- **Author**: pastdotdev
- **Plugin name**: pastdotdev (label: past dev)
- **Version**: 0.1.0
- **Source repository**: https://github.com/pastdotdev/dify-plugin
- **Contact**: louis@past.dev

## Submission type

- [x] New plugin
- [ ] Version update

## What changed

New tool plugin for past dev (https://past.dev), a memory API for AI agents. It adds three tools
that call the documented past dev Memory API over HTTPS:

- **Ingest** (`POST /api/v1/ingest`): send one data point, which past dev turns into memory.
- **Recall** (`POST /api/v1/recall`): read the ranked memory for one identity. Returns a text
  message for the model and the full JSON response.
- **Delete data point** (`DELETE /api/v1/data-points/{sourceId}`): delete one data point and the
  memory made from it.

Why it is needed: Dify apps have no tool today for past dev. With this plugin, Workflow, Chatflow
and Agent apps keep long-term, source-traced memory per end user. The identity (whose memory is
read or written) is a builder setting (`form` parameter), never chosen by the model, so a model
cannot read another person's memory.

Credentials: a past dev project API key (secret input) and an optional API host. Credential
validation calls `GET /api/v1/audiences`, which spends no credits.

## Risk level

- [ ] Low risk
- [x] Medium risk
- [ ] High risk

Medium because the plugin sends user content to an external service (past dev) and performs write
actions there (ingest and delete).

## Required checks

- [ ] I have read and followed the [Marketplace submission requirements](https://github.com/langgenius/dify-plugins/blob/main/docs/plugin-submission-requirements.md).
- [ ] I have read and comply with the Plugin Developer Agreement.
- [ ] I tested this plugin on Dify Community Edition and Dify Cloud, or documented any limitation below.
- [x] The package contains only files needed at runtime.
- [x] The package does not contain secrets, local credentials, `.env` files, `.git` directories, virtual environments, caches, logs, or IDE files.
- [x] The package does not contain executables or bundled binaries, or I explained why they are required below.
- [x] The plugin README includes setup steps, usage instructions, required APIs or credentials, connection requirements, and the source repository link.
- [x] The plugin includes `PRIVACY.md` or a hosted privacy policy, and `manifest.yaml` references it.
- [x] All user-facing text is primarily in English, with any localized README files following the [i18n guidance](https://docs.dify.ai/en/develop-plugin/features-and-specs/plugin-types/multilingual-readme).

## Security and privacy notes

- User content is sent to an external service: the tool inputs (data point content, label,
  metadata, identity, queries) go to the past dev Memory API at `api.past.dev`, declared in
  `network.domains`. They can contain personal data, depending on what the Dify app sends.
  `PRIVACY.md` describes what is sent and links to https://past.dev/privacy.
- Configurable network destination: the optional `api_host` credential lets a workspace admin point
  the plugin at a self-hosted past dev deployment. Only a plain `https://` address is accepted (no
  user info, query or fragment), redirects are not followed, and only the fixed past dev API paths
  are called. Tool inputs and the model cannot change the host.
- Timeouts: 60 seconds for each request, 10 seconds to connect. A 429 or 503 is retried at most
  two times, and only when `Retry-After` is 10 seconds or less. 400 and 402 are never retried.
- Errors show the API error code, message and request id. The API key is never returned in an error
  or a message. The plugin writes no logs of tool inputs or outputs.
- None of these apply: command or code execution, SQL, SSH/SFTP, browser automation, file
  operations, arbitrary URL fetching, proxying, bundled executables.

## Local validation

    dify plugin package ./dify-plugin -o pastdotdev-0.1.0.difypkg   # Dify plugin CLI v0.6.11
    python3 validator/validate-difypkg.py pastdotdev-0.1.0.difypkg --pr-body-file pr-body.md --output-dir validation-report

<paste the summary table and the exit code here>

Unit tests (fake HTTP transport): `python -m pytest`, all passing.

## Reviewer notes

- Requires Dify 1.14.2 or later (`dify_plugin` 0.9.1).
- Every ingest and recall uses credits on the user's past dev plan. Credential validation and
  delete data point do not.
```
