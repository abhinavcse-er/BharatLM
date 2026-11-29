# Contributing to BharatLM

Thanks for helping improve BharatLM.

## Before opening a change

1. Open an issue for substantial features or behavior changes.
2. Keep pull requests focused and explain the motivation.
3. Never commit credentials, applicant records, Aadhaar/PAN details, certificates, OTPs, or private datasets.
4. Use only training data that is public-domain, permissively licensed, or otherwise authorized. Add source and license details to the dataset manifest before use.

## Development checks

The project is designed to be testable locally, but local setup is optional. GitHub Actions runs the test suite on pushes and pull requests. You can also use the Actions tab to run the manual CPU smoke-training workflow.

For local development, install requirements and run:

```bash
pip install -r requirements.txt
pytest -q
```

## Pull request checklist

- [ ] Tests added or updated where appropriate.
- [ ] Documentation updated.
- [ ] No secrets or personal data included.
- [ ] Model/data claims are accurate and reproducible.
- [ ] Training data licenses and sources are documented.

By contributing, you agree that your contributions are provided under the repository's MIT license.
