# Protect the main branch

The repository workflows now run Tests, CodeQL, OpenSSF Scorecard and a strict pip-audit dependency scan. The GitHub integration used for this change can update repository files and workflows, but it does not expose the branch-protection write operation. An administrator must enable this in GitHub Settings.

1. Open **BharatLM → Settings → Branches**.
2. Under **Branch protection rules**, choose **Add rule** and set the branch name pattern to `main`.
3. Enable **Require a pull request before merging**. For a solo-maintained repository, keep required approvals at 0 until another trusted reviewer is available; GitHub users cannot approve their own pull requests.
4. Enable **Require status checks to pass before merging** and select these checks after they have appeared at least once:
   - `test` (Tests)
   - `Analyze Python` (CodeQL)
   - `pip-audit` (Python dependency security audit)
   - `Scorecard analysis` (OpenSSF Scorecard)
5. Enable **Block force pushes** and **Block deletions**.
6. Save the rule. Consider enabling **Do not allow bypassing the above settings** once the workflow is stable.

A required approving review can raise the Scorecard Code-Review check, but do not require one if you have no second trusted maintainer; that can lock the solo maintainer out of merging. Branch protection is a GitHub-hosted repository setting and is not enabled merely by committing this document.
