"""
Fallback Voice Activity Detection implementation
Uses librosa-based energy detection instead of WebRTC VAD
"""

import numpy as np
import librosa
from typing import Optional
import io

class FallbackVAD:
    """
    Simple energy-based Voice Activity Detection
    Alternative to webrtcvad for Windows compatibility
    """
    
    def __init__(self, aggressiveness: int = 2):
        self.aggressiveness = aggressiveness
        self.sample_rate = 16000
        
        # Thresholds based on aggressiveness level
        self.energy_thresholds = {
            0: 0.001,   # Least aggressive
            1: 0.005,
            2: 0.01,    # Default
            3: 0.02     # Most aggressive
        }
        
        self.energy_threshold = self.energy_thresholds.get(aggressiveness, 0.01)
    
    def is_speech(self, frame: bytes, sample_rate: int) -> bool:
        """
        Determine if audio frame contains speech
        
        Args:
            frame: Audio frame as bytes (16-bit PCM)
            sample_rate: Sample rate of the audio
            
        Returns:
            bool: True if frame likely contains speech
        """
        try:
            # Convert bytes to numpy array
            audio_data = np.frombuffer(frame, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Calculate RMS energy
            rms_energy = np.sqrt(np.mean(audio_data ** 2))
            
            # Calculate zero crossing rate
            zero_crossings = np.sum(np.abs(np.diff(np.sign(audio_data)))) / (2 * len(audio_data))
            
            # Calculate spectral centroid (if frame is long enough)
            if len(audio_data) > 512:
                try:
                    spectral_centroid = np.mean(librosa.feature.spectral_centroid(
                        y=audio_data, sr=sample_rate
                    ))
                    # Normalize spectral centroid
                    spectral_feature = min(spectral_centroid / 4000.0, 1.0)
                except:
                    spectral_feature = 0.5
            else:
                spectral_feature = 0.5
            
            # Combined decision based on multiple features
            energy_score = min(rms_energy / self.energy_threshold, 1.0)
            zcr_score = min(zero_crossings / 0.1, 1.0)  # Typical speech ZCR
            
            # Weighted combination
            speech_score = (
                0.6 * energy_score +
                0.2 * zcr_score +
                0.2 * spectral_feature
            )
            
            # Adjust threshold based on aggressiveness
            threshold = 0.3 + (self.aggressiveness * 0.1)
            
            return speech_score > threshold
            
        except Exception as e:
            print(f"VAD error: {e}")
            # If analysis fails, assume it's speech to be safe
            return True

class LibrosaVAD:
    """
    Advanced librosa-based Voice Activity Detection
    More sophisticated than FallbackVAD
    """
    
    def __init__(self, aggressiveness: int = 2):
        self.aggressiveness = aggressiveness
        self.sample_rate = 16000
        
    def detect_voice_activity_advanced(self, audio_data: bytes) -> bool:
        """
        Advanced voice activity detection using multiple audio features
        
        Args:
            audio_data: Raw audio bytes
            
        Returns:
            bool: True if voice activity detected
        """
        try:
            # Load audio from bytes
            audio_array, sr = librosa.load(io.BytesIO(audio_data), sr=16000, mono=True)
            
            if len(audio_array) < 0.1 * sr:  # Less than 100ms
                return False
            
            # Feature extraction
            features = self._extract_vad_features(audio_array, sr)
            
            # Decision logic
            return self._make_vad_decision(features)
            
        except Exception as e:
            print(f"Advanced VAD error: {e}")
            return True  # Default to speech if error
    
    def _extract_vad_features(self, audio: np.ndarray, sr: int) -> dict:
        """Extract features for VAD decision"""
        features = {}
        
        try:
            # Energy features
            features['rms_energy'] = np.mean(librosa.feature.rms(y=audio))
            features['spectral_centroid'] = np.mean(librosa.feature.spectral_centroid(y=audio, sr=sr))
            features['spectral_rolloff'] = np.mean(librosa.feature.spectral_rolloff(y=audio, sr=sr))
            features['zero_crossing_rate'] = np.mean(librosa.feature.zero_crossing_rate(audio))
            
            # MFCC features (first few coefficients)
            mfccs = librosa.feature.mfcc(y=audio, sr=sr, n_mfcc=5)
            for i in range(min(3, mfccs.shape[0])):
                features[f'mfcc_{i+1}'] = np.mean(mfccs[i])
            
            # Spectral features
            features['spectral_bandwidth'] = np.mean(librosa.feature.spectral_bandwidth(y=audio, sr=sr))
            features['spectral_contrast'] = np.mean(librosa.feature.spectral_contrast(y=audio, sr=sr))
            
        except Exception as e:
            print(f"Feature extraction error: {e}")
            # Fallback to basic energy
            features['rms_energy'] = np.sqrt(np.mean(audio ** 2))
            
        return features
    
    def _make_vad_decision(self, features: dict) -> bool:
        """Make VAD decision based on extracted features"""
        try:
            # Thresholds based on typical speech characteristics
            energy_threshold = 0.01 * (1 + self.aggressiveness * 0.5)
            zcr_min, zcr_max = 0.01, 0.3
            centroid_min = 500
            
            # Energy check
            if features.get('rms_energy', 0) < energy_threshold:
                return False
            
            # Zero crossing rate check (speech typically has moderate ZCR)
            zcr = features.get('zero_crossing_rate', 0)
            if zcr < zcr_min or zcr > zcr_max:
                return False
            
            # Spectral centroid check (speech has energy in mid frequencies)
            centroid = features.get('spectral_centroid', 0)
            if centroid < centroid_min:
                return False
            
            # If all checks pass, likely speech
            return True
            
        except Exception as e:
            print(f"VAD decision error: {e}")
            return True

# Factory function to create appropriate VAD
def create_vad(aggressiveness: int = 2, use_advanced: bool = True):
    """
    Create VAD instance with fallback support
    
    Args:
        aggressiveness: VAD sensitivity (0-3)
        use_advanced: Whether to use advanced librosa-based VAD
        
    Returns:
        VAD instance
    """
    # try:
    #     # Try to import webrtcvad first
    #     import webrtcvad
    #     print("✅ Using WebRTC VAD")
    #     return webrtcvad.Vad(aggressiveness)
    # except ImportError:
    #     print("⚠️ WebRTC VAD not available, using fallback")
    #     if use_advanced:
    #         return LibrosaVAD(aggressiveness)
    #     else:
    #         return FallbackVAD(aggressiveness)
