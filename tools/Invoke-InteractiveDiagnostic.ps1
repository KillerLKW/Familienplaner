function Invoke-InteractiveDiagnostic {
    param([string]$Executable, [string]$ArgumentString)

    # Keep console input and stderr attached. In particular, never put an
    # interactive ssh process in a line-buffered PowerShell output pipeline:
    # sudo prompts normally have no newline and would remain invisible.
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $Executable
    $start.Arguments = $ArgumentString
    $start.UseShellExecute = $false
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardInput = $false
    $start.RedirectStandardError = $false
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $start
    $line = New-Object System.Text.StringBuilder
    $diagnosticLine = $null
    try {
        [void]$process.Start()
        while (($next = $process.StandardOutput.Read()) -ne -1) {
            $character = [char]$next
            [Console]::Write($character)
            [Console]::Out.Flush()
            if ($character -eq "`n") {
                $candidate = $line.ToString().Trim()
                $jsonStart = $candidate.IndexOf('{"diagnostic_version"')
                if ($jsonStart -ge 0) { $diagnosticLine = $candidate.Substring($jsonStart) }
                [void]$line.Clear()
            } elseif ($line.Length -lt 65536) {
                [void]$line.Append($character)
            }
        }
        $candidate = $line.ToString().Trim()
        $jsonStart = $candidate.IndexOf('{"diagnostic_version"')
        if ($jsonStart -ge 0) { $diagnosticLine = $candidate.Substring($jsonStart) }
        $process.WaitForExit()
        return @{ExitCode = $process.ExitCode; DiagnosticLine = $diagnosticLine}
    } finally {
        $process.Dispose()
    }
}
