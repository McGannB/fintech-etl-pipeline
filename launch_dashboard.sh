#!/bin/bash
echo ""
echo " ========================================="
echo "   FraudLens  |  Transaction Analytics"
echo " ========================================="
echo ""

# Check for database
if [ ! -f "outputs/transactions.db" ]; then
    echo " [!] No database found. Running ETL pipeline first..."
    echo ""
    python3 etl_pipeline.py
    if [ $? -ne 0 ]; then
        echo ""
        echo " [ERROR] Pipeline failed. Make sure fraudTrain.csv is in the data/ folder."
        echo " Download from: https://www.kaggle.com/datasets/kartik2112/fraud-detection"
        exit 1
    fi
fi

echo " [OK] Database found."
echo " [>>] Starting dashboard..."
echo ""
echo " Open your browser at:  http://localhost:5000"
echo " Press Ctrl+C to stop."
echo ""

# Open browser after 2s (Mac)
if [[ "$OSTYPE" == "darwin"* ]]; then
    (sleep 2 && open http://localhost:5000) &
fi

python3 dashboard/app.py
