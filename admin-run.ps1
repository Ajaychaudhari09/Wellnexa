param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$PassThruArgs
)

$bash = "C:\Program Files\Git\bin\bash.exe"
if (-not (Test-Path $bash)) {
  $bashCmd = Get-Command bash -ErrorAction SilentlyContinue
  if ($bashCmd) { $bash = $bashCmd.Source }
}
if (-not $bash -or -not (Test-Path $bash)) {
  Write-Error "Git Bash not found at C:\Program Files\Git\bin\bash.exe."
  exit 1
}

$argLine = ($PassThruArgs | ForEach-Object { "'" + ($_ -replace "'", "'\''") + "'" }) -join " "
& $bash -c "./admin-run.sh $argLine"
exit $LASTEXITCODE
