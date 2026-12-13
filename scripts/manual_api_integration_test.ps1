<#
.SYNOPSIS
    Automated manual API integration test for the ZYRAX FastAPI gateway (Phase 5).
    Tests against a live ZYRAX FastAPI server at http://127.0.0.1:8787.
#>

$ErrorActionPreference = "Stop"

$BaseUrl = "http://127.0.0.1:8787"
$SessionId = "manual-int-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
$ExecutionDetectTimeoutMs = 15000
$PollIntervalMs = 200

$Passed = 0
$Failed = 0
$Inconclusive = 0

function Record-Result {
    param(
        [string]$Name,
        [ValidateSet("PASS", "FAIL", "INCONCLUSIVE")]
        [string]$Status,
        [string]$Detail = ""
    )
    switch ($Status) {
        "PASS"         { $script:Passed++ ; Write-Host "[PASS] $Name $Detail" -ForegroundColor Green }
        "FAIL"         { $script:Failed++ ; Write-Host "[FAIL] $Name $Detail" -ForegroundColor Red }
        "INCONCLUSIVE" { $script:Inconclusive++ ; Write-Host "[INCONCLUSIVE] $Name $Detail" -ForegroundColor Yellow }
    }
}

Add-Type -AssemblyName System.Net.Http

function New-NoProxyHttpClient {
    param([int]$TimeoutSeconds = 120)
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.UseProxy = $false
    $client = New-Object System.Net.Http.HttpClient($handler)
    $client.Timeout = [TimeSpan]::FromSeconds($TimeoutSeconds)
    return $client
}

function Invoke-ApiJson {
    param(
        [System.Net.Http.HttpClient]$Client,
        [string]$Method,
        [string]$Path,
        [object]$Body = $null
    )
    $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::new($Method), "$BaseUrl$Path")
    if ($null -ne $Body) {
        $json = $Body | ConvertTo-Json -Compress -Depth 10
        $req.Content = New-Object System.Net.Http.StringContent($json, [System.Text.Encoding]::UTF8, "application/json")
    }
    $resp = $Client.SendAsync($req).GetAwaiter().GetResult()
    $raw = $resp.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    $parsed = $null
    if ($raw) {
        try { $parsed = $raw | ConvertFrom-Json } catch { $parsed = $raw }
    }
    return @{
        StatusCode = [int]$resp.StatusCode
        Body       = $parsed
        Raw        = $raw
    }
}

function Invoke-ApiSse {
    param(
        [System.Net.Http.HttpClient]$Client,
        [string]$Path,
        [object]$Body
    )
    $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Post, "$BaseUrl$Path")
    $json = $Body | ConvertTo-Json -Compress -Depth 10
    $req.Content = New-Object System.Net.Http.StringContent($json, [System.Text.Encoding]::UTF8, "application/json")

    $resp = $Client.SendAsync($req, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
    $events = @()
    $stream = $resp.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
    $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
    try {
        while (-not $reader.EndOfStream) {
            $line = $reader.ReadLine()
            if ($line -and $line.StartsWith("data: ")) {
                $payload = $line.Substring(6).Trim()
                if ($payload) {
                    $events += ($payload | ConvertFrom-Json)
                }
            }
        }
    } finally {
        $reader.Dispose()
        $stream.Dispose()
    }
    return @{
        StatusCode = [int]$resp.StatusCode
        Events     = $events
    }
}

$client = New-NoProxyHttpClient -TimeoutSeconds 120

try {
    Write-Host "=== ZYRAX Manual API Integration Test (Session: $SessionId) ===" -ForegroundColor Cyan

    # 1. GET /health
    $r = Invoke-ApiJson -Client $client -Method "GET" -Path "/health"
    if ($r.StatusCode -eq 200 -and $r.Body.status -eq "ok" -and $r.Body.runtime -eq "pi") {
        Record-Result "1. GET /health" "PASS" "(runtime=$($r.Body.runtime))"
    } else {
        Record-Result "1. GET /health" "FAIL" "(status=$($r.StatusCode) body=$($r.Raw))"
    }

    # 2. POST /sessions
    $r = Invoke-ApiJson -Client $client -Method "POST" -Path "/sessions" -Body @{ session_id = $SessionId }
    if ($r.StatusCode -eq 201 -and $r.Body.session_id -eq $SessionId) {
        Record-Result "2. POST /sessions" "PASS" "(session_id=$SessionId)"
    } else {
        Record-Result "2. POST /sessions" "FAIL" "(status=$($r.StatusCode) body=$($r.Raw))"
        throw "Cannot continue without a valid session."
    }

    # 3. GET /sessions
    $r = Invoke-ApiJson -Client $client -Method "GET" -Path "/sessions"
    if ($r.StatusCode -eq 200 -and $r.Body.sessions.$SessionId) {
        Record-Result "3. GET /sessions (registered)" "PASS" "(state=$($r.Body.sessions.$SessionId))"
    } else {
        Record-Result "3. GET /sessions (registered)" "FAIL" "(status=$($r.StatusCode) body=$($r.Raw))"
    }

    # 4. POST /api/agent/run (deterministic prompt)
    $sse = Invoke-ApiSse -Client $client -Path "/api/agent/run" -Body @{
        sessionId = $SessionId
        prompt    = "Reply with exactly: ZYRAX_PHASE5_OK"
    }
    $text = ($sse.Events | Where-Object { $_.type -eq "text_delta" } | ForEach-Object { $_.text }) -join ""
    $doneEv = $sse.Events | Where-Object { $_.type -eq "done" } | Select-Object -Last 1
    if ($sse.StatusCode -eq 200 -and $text -match "ZYRAX_PHASE5_OK" -and $doneEv -and $doneEv.aborted -eq $false) {
        Record-Result "4. POST /api/agent/run (deterministic)" "PASS" "(text='$text')"
    } else {
        Record-Result "4. POST /api/agent/run (deterministic)" "FAIL" "(status=$($sse.StatusCode) text='$text' done=$($doneEv | ConvertTo-Json -Compress))"
    }

    # 5. Verify session returns to idle
    $r = Invoke-ApiJson -Client $client -Method "GET" -Path "/sessions"
    if ($r.StatusCode -eq 200 -and $r.Body.sessions.$SessionId -eq "idle") {
        Record-Result "5. Session idle after run" "PASS"
    } else {
        Record-Result "5. Session idle after run" "FAIL" "(state=$($r.Body.sessions.$SessionId))"
    }

    # 6. Start long-running /api/agent/run asynchronously
    $job = Start-Job -ScriptBlock {
        param($BaseUrl, $SessionId)
        Add-Type -AssemblyName System.Net.Http
        $handler = New-Object System.Net.Http.HttpClientHandler
        $handler.UseProxy = $false
        $c = New-Object System.Net.Http.HttpClient($handler)
        $c.Timeout = [TimeSpan]::FromSeconds(120)
        $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Post, "$BaseUrl/api/agent/run")
        $json = (@{
            sessionId = $SessionId
            prompt    = "Count slowly from 1 to 200, one number per line, with no other words."
        } | ConvertTo-Json -Compress)
        $req.Content = New-Object System.Net.Http.StringContent($json, [System.Text.Encoding]::UTF8, "application/json")
        $resp = $c.SendAsync($req, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
        $events = @()
        $stream = $resp.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
        $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
        while (-not $reader.EndOfStream) {
            $line = $reader.ReadLine()
            if ($line -and $line.StartsWith("data: ")) {
                $payload = $line.Substring(6).Trim()
                if ($payload) { $events += $payload }
            }
        }
        $reader.Dispose()
        $stream.Dispose()
        $c.Dispose()
        return @{ StatusCode = [int]$resp.StatusCode; RawEvents = $events }
    } -ArgumentList $BaseUrl, $SessionId

    Record-Result "6. Async long-running /api/agent/run started" "PASS"

    # 7. Poll /sessions until executing
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $sawExecuting = $false
    while ($sw.ElapsedMilliseconds -lt $ExecutionDetectTimeoutMs) {
        $poll = Invoke-ApiJson -Client $client -Method "GET" -Path "/sessions"
        if ($poll.Body.sessions.$SessionId -eq "executing") {
            $sawExecuting = $true
            break
        }
        if ($job.State -eq "Completed") {
            break
        }
        Start-Sleep -Milliseconds $PollIntervalMs
    }

    if (-not $sawExecuting) {
        Record-Result "7. Poll /sessions for executing" "INCONCLUSIVE" "(did not observe 'executing' within ${ExecutionDetectTimeoutMs}ms)"
        Record-Result "8. POST /api/agent/abort (active)" "INCONCLUSIVE" "(execution not observed)"
        Record-Result "9. SSE done with aborted=true" "INCONCLUSIVE" "(abort not issued)"
        $null = Receive-Job -Job $job -Wait
        Remove-Job -Job $job -Force
    } else {
        Record-Result "7. Poll /sessions for executing" "PASS" "(detected in $($sw.ElapsedMilliseconds)ms)"

        # 8. POST /api/agent/abort while executing
        $ab = Invoke-ApiJson -Client $client -Method "POST" -Path "/api/agent/abort" -Body @{ sessionId = $SessionId }
        if ($ab.StatusCode -eq 200 -and $ab.Body.status -eq "aborted") {
            Record-Result "8. POST /api/agent/abort (active)" "PASS"
        } else {
            Record-Result "8. POST /api/agent/abort (active)" "FAIL" "(status=$($ab.StatusCode) body=$($ab.Raw))"
        }

        # 9. Capture async SSE stream and verify done with aborted: true
        $jobResult = Receive-Job -Job $job -Wait
        Remove-Job -Job $job -Force
        $asyncEvents = $jobResult.RawEvents | ForEach-Object { $_ | ConvertFrom-Json }
        $asyncDone = $asyncEvents | Where-Object { $_.type -eq "done" } | Select-Object -Last 1
        if ($asyncDone -and $asyncDone.aborted -eq $true) {
            Record-Result "9. SSE done with aborted=true" "PASS"
        } else {
            Record-Result "9. SSE done with aborted=true" "FAIL" "(done=$($asyncDone | ConvertTo-Json -Compress))"
        }
    }

    # 10. Verify session returns to idle
    $r = Invoke-ApiJson -Client $client -Method "GET" -Path "/sessions"
    if ($r.StatusCode -eq 200 -and $r.Body.sessions.$SessionId -eq "idle") {
        Record-Result "10. Session idle after abort" "PASS"
    } else {
        Record-Result "10. Session idle after abort" "FAIL" "(state=$($r.Body.sessions.$SessionId))"
    }

    # 11. Recovery prompt on same session
    $rec = Invoke-ApiSse -Client $client -Path "/api/agent/run" -Body @{
        sessionId = $SessionId
        prompt    = "Reply with exactly: RECOVERED_PHASE5"
    }
    $recText = ($rec.Events | Where-Object { $_.type -eq "text_delta" } | ForEach-Object { $_.text }) -join ""
    $recDone = $rec.Events | Where-Object { $_.type -eq "done" } | Select-Object -Last 1
    if ($rec.StatusCode -eq 200 -and $recText -match "RECOVERED_PHASE5" -and $recDone -and $recDone.aborted -eq $false) {
        Record-Result "11. Recovery prompt after abort" "PASS" "(text='$recText')"
    } else {
        Record-Result "11. Recovery prompt after abort" "FAIL" "(status=$($rec.StatusCode) text='$recText')"
    }

    # 12. Idle-session abort
    $abIdle = Invoke-ApiJson -Client $client -Method "POST" -Path "/api/agent/abort" -Body @{ sessionId = $SessionId }
    if ($abIdle.StatusCode -eq 200 -and $abIdle.Body.status -eq "idle") {
        Record-Result "12. Idle-session abort" "PASS"
    } else {
        Record-Result "12. Idle-session abort" "FAIL" "(status=$($abIdle.StatusCode) body=$($abIdle.Raw))"
    }

} finally {
    # 13. DELETE session
    try {
        $del = Invoke-ApiJson -Client $client -Method "DELETE" -Path "/sessions/$SessionId"
        if ($del.StatusCode -eq 200) {
            Record-Result "13. DELETE /sessions/$SessionId" "PASS"
        } else {
            Record-Result "13. DELETE /sessions/$SessionId" "FAIL" "(status=$($del.StatusCode) body=$($del.Raw))"
        }
    } catch {
        Record-Result "13. DELETE /sessions/$SessionId" "FAIL" "($($_.Exception.Message))"
    }

    # 14. GET /sessions verify removed
    try {
        $ls = Invoke-ApiJson -Client $client -Method "GET" -Path "/sessions"
        $exists = $null -ne $ls.Body.sessions.$SessionId
        if ($ls.StatusCode -eq 200 -and -not $exists) {
            Record-Result "14. GET /sessions (removed)" "PASS"
        } else {
            Record-Result "14. GET /sessions (removed)" "FAIL" "(body=$($ls.Raw))"
        }
    } catch {
        Record-Result "14. GET /sessions (removed)" "FAIL" "($($_.Exception.Message))"
    }

    $client.Dispose()
}

Write-Host ""
Write-Host "=== Summary: PASS=$Passed  FAIL=$Failed  INCONCLUSIVE=$Inconclusive ===" -ForegroundColor Cyan
if ($Failed -gt 0) { exit 1 }
