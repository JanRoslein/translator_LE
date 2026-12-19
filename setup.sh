#!/bin/bash

# Translation Application Setup Script
# This script automates the initial setup process

set -e

echo "╔═══════════════════════════════════════════════════════════╗"
echo "║         Translation Application Setup                     ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo ""

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check Python version
echo -e "${YELLOW}Checking Python version...${NC}"
python_version=$(python3 --version 2>&1 | cut -d' ' -f2)
echo "Python version: $python_version"

# Extract major.minor version
major=$(echo $python_version | cut -d'.' -f1)
minor=$(echo $python_version | cut -d'.' -f2)

if [ "$major" -lt 3 ] || ([ "$major" -eq 3 ] && [ "$minor" -lt 9 ]); then
    echo -e "${RED}Error: Python 3.9 or higher is required${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Python version check passed${NC}"
echo ""

# Create virtual environment
echo -e "${YELLOW}Creating virtual environment...${NC}"
if [ -d "venv" ]; then
    echo "Virtual environment already exists. Removing..."
    rm -rf venv
fi

python3 -m venv venv
echo -e "${GREEN}✓ Virtual environment created${NC}"
echo ""

# Activate virtual environment
echo -e "${YELLOW}Activating virtual environment...${NC}"
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" ]]; then
    # Windows
    source venv/Scripts/activate
else
    # Linux/macOS
    source venv/bin/activate
fi

echo -e "${GREEN}✓ Virtual environment activated${NC}"
echo ""

# Upgrade pip
echo -e "${YELLOW}Upgrading pip...${NC}"
pip install --upgrade pip
echo -e "${GREEN}✓ pip upgraded${NC}"
echo ""

# Install dependencies
echo -e "${YELLOW}Installing dependencies...${NC}"
pip install -r requirements.txt
echo -e "${GREEN}✓ Dependencies installed${NC}"
echo ""

# Create environment file
echo -e "${YELLOW}Creating environment file...${NC}"
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo -e "${GREEN}✓ .env file created${NC}"
    echo ""
    echo -e "${YELLOW}Please edit .env file with your settings before running the application${NC}"
    echo "Required settings:"
    echo "  - LLM_BASE_URL (e.g., http://localhost:8080/v1)"
    echo "  - LLM_MODEL (e.g., qwen3.5-35b-a3b-ud-q8_k_xl)"
    echo "  - SECRET_KEY (generate a secure random key)"
else
    echo -e "${GREEN}✓ .env file already exists${NC}"
fi
echo ""

# Create necessary directories
echo -e "${YELLOW}Creating directories...${NC}"
mkdir -p uploads logs
echo -e "${GREEN}✓ Directories created${NC}"
echo ""

# Print summary
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║                  Setup Complete!                          ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo ""
echo "Next steps:"
echo "1. Edit .env file with your LLM server settings"
echo "2. Start your llama.cpp server (if not already running)"
echo "3. Run: python run.py"
echo "4. Open browser: http://localhost:5000"
echo ""
echo "To run tests: python -m pytest tests/ -v"
echo ""
echo -e "${YELLOW}For detailed instructions, see INSTALLATION.md${NC}"