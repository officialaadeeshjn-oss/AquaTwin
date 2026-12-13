#!/usr/bin/env python3
"""
AquaTwin v2 Quick Start Script
Sets up environment, downloads sample data, and starts the server.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def run_command(cmd: list, description: str, check: bool = True) -> bool:
    """Run a shell command."""
    print(f"\n{'='*60}")
    print(f"🔧 {description}")
    print(f"Command: {' '.join(cmd)}")
    print('='*60)
    
    try:
        result = subprocess.run(cmd, check=check, capture_output=False)
        return result.returncode == 0
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed: {e}")
        return False
    except FileNotFoundError:
        print(f"❌ Command not found: {cmd[0]}")
        return False


def check_python_version():
    """Check Python version is 3.10+."""
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 10):
        print(f"❌ Python 3.10+ required, found {version.major}.{version.minor}")
        return False
    print(f"✅ Python {version.major}.{version.minor}.{version.micro}")
    return True


def setup_conda_env():
    """Create conda environment from environment.yml."""
    env_file = Path("environment.yml")
    if not env_file.exists():
        print("❌ environment.yml not found")
        return False
    
    # Check if env already exists
    result = subprocess.run(
        ["conda", "env", "list"], capture_output=True, text=True
    )
    if "aquatwin" in result.stdout:
        print("✅ Conda environment 'aquatwin' already exists")
        return True
    
    return run_command(
        ["conda", "env", "create", "-f", "environment.yml"],
        "Creating conda environment"
    )


def install_pip_deps():
    """Install pip dependencies."""
    return run_command(
        ["pip", "install", "-r", "requirements.txt"],
        "Installing pip dependencies"
    )


def download_sample_data():
    """Generate sample data."""
    return run_command(
        ["python", "scripts/download_sample_data.py"],
        "Generating sample data"
    )


def run_tests():
    """Run unit tests."""
    return run_command(
        ["python", "-m", "pytest", "tests/", "-v"],
        "Running unit tests",
        check=False  # Don't fail on test failures
    )


def start_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = True):
    """Start the FastAPI server."""
    cmd = [
        "python", "-m", "uvicorn",
        "backend.main:app",
        "--host", host,
        "--port", str(port),
    ]
    if reload:
        cmd.append("--reload")
    
    print(f"\n🚀 Starting AquaTwin server on http://{host}:{port}")
    print("   Press Ctrl+C to stop")
    print("   API docs: http://localhost:8000/docs")
    print("   Frontend: http://localhost:8000")
    
    try:
        subprocess.run(cmd, check=True)
    except KeyboardInterrupt:
        print("\n👋 Server stopped")
    except subprocess.CalledProcessError as e:
        print(f"❌ Server failed: {e}")


def start_frontend_only(port: int = 8001):
    """Start just the frontend static server."""
    frontend_dir = Path("frontend")
    if not frontend_dir.exists():
        print("❌ Frontend directory not found")
        return
    
    print(f"\n🌐 Starting frontend on http://localhost:{port}")
    print("   (Backend must be running separately on port 8000)")
    
    try:
        subprocess.run(
            ["python", "-m", "http.server", str(port)],
            cwd=frontend_dir,
            check=True
        )
    except KeyboardInterrupt:
        print("\n👋 Frontend server stopped")


def main():
    parser = argparse.ArgumentParser(description="AquaTwin v2 Quick Start")
    parser.add_argument("--setup-only", action="store_true", help="Only setup environment and data")
    parser.add_argument("--skip-tests", action="store_true", help="Skip running tests")
    parser.add_argument("--no-reload", action="store_true", help="Disable auto-reload")
    parser.add_argument("--frontend-only", action="store_true", help="Start only frontend server")
    parser.add_argument("--port", type=int, default=8000, help="Backend port")
    parser.add_argument("--frontend-port", type=int, default=8001, help="Frontend port")
    
    args = parser.parse_args()
    
    print("🌊 AquaTwin v2 - Digital Twin for Water Bodies")
    print("=" * 60)
    
    # Check Python
    if not check_python_version():
        sys.exit(1)
    
    # Frontend only mode
    if args.frontend_only:
        start_frontend_only(args.frontend_port)
        return
    
    # Setup environment
    print("\n📦 Setting up environment...")
    
    # Try conda first, fallback to pip
    conda_ok = True
    try:
        subprocess.run(["conda", "--version"], capture_output=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        conda_ok = False
        print("⚠️ Conda not found, using pip only")
    
    if conda_ok:
        setup_conda_env()
    else:
        install_pip_deps()
    
    # Generate sample data
    print("\n📊 Preparing sample data...")
    download_sample_data()
    
    # Run tests
    if not args.skip_tests:
        print("\n🧪 Running tests...")
        run_tests()
    
    if args.setup_only:
        print("\n✅ Setup complete! Run without --setup-only to start the server.")
        return
    
    # Start server
    print("\n🚀 Starting server...")
    start_server(
        host="0.0.0.0",
        port=args.port,
        reload=not args.no_reload
    )


if __name__ == "__main__":
    main()