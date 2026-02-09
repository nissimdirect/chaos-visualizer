#!/bin/bash
# Chaos Visualizer — Setup Script for New Machine
# Run this on ANY macOS computer to get Chaos Visualizer running.
# Usage: bash setup.sh

set -e

echo "=== Chaos Visualizer Setup ==="
echo ""

# Check Python 3
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 not found. Install from python.org or: brew install python3"
    exit 1
fi

PYTHON_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "Python: $PYTHON_VER"

# Check pip
if ! python3 -m pip --version &> /dev/null; then
    echo "ERROR: pip not found. Run: python3 -m ensurepip"
    exit 1
fi

# Create venv
echo "Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# Verify imports
echo "Verifying imports..."
python3 -c "
import sounddevice
import numpy
import scipy
import pygame
import rtmidi
print('All dependencies OK')
"

# Create desktop launcher
echo "Creating desktop launcher..."
APP_DIR="$HOME/Desktop/Chaos Visualizer.app"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"

cat > "$APP_DIR/Contents/MacOS/launch" << 'LAUNCHER'
#!/bin/bash
PROJECT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$PROJECT_DIR"
if [ -f "$PROJECT_DIR/venv/bin/python3" ]; then
    exec "$PROJECT_DIR/venv/bin/python3" "$PROJECT_DIR/chaos_visualizer.py" --preset 7 "$@"
else
    exec python3 "$PROJECT_DIR/chaos_visualizer.py" --preset 7 "$@"
fi
LAUNCHER
chmod +x "$APP_DIR/Contents/MacOS/launch"

cat > "$APP_DIR/Contents/Info.plist" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>CFBundleExecutable</key>
	<string>launch</string>
	<key>CFBundleIdentifier</key>
	<string>com.popchaoslabs.chaos-visualizer</string>
	<key>CFBundleName</key>
	<string>Chaos Visualizer</string>
	<key>CFBundlePackageType</key>
	<string>APPL</string>
	<key>NSMicrophoneUsageDescription</key>
	<string>Chaos Visualizer needs microphone access for audio-reactive visuals.</string>
</dict>
</plist>
PLIST

echo ""
echo "=== Setup Complete ==="
echo ""
echo "To run:"
echo "  Double-click 'Chaos Visualizer' on your Desktop"
echo "  OR: source venv/bin/activate && python3 chaos_visualizer.py"
echo ""
echo "Controls:"
echo "  1-9, 0 = Switch presets"
echo "  D = Debug overlay"
echo "  E = Exhibition mode"
echo "  R = Start/stop recording"
echo "  ESC = Quit"
