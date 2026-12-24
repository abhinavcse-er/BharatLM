param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d+$')]
    [string]$RunId,

    [string]$CheckpointMetrics = "models/latest/training_metrics.json"
)

$ErrorActionPreference = "Stop"
$repo = "abhinavcse-er/BharatLM"
$artifactName = "bharatlm-dataset-v1"
$tempDir = Join-Path "artifacts" ("dataset-restore-" + [guid]::NewGuid().ToString("N"))
$destination = Join-Path "artifacts" "dataset"

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI (gh) is required. Install it from https://cli.github.com/ and retry."
}
if (-not (Test-Path -LiteralPath $CheckpointMetrics -PathType Leaf)) {
    throw "Checkpoint metrics file not found: $CheckpointMetrics"
}
if (Test-Path -LiteralPath $destination) {
    throw "$destination already exists. Move or rename it before restoring; existing data will not be overwritten."
}

$metrics = Get-Content -LiteralPath $CheckpointMetrics -Raw -Encoding UTF8 | ConvertFrom-Json
$expectedDatasetHash = [string]$metrics.dataset_sha256
if ($expectedDatasetHash -notmatch '^[0-9a-fA-F]{64}$') {
    throw "Checkpoint metrics do not contain a valid dataset_sha256."
}

try {
    New-Item -ItemType Directory -Path $tempDir -Force | Out-Null
    Write-Host "Downloading '$artifactName' from workflow run $RunId ..."
    gh run download $RunId --repo $repo --name $artifactName --dir $tempDir
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub artifact download failed. Check the run ID, artifact name, expiry and GitHub CLI access."
    }

    $reportPath = Join-Path $tempDir "dataset_report.json"
    $trainPath = Join-Path $tempDir "train.txt"
    $validationPath = Join-Path $tempDir "validation.txt"
    foreach ($required in @($reportPath, $trainPath, $validationPath)) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
            throw "Downloaded artifact is incomplete; missing $required"
        }
    }

    $report = Get-Content -LiteralPath $reportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($report.training_eligible -ne $true -or $report.sample_mode -ne $false) {
        throw "Refusing to restore a sample or non-training-eligible dataset."
    }
    if ([string]$report.dataset_sha256 -ne $expectedDatasetHash) {
        throw "Dataset fingerprint mismatch. Checkpoint expects $expectedDatasetHash; artifact contains $($report.dataset_sha256)."
    }

    $trainHash = (Get-FileHash -LiteralPath $trainPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $validationHash = (Get-FileHash -LiteralPath $validationPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($trainHash -ne [string]$report.train_sha256) {
        throw "Training text SHA-256 does not match dataset_report.json."
    }
    if ($validationHash -ne [string]$report.validation_sha256) {
        throw "Validation text SHA-256 does not match dataset_report.json."
    }

    New-Item -ItemType Directory -Path "artifacts" -Force | Out-Null
    Move-Item -LiteralPath $tempDir -Destination $destination
    Write-Host "Dataset restored and verified at $destination"
    Write-Host "Dataset SHA-256: $expectedDatasetHash"
    Write-Host "Train SHA-256: $trainHash"
    Write-Host "Validation SHA-256: $validationHash"
}
catch {
    if (Test-Path -LiteralPath $tempDir) {
        Remove-Item -LiteralPath $tempDir -Recurse -Force
    }
    throw
}
