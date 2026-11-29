# Dependency security

## What changed

- Direct Python dependencies in `requirements.txt` are pinned to exact versions.
- PyTorch is pinned to 2.15.0. The previous lower bound (`torch>=2.2.0`) allowed old releases that appear in the Scorecard vulnerability report.
- CI installs the CPU PyTorch wheel explicitly, then installs the exact project requirements.
- `.github/workflows/security-audit.yml` runs `pip-audit` against the installed dependency graph and fails when an advisory is reported.
- GitHub Actions are pinned to full commit SHAs for checkout, Python setup, artifact upload/download and CodeQL.

## Audit process

Run the **Python dependency security audit** workflow and inspect the `bharatlm-pip-audit-report` artifact. The report covers installed direct and transitive packages. Dependabot remains enabled for weekly pip and GitHub Actions update pull requests.

Pinning direct dependencies is not a complete transitive lock. The audit is therefore run on every push/PR and weekly. If it reports a vulnerability, update the affected dependency to a fixed compatible release, rerun Tests/CodeQL/pip-audit, and review the resulting Scorecard checks.

## Current Scorecard interpretation

The earlier Scorecard report was 4.6/10 and included PyTorch advisories, unpinned action references, no branch protection and no reviewed PR history. The workflow execution failure was fixed separately by upgrading Scorecard to v2.6.0. A successful Scorecard workflow does not mean the repository's numeric security score is 10/10.

Branch protection still needs to be enabled from repository Settings by an administrator; see [BRANCH_PROTECTION.md](BRANCH_PROTECTION.md).
