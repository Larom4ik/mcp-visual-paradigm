# ==============================================================================
# Universal Build and Deployment Script for Visual Paradigm MCP Plugin
# Supports Visual Paradigm 14.x, 15.x, 16.x, 17.x, 18.x+ (CE/SE/PE/EE)
# Compiles to Java 8 bytecode for universal JRE 8 / 11 / 17 / 21 compatibility.
# ==============================================================================
param(
    [string]$VpDir = "",
    [switch]$Deploy = $true,
    [switch]$DeployOnly = $false
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$SrcDir    = Join-Path $ScriptDir "src"
$BinDir    = Join-Path $ScriptDir "bin"
$LibDir    = Join-Path $ScriptDir "lib"
$DistDir   = Join-Path $ScriptDir "dist"
$PluginId  = "com.mcp.visualparadigm"
$JarPath   = Join-Path $LibDir "mcp-plugin.jar"

function Find-VisualParadigmInstallations {
    $candidates = New-Object System.Collections.Generic.List[string]

    # 1. Explicit parameter
    if ($VpDir -and (Test-Path $VpDir)) {
        $candidates.Add($VpDir)
    }

    # 2. Visual Paradigm's own installation registry in %APPDATA%
    $installXml = Join-Path $env:APPDATA "VisualParadigm\.vpsuite_installation.xml"
    if (Test-Path $installXml) {
        try {
            [xml]$xml = Get-Content -Path $installXml -Raw
            foreach ($suite in $xml.suites.suite) {
                if ($suite.path -and (Test-Path $suite.path)) {
                    $candidates.Add($suite.path)
                }
            }
        } catch {}
    }

    # 3. Standard Windows installation directories (any edition & version, newest first)
    foreach ($root in @("C:\Program Files", "C:\Program Files (x86)", "D:\Program Files")) {
        if (Test-Path $root) {
            Get-ChildItem -Path $root -Directory -Filter "Visual Paradigm*" -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending |
                ForEach-Object { $candidates.Add($_.FullName) }
        }
    }

    # Deduplicate while preserving priority order
    $seen = @{}
    $unique = @()
    foreach ($c in $candidates) {
        $norm = $c.TrimEnd("\")
        if (-not $seen.ContainsKey($norm.ToLower())) {
            $seen[$norm.ToLower()] = $true
            $unique += $norm
        }
    }
    return $unique
}

function Find-OpenApiJar {
    param([string[]]$VpDirs)
    foreach ($dir in $VpDirs) {
        foreach ($rel in @("lib\openapi.jar", "bundled\openapi.jar")) {
            $jar = Join-Path $dir $rel
            if (Test-Path $jar) {
                return @{ Dir = $dir; Jar = $jar }
            }
        }
    }
    return $null
}

function Find-Javac {
    param([string]$DetectedVpDir)

    $candidates = New-Object System.Collections.Generic.List[string]

    if ($env:JAVA_HOME) {
        $candidates.Add((Join-Path $env:JAVA_HOME "bin\javac.exe"))
    }
    $cmd = Get-Command javac -ErrorAction SilentlyContinue
    if ($cmd) {
        $candidates.Add($cmd.Source)
    }
    # Scan common full JDK locations on Windows before VP's stripped bundled JRE
    foreach ($jdkRoot in @(
        "C:\Program Files\Java",
        "C:\Program Files\Eclipse Adoptium",
        "C:\Program Files\Microsoft",
        "C:\Program Files\Zulu",
        "C:\Program Files (x86)\Android\openjdk"
    )) {
        if (Test-Path $jdkRoot) {
            Get-ChildItem -Path $jdkRoot -Recurse -Filter "javac.exe" -ErrorAction SilentlyContinue |
                Sort-Object FullName -Descending |
                ForEach-Object { $candidates.Add($_.FullName) }
        }
    }

    if ($DetectedVpDir) {
        $candidates.Add((Join-Path $DetectedVpDir "jre\bin\javac.exe"))
    }

    foreach ($cand in $candidates) {
        if ($cand -and (Test-Path $cand)) {
            return $cand
        }
    }
    return $null
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Building Universal MCP Visual Paradigm Plugin..." -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

$skipBuild = $DeployOnly
if (-not $skipBuild) {
    $vpDirs = Find-VisualParadigmInstallations
    $vpMatch = Find-OpenApiJar -VpDirs $vpDirs
    $Javac = Find-Javac -DetectedVpDir ($vpMatch.Dir)

    if (-not $vpMatch -or -not $Javac) {
        if (Test-Path $JarPath) {
            Write-Host "[INFO] JDK or Visual Paradigm OpenAPI JAR not found; deploying prebuilt universal JAR." -ForegroundColor Yellow
            $skipBuild = $true
        } elseif (-not $vpMatch) {
            throw "Cannot find Visual Paradigm openapi.jar. Pass -VpDir 'C:\Path\To\Visual Paradigm' or use -DeployOnly."
        } else {
            throw "javac compiler not found. Install a JDK (8/11/17/21) or pass -DeployOnly to use the prebuilt JAR."
        }
    }
}

if (-not $skipBuild) {
    $OpenApiJar = $vpMatch.Jar
    Write-Host "[1/5] Detected Visual Paradigm: $($vpMatch.Dir)" -ForegroundColor Green
    Write-Host "      OpenAPI JAR: $OpenApiJar" -ForegroundColor DarkGreen
    Write-Host "[2/5] Using Java Compiler: $Javac" -ForegroundColor Green

    if (Test-Path $BinDir) { Remove-Item -Path $BinDir -Recurse -Force }
    New-Item -ItemType Directory -Path $BinDir -Force | Out-Null
    New-Item -ItemType Directory -Path $LibDir -Force | Out-Null
    New-Item -ItemType Directory -Path $DistDir -Force | Out-Null

    $JavaFiles = Get-ChildItem -Path $SrcDir -Filter "*.java" -Recurse | ForEach-Object { $_.FullName }
    Write-Host "[3/5] Compiling $($JavaFiles.Count) Java sources (Universal Java 8 bytecode target)..." -ForegroundColor Green

    # Try --release 8 first (strict Java 8 API & bytecode check); fall back to -source 8 -target 8 if ct.sym is absent
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $verOut = (& $Javac -version 2>&1) | Out-String
    $useLegacyFlags = ($verOut -match "javac 1\.8\.")
    if (-not $useLegacyFlags) {
        $testOut = (& $Javac -encoding UTF-8 --release 8 -cp "$OpenApiJar" -d "$BinDir" $JavaFiles 2>&1) | Out-String
        if ($LASTEXITCODE -ne 0 -and $testOut -match "release version 8 not supported") {
            Write-Host "      (--release 8 unavailable on this JRE; falling back to -source 8 -target 8)" -ForegroundColor Yellow
            $useLegacyFlags = $true
        } else {
            if ($testOut.Trim()) { Write-Host $testOut }
            if ($LASTEXITCODE -ne 0) {
                $ErrorActionPreference = $prevEap
                throw "Java compilation failed with exit code $LASTEXITCODE"
            }
        }
    }
    if ($useLegacyFlags) {
        & $Javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -cp "$OpenApiJar" -d "$BinDir" $JavaFiles
        if ($LASTEXITCODE -ne 0) {
            $ErrorActionPreference = $prevEap
            throw "Java compilation failed with exit code $LASTEXITCODE"
        }
    }
    $ErrorActionPreference = $prevEap

    if (Test-Path $JarPath) { Remove-Item $JarPath -Force }
    $JarExe = $Javac.Replace("javac.exe", "jar.exe")
    if (Test-Path $JarExe) {
        Push-Location $BinDir
        try {
            & $JarExe -cf "$JarPath" .
        } finally {
            Pop-Location
        }
    } else {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [System.IO.Compression.ZipFile]::CreateFromDirectory($BinDir, $JarPath)
    }
    Write-Host "[4/5] Built Universal JAR: $JarPath ($([math]::Round((Get-Item $JarPath).Length / 1KB, 1)) KB)" -ForegroundColor Green
}

if ($Deploy) {
    if (-not (Test-Path $JarPath)) {
        throw "Plugin JAR not found at $JarPath"
    }

    $UserPluginsDir  = Join-Path $env:APPDATA "VisualParadigm\plugins"
    $TargetPluginDir = Join-Path $UserPluginsDir $PluginId
    $TargetLibDir    = Join-Path $TargetPluginDir "lib"

    New-Item -ItemType Directory -Path $TargetLibDir -Force | Out-Null
    Copy-Item -Path (Join-Path $ScriptDir "plugin.xml") -Destination (Join-Path $TargetPluginDir "plugin.xml") -Force
    Copy-Item -Path $JarPath -Destination (Join-Path $TargetLibDir "mcp-plugin.jar") -Force

    $IconsDir = Join-Path $ScriptDir "icons"
    if (Test-Path $IconsDir) {
        $TargetIconsDir = Join-Path $TargetPluginDir "icons"
        New-Item -ItemType Directory -Path $TargetIconsDir -Force | Out-Null
        Copy-Item -Path "$IconsDir\*" -Destination $TargetIconsDir -Force
    }

    Write-Host "[5/5] Deployed plugin to: $TargetPluginDir" -ForegroundColor Green

    # Build standalone ZIP for distribution
    New-Item -ItemType Directory -Path $DistDir -Force | Out-Null
    $ZipPath = Join-Path $DistDir "mcp-visualparadigm-plugin.zip"
    if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }

    $StagingDir = Join-Path $DistDir "staging\$PluginId"
    if (Test-Path (Join-Path $DistDir "staging")) { Remove-Item (Join-Path $DistDir "staging") -Recurse -Force }
    New-Item -ItemType Directory -Path "$StagingDir\lib" -Force | Out-Null
    Copy-Item -Path (Join-Path $ScriptDir "plugin.xml") -Destination "$StagingDir\plugin.xml" -Force
    Copy-Item -Path $JarPath -Destination "$StagingDir\lib\mcp-plugin.jar" -Force
    if (Test-Path $IconsDir) {
        $StagingIconsDir = Join-Path $StagingDir "icons"
        New-Item -ItemType Directory -Path $StagingIconsDir -Force | Out-Null
        Copy-Item -Path "$IconsDir\*" -Destination $StagingIconsDir -Force
    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory((Join-Path $DistDir "staging"), $ZipPath)
    Remove-Item (Join-Path $DistDir "staging") -Recurse -Force
    Write-Host "Created distribution package: $ZipPath" -ForegroundColor Cyan
}

Write-Host "==========================================================" -ForegroundColor Green
Write-Host "BUILD AND DEPLOYMENT SUCCESSFUL!" -ForegroundColor Green
Write-Host "Compatible with Visual Paradigm 14.x / 15.x / 16.x / 17.x / 18.x+" -ForegroundColor Yellow
Write-Host "Restart Visual Paradigm to activate MCP Live Sync (127.0.0.1:19842)." -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Green
