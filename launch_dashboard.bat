@echo off
title FraudLens — Starting Dashboard

echo.
echo  =========================================
echo    FraudLens  ^|  Transaction Analytics
echo  =========================================
echo.

REM Check if database exists
IF NOT EXIST "outputs\transactions.db" (
    echo  [!] No database found. Running ETL pipeline first...
    echo.
    python etl_pipeline.py
    IF ERRORLEVEL 1 (
        echo.
        echo  [ERROR] Pipeline failed. Make sure fraudTrain.csv is in the data\ folder.
        echo  Download from: https://www.kaggle.com/datasets/kartik2112/fraud-detection
        pause
        exit /b 1
    )
    echo.
)

echo  [OK] Database found.
echo  [>>] Starting dashboard server...
echo.
echo  Open your browser at:  http://localhost:5000
echo  Press Ctrl+C to stop the server.
echo.

REM Open browser after 2 second delay
start /b cmd /c "timeout /t 2 >nul && start http://localhost:5000"

REM Start Flask
python dashboard\app.py

pause
