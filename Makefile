.PHONY: help install setup-server setup-interface dev clean test

# Default target
help:
	@echo "Available commands:"
	@echo "  make install        - Complete setup (server + interface)"
	@echo "  make setup-server   - Setup Python server only"
	@echo "  make setup-interface - Setup Node.js interface only"
	@echo "  make dev            - Run the app in development mode"
	@echo "  make clean          - Clean build artifacts and dependencies"
	@echo "  make test           - Run tests (if available)"

# Complete installation
install: setup-server setup-interface
	@echo "Installation complete!"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Create a .env file in the server/ directory"
	@echo "  2. Add your GEMINI_API_KEY=your_key_here"
	@echo "  3. Run 'make dev' to start the app"

# Setup Python server
setup-server:
	@echo "Setting up Python server..."
	@cd server && (python3 -m venv .venv || python -m venv .venv)
	# Use the venv python to run pip; support both Windows and Unix venv layouts.
	@cd server && ( .venv/Scripts/python -m pip install --upgrade pip || .venv/bin/python -m pip install --upgrade pip )
	@cd server && ( .venv/Scripts/python -m pip install -r requirements.txt || .venv/bin/python -m pip install -r requirements.txt )
	@echo "Server setup complete!"

# Setup Node.js interface
setup-interface:
	@echo "Setting up Node.js interface..."
	@cd interface && npm install
	@echo "Interface setup complete!"

# Run development server
dev:
	@echo "Starting development server..."
	@cd interface && npm run dev

clean:
	@echo "Cleaning build artifacts..."
	@rm -rf server/.venv
	@rm -rf server/__pycache__
	@rm -rf server/*.pyc
	@rm -f server/*.png
	@rm -rf interface/node_modules
	@rm -rf interface/dist
	@rm -rf interface/dist-electron
	@rm -f interface/*.png
	@echo "Clean complete!"

test:
	@echo "Running tests..."
	@echo "No tests configured yet."
