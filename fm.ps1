# fm.ps1 - PowerShell equivalent of fm.bat

# Change to project directory
Set-Location -Path "C:\FM"

# Activate virtual environment (PowerShell)
$activatePs = Join-Path $PWD "venv\Scripts\Activate.ps1"
if (Test-Path $activatePs) {
    . $activatePs
} else {
    $activateBat = Join-Path $PWD "venv\Scripts\activate.bat"
    if (Test-Path $activateBat) {
        Write-Warning "Activate.ps1 not found. Running activate.bat via cmd.exe (will not persist in this PowerShell session)."
        cmd /c "\"$activateBat\""
    } else {
        Write-Warning "No virtualenv activation script found in .\venv\Scripts\."
    }
}

# Run Streamlit
try {
    & streamlit run app.py
} catch {
    Write-Error "Failed to start Streamlit: $_"
}

# Pause
Read-Host -Prompt "Press Enter to exit..."
