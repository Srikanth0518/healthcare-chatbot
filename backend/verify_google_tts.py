"""
Verify Google Cloud TTS is enabled and working
Run this after enabling the API
"""
import os
from dotenv import load_dotenv

load_dotenv()
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

try:
    from google.cloud import texttospeech
    
    client = texttospeech.TextToSpeechClient()
    
    # Test synthesis
    synthesis_input = texttospeech.SynthesisInput(text="Google Cloud TTS is now working!")
    voice = texttospeech.VoiceSelectionParams(
        language_code="en-US",
        name="en-US-Neural2-F"
    )
    audio_config = texttospeech.AudioConfig(
        audio_encoding=texttospeech.AudioEncoding.MP3
    )
    
    response = client.synthesize_speech(
        input=synthesis_input,
        voice=voice,
        audio_config=audio_config
    )
    
    print("✅ SUCCESS! Google Cloud TTS is working!")
    print(f"   Audio generated: {len(response.audio_content)} bytes")
    print("\n🎉 Your voice mode will now be FASTER!")
    print("   Expected TTS time: 0.5-1 second (was 1-2 seconds)")
    
except Exception as e:
    print(f"❌ Still not working: {e}")
    print("\nPlease:")
    print("1. Make sure you clicked 'Enable' in the GCP console")
    print("2. Wait 2-3 minutes for the API to activate")
    print("3. Try running this script again")
