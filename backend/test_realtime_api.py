"""
Test GPT-4o Realtime API Setup
Run this to verify everything is configured correctly
"""
import os
from dotenv import load_dotenv

load_dotenv()

print("=" * 60)
print("GPT-4o Realtime API Configuration Test")
print("=" * 60)

# Check OpenAI API Key
openai_key = os.getenv("OPENAI_API_KEY", "")
if openai_key and openai_key != "your_openai_api_key_here":
    print("✅ OpenAI API Key: Configured")
    print(f"   Key: {openai_key[:10]}...{openai_key[-4:]}")
else:
    print("❌ OpenAI API Key: NOT configured")
    print("   Please add OPENAI_API_KEY to .env file")
    print("   Get your key from: https://platform.openai.com/api-keys")

# Check Model
model = os.getenv("OPENAI_REALTIME_MODEL", "")
if model:
    print(f"✅ Model: {model}")
else:
    print("❌ Model: NOT configured")

print("\n" + "=" * 60)

# Test OpenAI package
try:
    import openai
    print("✅ OpenAI package: Installed")
    print(f"   Version: {openai.__version__}")
except ImportError:
    print("❌ OpenAI package: NOT installed")
    print("   Run: pip install openai>=1.54.0")

# Test websockets package
try:
    import websockets
    print("✅ Websockets package: Installed")
except ImportError:
    print("❌ Websockets package: NOT installed")
    print("   Run: pip install websockets")

print("\n" + "=" * 60)

# Test module import
try:
    from modules_consolidated.voice_realtime import realtime_service
    print("✅ Realtime module: Loaded successfully")
    print(f"   Active sessions: {len(realtime_service.active_sessions)}")
except Exception as e:
    print(f"❌ Realtime module: Failed to load")
    print(f"   Error: {e}")

print("\n" + "=" * 60)
print("Summary")
print("=" * 60)

if openai_key and openai_key != "your_openai_api_key_here":
    print("\n🎉 Configuration looks good!")
    print("\nNext steps:")
    print("1. Start your backend server")
    print("2. Test the status endpoint:")
    print("   curl http://localhost:8000/api/voice/realtime/status")
    print("3. Update frontend to use WebSocket")
    print("4. Test voice conversation")
else:
    print("\n⚠️ Configuration incomplete!")
    print("\nRequired:")
    print("1. Add OPENAI_API_KEY to backend/.env")
    print("2. Get API key from: https://platform.openai.com/api-keys")
    print("3. Restart backend server")
    print("4. Run this test again")

print("\n" + "=" * 60)
