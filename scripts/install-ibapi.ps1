param(
    [Parameter(Mandatory = $true)]
    [string]$PythonClientPath,

    [string]$PythonExe = ".\.venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path (Join-Path $PythonClientPath "ibapi"))) {
    throw "The supplied folder does not contain the official ibapi Python package. Expected the TWS API source/pythonclient folder."
}
if (-not (Test-Path $PythonExe)) {
    throw "Python executable not found: $PythonExe. Create the project virtual environment first."
}

& $PythonExe -m pip install --upgrade pip setuptools
& $PythonExe -m pip install $PythonClientPath
& $PythonExe -c "import ibapi; print('IBKR API Python package installed:', ibapi.__file__)"
