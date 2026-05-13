#!/bin/bash
# Cross-platform Setup Script for Stealth Automation Tool

echo "========================================"
echo "  Stealth Automation Tool - Setup"
echo "========================================"
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed"
    echo "Please install Python 3.10+ from https://www.python.org/"
    exit 1
fi

# Check Node.js
if ! command -v node &> /dev/null; then
    echo "ERROR: Node.js is not installed"
    echo "Please install Node.js from https://nodejs.org/"
    exit 1
fi

# Setup Server
echo ""
echo "[1/2] Setting up Python server..."
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
deactivate
cd ..
echo "Server setup complete!"

# Setup Interface
echo ""
echo "[2/2] Setting up Node.js interface..."
cd interface
npm install
cd ..
echo "Interface setup complete!"

# Instructions
echo ""
echo "========================================"
echo "  Setup Complete!"
echo "========================================"
echo ""
echo "Next steps:"
echo "  1. Copy server/.env.example to server/.env"
echo "  2. Edit server/.env and add provider API keys (e.g. GEMINI_API_KEY)"
echo "  3. Set LLM_PROFILE_1..8 in server/.env (provider/model format)"
echo "  4. Install OpenCode CLI: https://opencode.ai/docs"
echo "  5. Run: cd interface && npm run dev"
echo ""
