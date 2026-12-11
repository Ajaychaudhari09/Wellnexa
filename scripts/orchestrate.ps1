param(
  [ValidateSet('status', 'verify', 'sync')]
  [string]$Action = 'status',
  [string]$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
)

$ErrorActionPreference = 'Stop'

$Worktrees = @(
  @{ Agent = 'gemini-1';    Path = (Join-Path $Root '..\wt-gemini-1');    Branch = 'agent/gemini-1';    Port = 8011 },
  @{ Agent = 'gemini-2';    Path = (Join-Path $Root '..\wt-gemini-2');    Branch = 'agent/gemini-2';    Port = 8012 },
  @{ Agent = 'gemini-3';    Path = (Join-Path $Root '..\wt-gemini-3');    Branch = 'agent/gemini-3';    Port = 8013 },
  @{ Agent = 'opencode';    Path = (Join-Path $Root '..\wt-opencode');    Branch = 'agent/opencode';    Port = 8014 },
  @{ Agent = 'antigravity'; Path = (Join-Path $Root '..\wt-antigravity'); Branch = 'agent/antigravity'; Port = 8015 }
)

function Get-WorktreeStatus {
  param([hashtable]$Item)
  if (-not (Test-Path $Item.Path)) {
    return [pscustomobject]@{ Agent = $Item.Agent; Branch = $Item.Branch; Exists = $false; Dirty = $false; Head = '' }
  }
  $dirty = [bool](git -C $Item.Path status --porcelain)
  $head = (git -C $Item.Path rev-parse --short HEAD).Trim()
  return [pscustomobject]@{ Agent = $Item.Agent; Branch = $Item.Branch; Exists = $true; Dirty = $dirty; Head = $head }
}

function Invoke-SafeSync {
  param([hashtable]$Item, [string]$BaseBranch = 'main')
  $st = Get-WorktreeStatus -Item $Item
  if (-not $st.Exists) {
    Write-Warning "Skipping $($Item.Agent): worktree path not found ($($Item.Path))."
    return $false
  }
  if ($st.Dirty) {
    Write-Warning "Skipping $($Item.Agent): uncommitted changes present. Commit or stash first."
    return $false
  }
  git -C $Item.Path merge --ff-only $BaseBranch
  return $true
}

switch ($Action) {
  'status' {
    $Worktrees | ForEach-Object { Get-WorktreeStatus -Item $_ } | Format-Table -AutoSize
  }
  'sync' {
    foreach ($wt in $Worktrees) {
      Invoke-SafeSync -Item $wt | Out-Null
    }
  }
  'verify' {
    $py = if (Test-Path (Join-Path $Root '.venv\Scripts\python.exe')) {
      Join-Path $Root '.venv\Scripts\python.exe'
    } else {
      'python'
    }
    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    node --test (Join-Path $Root 'tests\launcher.test.mjs')
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    npm --prefix $Root run typecheck
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  }
}
