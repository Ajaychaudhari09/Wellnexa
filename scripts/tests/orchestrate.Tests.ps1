Describe 'WellNexa orchestrate.ps1' {
  BeforeAll {
    $script:Repo = Join-Path $TestDrive 'repo'
    New-Item -ItemType Directory -Path $script:Repo | Out-Null
    git -C $script:Repo init -q
    git -C $script:Repo config user.name 'Test'
    git -C $script:Repo config user.email 'test@agents.invalid'
    Set-Content (Join-Path $script:Repo 'README.md') 'seed'
    git -C $script:Repo add README.md
    git -C $script:Repo commit -m 'init' -q
  }

  It 'never overwrites or syncs a dirty worktree' {
    $wt = Join-Path $TestDrive 'wt-dirty'
    git -C $script:Repo worktree add -q -b agent/test $wt
    Set-Content (Join-Path $wt 'dirty.txt') 'uncommitted'
    . (Join-Path $PSScriptRoot '..\orchestrate.ps1') -Action status -Root $script:Repo | Out-Null
    $result = Invoke-SafeSync -Item @{ Agent = 'test'; Path = $wt; Branch = 'agent/test' } -BaseBranch 'main'
    $result | Should -BeFalse
  }
}
