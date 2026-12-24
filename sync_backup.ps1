param(
    [string]$Message = "",
    [switch]$NoPush,
    [switch]$ExportOnly
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

$ConvId = "f9f94b6e-c3cb-41d6-95dc-45d2554ff0cb"
$ConvTitle = "Embodied AI Research Assistant Setup"
$OutMdName = "Embodied_AI_Research_Assistant_Setup.md"
$BrainDir = Join-Path $env:USERPROFILE ".gemini\antigravity\brain\$ConvId"

$ArtifactRelPaths = @(
    "M1_1_Master_Research_Plan.md",
    "scratch\round1_gpt_reply.md",
    "scratch\round2_gpt_reply.md",
    "scratch\round1_prompt.txt",
    "scratch\round2_prompt.txt"
)

function Export-AntigravityConversation {
    param(
        [string]$SourceBrainDir,
        [string]$Title,
        [string]$ConversationId,
        [string]$MarkdownFileName,
        [string[]]$Artifacts
    )

    if (-not (Test-Path $SourceBrainDir)) {
        Write-Warning "Brain directory not found: $SourceBrainDir (skipping conversation export)"
        return
    }

    $convDir = Join-Path $RepoRoot "conversations"
    $rawDir = Join-Path $convDir "raw"
    $artDir = Join-Path $convDir "artifacts"
    New-Item -ItemType Directory -Force -Path $convDir, $rawDir, $artDir | Out-Null

    $compactLog = Join-Path $SourceBrainDir ".system_generated\logs\transcript.jsonl"
    $fullLog = Join-Path $SourceBrainDir ".system_generated\logs\transcript_full.jsonl"
    $sourceLog = if (Test-Path $fullLog) { $fullLog } elseif (Test-Path $compactLog) { $compactLog } else { $null }

    if (Test-Path $compactLog) {
        Copy-Item -Path $compactLog -Destination (Join-Path $rawDir "transcript.jsonl") -Force
    }

    if ($sourceLog) {
        $sb = New-Object System.Text.StringBuilder
        [void]$sb.AppendLine("# $Title")
        [void]$sb.AppendLine("")
        [void]$sb.AppendLine("- Conversation ID: ``$ConversationId``")

        $turn = 0
        $lastTs = ""
        $entries = New-Object System.Collections.Generic.List[string]

        foreach ($line in [System.IO.File]::ReadLines($sourceLog, [System.Text.Encoding]::UTF8)) {
            if ([string]::IsNullOrWhiteSpace($line)) { continue }
            try {
                $obj = $line | ConvertFrom-Json
            } catch {
                continue
            }

            $ts = if ($obj.PSObject.Properties['created_at'] -and $obj.created_at) { [string]$obj.created_at } else { "" }
            if ($ts) { $lastTs = $ts }

            if ($obj.type -eq "USER_INPUT" -and $obj.PSObject.Properties['content'] -and -not [string]::IsNullOrWhiteSpace($obj.content)) {
                $turn++
                $raw = [string]$obj.content
                $body = $raw
                $mentions = ""
                if ($raw -match '(?s)<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>') {
                    $body = $Matches[1].Trim()
                }
                if ($raw -match '(?s)The user has mentioned some items.*?(?=</ADDITIONAL_METADATA>)') {
                    $mentions = $Matches[0].Trim()
                }

                $entry = New-Object System.Text.StringBuilder
                [void]$entry.AppendLine("---")
                [void]$entry.AppendLine("")
                [void]$entry.AppendLine("## Turn $turn - User ($ts)")
                [void]$entry.AppendLine("")
                [void]$entry.AppendLine($body)
                if ($mentions) {
                    [void]$entry.AppendLine("")
                    [void]$entry.AppendLine("<details><summary>Referenced items</summary>")
                    [void]$entry.AppendLine("")
                    [void]$entry.AppendLine($mentions)
                    [void]$entry.AppendLine("")
                    [void]$entry.AppendLine("</details>")
                }
                [void]$entry.AppendLine("")
                $entries.Add($entry.ToString())
            }
            elseif ($obj.type -eq "PLANNER_RESPONSE" -and $obj.PSObject.Properties['content'] -and -not [string]::IsNullOrWhiteSpace($obj.content)) {
                $entry = New-Object System.Text.StringBuilder
                [void]$entry.AppendLine("### Assistant ($ts)")
                [void]$entry.AppendLine("")
                [void]$entry.AppendLine(([string]$obj.content).Trim())
                [void]$entry.AppendLine("")
                $entries.Add($entry.ToString())
            }
        }

        [void]$sb.AppendLine("- Last message timestamp: ``$lastTs``")
        [void]$sb.AppendLine("- User turns: $turn")
        [void]$sb.AppendLine("")
        foreach ($e in $entries) {
            [void]$sb.Append($e)
        }

        $outMdPath = Join-Path $convDir $MarkdownFileName
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($outMdPath, $sb.ToString(), $utf8NoBom)
        Write-Output "[OK] Exported Markdown conversation ($turn user turns): $outMdPath"
    }

    foreach ($rel in $Artifacts) {
        $src = Join-Path $SourceBrainDir $rel
        if (Test-Path $src) {
            $leaf = Split-Path -Leaf $src
            Copy-Item -Path $src -Destination (Join-Path $artDir $leaf) -Force
            Write-Output "[OK] Synced artifact: $leaf"
        }
    }
}

Export-AntigravityConversation `
    -SourceBrainDir $BrainDir `
    -Title $ConvTitle `
    -ConversationId $ConvId `
    -MarkdownFileName $OutMdName `
    -Artifacts $ArtifactRelPaths

if ($ExportOnly) {
    exit 0
}

if (-not (Test-Path (Join-Path $RepoRoot ".git"))) {
    Write-Error "Not a git repository yet: $RepoRoot"
    exit 1
}

git add -A
$status = git status --porcelain
if (-not $status) {
    Write-Output "[OK] Working tree clean; nothing new to commit."
} else {
    $commitMsg = if ($Message) { $Message } else { "backup: $(Get-Date -Format 'yyyy-MM-dd HH:mm')" }
    git commit -m $commitMsg
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if (-not $NoPush) {
    $remoteUrl = git remote get-url origin 2>$null
    if ($LASTEXITCODE -eq 0 -and $remoteUrl) {
        Write-Output "[INFO] Pushing to $remoteUrl ..."
        git push -u origin main
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        Write-Output "[OK] Push complete."
    } else {
        Write-Warning "No 'origin' remote configured yet. Run: git remote add origin <GITHUB_REPO_URL>"
    }
}
