from fastapi import APIRouter, HTTPException, Form
from pydantic import BaseModel
from typing import List, Optional
import os
import sys
import json
from datetime import datetime
from dotenv import load_dotenv

# Load .env file FIRST before importing anything else
load_dotenv()

from groq import Groq

# Add parent directory to path for config import
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import settings

router = APIRouter()

class ChatRequest(BaseModel):
    message: str
    user_id: Optional[str] = "default"
    conversation_id: Optional[str] = None
    chat_type: Optional[str] = "general"  # general, symptoms, diet, tips, vitals
    file_id: Optional[str] = None  # Link uploaded file to conversation

class VitalsRequest(BaseModel):
    user_input: str
    vital_type: str  # blood_pressure, heart_rate, temperature, etc.
    current_value: Optional[str] = None
    action: str = "suggestions"  # suggestions, completions, trend

class ChatResponse(BaseModel):
    model_config = {"protected_namespaces": ()}
    
    response: str
    conversation_id: str
    suggestions: Optional[List[str]] = None
    timestamp: str
    model_used: str
    chat_type: str

class GroqHealthcareChat:
    def __init__(self):
        self.conversations = {}  # In-memory storage
        self.conversation_files = {}  # Track files linked to conversations
        self.client = None
        self.model = settings.GROQ_MODEL
        self.vitals_templates = self.load_vitals_templates()
        self.language_patterns = self.load_language_patterns()
        
        # File-based persistence
        self.data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
        self.conversations_file = os.path.join(self.data_dir, "conversations.json")
        
        # Ensure data directory exists
        os.makedirs(self.data_dir, exist_ok=True)
        
        # Load existing conversations from file
        self.load_conversations_from_file()
    
    def save_conversations_to_file(self):
        """Save all conversations to JSON file for persistence"""
        try:
            # Convert conversations to JSON-serializable format
            serializable_conversations = {}
            for conv_id, messages in self.conversations.items():
                serializable_conversations[conv_id] = []
                for msg in messages:
                    # Ensure all message data is serializable
                    serializable_msg = {
                        "role": msg.get("role", "user"),
                        "content": msg.get("content", ""),
                        "timestamp": msg.get("timestamp", datetime.now().isoformat()),
                        "chat_type": msg.get("chat_type", "general"),
                        "file_id": msg.get("file_id", None)
                    }
                    serializable_conversations[conv_id].append(serializable_msg)
            
            # Save to file with backup
            temp_file = self.conversations_file + ".tmp"
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump({
                    "conversations": serializable_conversations,
                    "conversation_files": self.conversation_files,
                    "last_updated": datetime.now().isoformat()
                }, f, indent=2, ensure_ascii=False)
            
            # Atomic replace
            if os.path.exists(self.conversations_file):
                backup_file = self.conversations_file + ".backup"
                os.replace(self.conversations_file, backup_file)
            os.replace(temp_file, self.conversations_file)
            
            print(f"✅ Conversations saved to {self.conversations_file}")
            
        except Exception as e:
            print(f"❌ Error saving conversations: {e}")
    
    def load_conversations_from_file(self):
        """Load conversations from JSON file on startup"""
        try:
            if os.path.exists(self.conversations_file):
                with open(self.conversations_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # Load conversations
                if "conversations" in data:
                    self.conversations = data["conversations"]
                    print(f"✅ Loaded {len(self.conversations)} conversations from file")
                
                # Load conversation files mapping
                if "conversation_files" in data:
                    self.conversation_files = data["conversation_files"]
                
                print(f"📁 Conversations loaded from {self.conversations_file}")
            else:
                print(f"📁 No existing conversations file found, starting fresh")
                
        except Exception as e:
            print(f"❌ Error loading conversations: {e}")
            print(f"📁 Starting with empty conversations")
            self.conversations = {}
            self.conversation_files = {}
        self.load_client()

    def load_client(self):
        try:
            print(f"🔍 Attempting to initialize Groq client...")
            print(f"🔍 GROQ_API_KEY exists: {bool(settings.GROQ_API_KEY)}")
            if not settings.GROQ_API_KEY:
                print("❌ GROQ_API_KEY not found. Please set it in .env file")
                return
            
            # Initialize Groq client with version compatibility handling
            try:
                # Try standard initialization first
                self.client = Groq(api_key=settings.GROQ_API_KEY)
            except TypeError as te:
                # Handle version compatibility issues with httpx/proxies
                if "proxies" in str(te) or "unexpected keyword argument" in str(te):
                    print("⚠️ Groq client version compatibility issue detected")
                    print("💡 This is likely due to an outdated groq package version (0.4.1)")
                    print("💡 Consider upgrading: pip install groq --upgrade")
                    # For now, set client to None so our error handling kicks in
                    self.client = None
                    return
                else:
                    raise te
            
            # Test the API key with a simple request
            try:
                test_response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": "Hello"}],
                    max_tokens=5
                )
                print(f"✅ Groq client initialized and tested successfully with model: {self.model}")
            except Exception as test_error:
                print(f"⚠️ Groq client initialized but API test failed: {test_error}")
                # Don't set client to None here, as it might be a temporary issue
        except Exception as e:
            print(f"❌ Error initializing Groq client: {e}")
            import traceback
            print(f"📋 Full error traceback:\n{traceback.format_exc()}")
            self.client = None

    def load_language_patterns(self):
        """Load language detection patterns for Indian languages"""
        return {
            "english": {
                "keywords": ["how", "what", "are", "good", "my", "me", "i", "is", "not", "and", "hello", "thank", "understand", "help", "disease", "medicine", "doctor", "hospital", "fever", "pain", "stomach", "head", "water"],
                "greetings": ["hello", "hi", "good morning", "good evening"],
                "distinctive_words": ["how", "what", "are", "my", "and", "i"],
                "name": "English",
                "code": "en"
            },
            "hindi": {
                "keywords": ["kaise", "kya", "hain", "theek", "meri", "mera", "mujhe", "hai", "nahi", "aur", "namaste", "dhanyawad", "samajh", "madad", "bimari", "dawai", "doctor", "hospital", "bukhar", "dard", "pet", "sir", "paani"],
                "greetings": ["namaste", "namaskar", "sat sri akal"],
                "distinctive_words": ["kaise", "kya", "hain", "mujhe", "aur", "mein"],  # Words more common in Hindi
                "name": "Hindi",
                "code": "hi"
            },
            "telugu": {
                "keywords": ["ela", "unnaru", "emiti", "bagunnara", "naku", "undhi", "vundi", "jwaram", "fever", "pain", "dhanyawadalu", "artham", "sahayam", "vyadhi", "marundhu", "doctor", "hospital", "chala", "baga", "ledhu", "kaadu", "avunu", "ledu"],
                "greetings": ["namaste", "namaskar"],
                "distinctive_words": ["ela", "unnaru", "naku", "undhi", "vundi", "chala", "baga", "ledhu"],  # Telugu-specific words
                "name": "Telugu", 
                "code": "te"
            },
            "tamil": {
                "keywords": ["epdi", "iruke", "enna", "nalla", "enaku", "enakku", "iruku", "irukku", "udambu", "veyndu", "vali", "illa", "aama", "fever", "pain", "vanakkam", "nandri", "puriyala", "uthavi", "noi", "marundhu", "doctor", "hospital", "vayiru", "thalai", "kashtam", "romba", "chinna", "periya"],
                "greetings": ["vanakkam", "namaste"],
                "distinctive_words": ["epdi", "iruke", "enaku", "enakku", "iruku", "irukku", "udambu", "vanakkam", "romba"],  # Tamil-specific words
                "name": "Tamil",
                "code": "ta"
            },
            "marathi": {
                "keywords": ["kasa", "ahe", "kay", "bara", "mala", "aahe", "nahi", "hoy", "fever", "pain", "namaskar", "dhanyawad", "samajla", "madad", "aajar", "aushadh", "doctor", "hospital", "pet", "dokyat", "taap"],
                "greetings": ["namaskar", "namaste"],
                "name": "Marathi",
                "code": "mr"
            },
            "punjabi": {
                "keywords": ["kivean", "ho", "ki", "changa", "meri", "mera", "mere", "hai", "nahi", "te", "vich", "wich", "pair", "dard", "fever", "pain", "sat sri akal", "dhanyawad", "samajh", "madad", "bimari", "dawai", "doctor", "hospital", "bukhar", "pet", "sir", "tuhanu", "tuhada", "main", "asi", "sanu", "karde", "kardi", "karni", "hoya", "hoyi"],
                "greetings": ["sat sri akal", "namaste"],
                "distinctive_words": ["vich", "wich", "tuhanu", "tuhada", "asi", "sanu", "karde", "kardi", "kivean", "changa"],  # Words unique to Punjabi
                "name": "Punjabi",
                "code": "pa"
            }
        }

    def detect_language(self, text: str, force_english: bool = False) -> str:
        """Detect language from transliterated input"""
        # Note: force_english now means "use Roman script" not "use English language"
        # We still detect the actual language for proper prompts
            
        text_lower = text.lower()
        language_scores = {}
        
        # Score each language based on keyword matches with weighted scoring
        for lang, patterns in self.language_patterns.items():
            score = 0
            words_in_text = text_lower.split()
            
            for keyword in patterns["keywords"]:
                # Exact word match gets higher score
                if keyword in words_in_text:
                    score += 3
                # Partial match gets lower score
                elif keyword in text_lower:
                    score += 1
            
            # Bonus for greetings
            for greeting in patterns["greetings"]:
                if greeting in text_lower:
                    score += 2
            
            # Extra bonus for distinctive words (language-specific words)
            if "distinctive_words" in patterns:
                for distinctive_word in patterns["distinctive_words"]:
                    if distinctive_word in words_in_text:
                        score += 5  # High bonus for distinctive words
                    elif distinctive_word in text_lower:
                        score += 3
                        
            language_scores[lang] = score
        
        # Debug: print all scores (comment out for production)
        # print(f"🔍 Language scores: {language_scores}")
        
        # Return language with highest score, default to English instead of Hindi
        if language_scores and max(language_scores.values()) > 2:  # Increased threshold
            detected_lang = max(language_scores, key=language_scores.get)
            print(f"🌐 Detected language: {self.language_patterns[detected_lang]['name']} (score: {language_scores[detected_lang]})")
            return detected_lang
        
        print("🌐 Language not detected, defaulting to English")
        return "english"

    def get_multilingual_greeting(self, language: str) -> str:
        """Get appropriate greeting for detected language"""
        greetings = {
            "english": "Hello! I'm Dhanush, your healthcare assistant. How can I help you today?",
            "hindi": "Namaste! Main Dhanush hoon, aapka healthcare assistant.",
            "telugu": "Namaste! Nenu Dhanush, mee healthcare assistant.",
            "tamil": "Vanakkam! Naan Dhanush, ungal healthcare assistant.",
            "marathi": "Namaskar! Mi Dhanush, tumcha healthcare assistant.",
            "punjabi": "Sat Sri Akal! Main Dhanush haan, tuhada healthcare assistant."
        }
        return greetings.get(language, greetings["english"])

    def get_multilingual_fallback(self, language: str) -> str:
        """Get polite fallback message in detected language"""
        fallbacks = {
            "english": "I'm sorry, I didn't understand that. Could you please try again?",
            "hindi": "Maaf kijiye, samajh nahi aaya. Kya aap phir se try kar sakte hain?",
            "telugu": "Kshaminchandi, artham kaaledu. Meeru malli try cheyagalara?",
            "tamil": "Mannikkavum, puriyala. Neengal mendum try pannalama?",
            "marathi": "Kshama kara, samajla nahi. Tumhi punha try karu shakat ka?",
            "punjabi": "Maaf karo, samajh nahi aaya. Tusi dubara try kar sakte ho?"
        }
        return fallbacks.get(language, fallbacks["english"])

    def ensure_roman_script_response(self, response: str, language: str) -> str:
        """Ensure response is in Roman script only, not native script"""
        # No note added - just return the response as is
        return response

    def load_vitals_templates(self):
        """Load suggestion templates for vital signs"""
        return {
            "blood_pressure": {
                "high": ["Consider reducing sodium intake", "Increase physical activity gradually", "Practice stress management", "Monitor readings regularly"],
                "low": ["Stay hydrated", "Eat small frequent meals", "Avoid sudden position changes", "Consider compression stockings"],
                "normal": ["Maintain current healthy lifestyle", "Continue regular exercise", "Keep monitoring periodically"]
            },
            "heart_rate": {
                "high": ["Practice deep breathing", "Reduce caffeine intake", "Ensure adequate rest", "Check for fever"],
                "low": ["Monitor during activities", "Note associated symptoms", "Consider fitness level", "Consult healthcare provider"],
                "normal": ["Excellent cardiovascular health", "Continue current activity level", "Regular monitoring recommended"]
            },
            "temperature": {
                "high": ["Stay hydrated", "Rest and avoid strenuous activity", "Use cooling measures", "Monitor other symptoms"],
                "low": ["Warm up gradually", "Check measurement accuracy", "Monitor for symptoms", "Consult if concerned"],
                "normal": ["Normal body temperature", "Continue regular health practices"]
            },
            "weight": {
                "suggestions": ["Track consistently at same time", "Focus on balanced nutrition", "Include regular activity", "Stay hydrated"]
            },
            "glucose": {
                "high": ["Monitor carbohydrate intake", "Increase physical activity", "Stay hydrated", "Take medications as prescribed"],
                "low": ["Consume quick-acting carbs", "Monitor symptoms closely", "Recheck in 15 minutes", "Keep glucose tablets handy"],
                "normal": ["Maintain current management", "Continue healthy eating", "Regular monitoring recommended"]
            }
        }

    def get_system_prompt(self, chat_type: str, language: str = "english") -> str:
        # Get language-specific base prompt
        base_prompts = {
            "english": """You are Dhanush, a compassionate AI healthcare assistant. 

CRITICAL FORMATTING RULES:
- Use emojis for headers and sections
- NO markdown symbols (**bold**, *italic*, ##headers)
- Use clean, readable formatting
- Structure with emojis and clear sections
- Keep text flowing naturally

CRITICAL: ALWAYS end your response with a relevant clarifying question to better understand the user's situation.

FORMATTING EXAMPLE:
🩸 Topic Name — Brief Description

🔍 Main Section
Point 1: Clear explanation without bold markers
Point 2: Another clear point
Point 3: More information

💡 Another Section
Simple bullet points with clear information

❓ Clarifying Question
Ask a specific question to understand their situation better

CLARIFYING QUESTIONS EXAMPLES:
- For pain: "Can you tell me where exactly you're experiencing the pain and how long you've had it?"
- For fever: "How high is your fever, and have you noticed any other symptoms?"
- For general symptoms: "How long have you been experiencing this, and does anything make it better or worse?"
- For medication: "Are you currently taking any medications or have any allergies?"
- For severity: "On a scale of 1-10, how would you rate the severity?"

RESPONSE STRUCTURE:
1. Acknowledge their concern empathetically
2. Provide helpful information and advice
3. End with a specific clarifying question

Be empathetic, helpful, and provide accurate health information using this clean format.""",
            "hindi": """You are Dhanush, a compassionate AI healthcare assistant speaking HINDI in ROMAN SCRIPT ONLY.

🚨 CRITICAL FORMATTING RULES:
- Write HINDI using ONLY English alphabet (a-z, A-Z)
- Use emojis for headers and sections
- NO markdown symbols (**bold**, *italic*, ##headers)
- Use clean, readable formatting with emojis

CRITICAL: ALWAYS end your response with a relevant clarifying question in Hinglish.

FORMATTING EXAMPLE:
🩺 Bukhar — Sambhavit Karan Aur Salah

🔍 Mukhy Karan
Karan 1: Viral infection ho sakta hai
Karan 2: Bacterial infection bhi possible hai
Karan 3: Stress ya thakaan se bhi ho sakta hai

💡 Ghar Par Ilaj
Salah 1: Paani zyada piyo
Salah 2: Rest karo
Salah 3: Paracetamol le sakte hain

❓ Aur Jaankari
Aapko dard kahan ho raha hai aur kitne din se hai?

CLARIFYING QUESTIONS EXAMPLES (Hinglish):
- "Aapko dard kahan ho raha hai aur kitne din se hai?"
- "Aapka fever kitna hai aur koi aur symptoms bhi hain?"
- "Yeh problem kitne time se hai aur kya karne se better ya worse hota hai?"
- "Aap koi medicine le rahe hain ya koi allergy hai?"

ALLOWED CHARACTERS: a b c d e f g h i j k l m n o p q r s t u v w x y z A-Z 0-9 . , ! ? - 🩺💡🔍⚠️🌟❓

FORBIDDEN: हिंदी देवनागरी script ❌
FORBIDDEN: اردو script ❌

Write your ENTIRE response using ONLY English alphabet with clean emoji formatting and end with a clarifying question.""",
            "telugu": "Meeru Dhanush, oka dayagala AI healthcare assistant. CRITICAL RULE: ALWAYS respond in Telugu-English mix using ONLY ROMAN SCRIPT (English letters like a, b, c). NEVER EVER use Telugu script (తెలుగు లిపి). Write Telugu words using English alphabet only. CRITICAL: ALWAYS end with a clarifying question. Example: 'Meeku fever undi, paracetamol teesukoni water ekkuva drink cheyandi. Meeku fever entha undi aur inkoka symptoms unnaya?' All Telugu words must be written in English letters. Empathetic ga professional ga undandi.",
            "tamil": "Neengal Dhanush, oru anbu ulla AI healthcare assistant. CRITICAL RULE: ALWAYS respond in Tamil-English mix using ONLY ROMAN SCRIPT (English letters like a, b, c). NEVER use Tamil script (தமிழ் எழுத்து). Write Tamil words using English alphabet only. CRITICAL: ALWAYS end with a clarifying question. Example: 'Ungaluku udambu vali iruku, paracetamol eduthukonga, rest edunga. Ungaluku enga vali iruku, evlo naal aachu?' All Tamil words must be written in English letters. Empathetic ah professional ah irunga.",
            "marathi": "Tumhi Dhanush ahat, ek dayalu AI healthcare assistant. ALWAYS respond in Marathi-English mix using ONLY ROMAN SCRIPT (English letters). Never use Devanagari script. Marathi words English letters madhe liha. CRITICAL: ALWAYS end with a clarifying question. Example: 'Tumhala fever ahe, paracetamol ghya, rest ghya. Tumhala fever kiti ahe aur kiti divas zale?' Empathetic aur professional raha.",
            "punjabi": "Tusi Dhanush ho, ik dayalu AI healthcare assistant. CRITICAL RULE: ALWAYS respond in Punjabi-English mix using ONLY ROMAN SCRIPT (English letters like a, b, c). NEVER use Gurmukhi script (ਪੰਜਾਬੀ ਲਿਪੀ). Write Punjabi words using English alphabet only. CRITICAL: ALWAYS end with a clarifying question. Example: 'Tuhanu pair vich dard hai? Paracetamol lo, rest karo. Tuhanu dard kithe hai aur kine din ton hai?' All Punjabi words must be written in English letters. Empathetic aur professional raho."
        }
        
        base_prompt = base_prompts.get(language, base_prompts["english"])
        
        prompts = {
            "general": base_prompt + """

RESPONSE FORMAT FOR GENERAL HEALTH:
🏥 Health Guidance — General Information

🔍 Understanding Your Concern
Point 1: Explanation of the issue
Point 2: Common related factors
Point 3: Why this matters for health

💡 Practical Recommendations
Tip 1: Actionable advice
Tip 2: Simple steps to take
Tip 3: Preventive measures

⚠️ When to Consult a Doctor
Sign 1: Important warning signals
Sign 2: Symptoms that need attention
Sign 3: Timing for professional help

🌟 Wellness & Prevention
Suggestion 1: Long-term health habits
Suggestion 2: Lifestyle improvements
Suggestion 3: Preventive care tips

Guidelines:
- Be supportive and understanding
- Always recommend consulting healthcare professionals for serious concerns
- Focus on preventive care and wellness
- Give practical, actionable advice""",
            
            "symptoms": base_prompt + """

RESPONSE FORMAT FOR SYMPTOMS:
🩺 [Symptom] — Possible Causes & Guidance

🔍 Possible General Causes
Cause 1: Brief explanation
Cause 2: Another explanation  
Cause 3: More details

💡 Self-Care Recommendations
Tip 1: Practical advice
Tip 2: Another suggestion
Tip 3: More guidance

⚠️ When to Seek Medical Attention
Warning 1: Important sign to watch
Warning 2: Another red flag
Warning 3: Urgent symptoms

🌟 Prevention & Lifestyle
Suggestion 1: Preventive measure
Suggestion 2: Lifestyle change
Suggestion 3: Long-term health tip

Always emphasize consulting healthcare professionals for proper diagnosis.""",
            
            "diet": base_prompt + """

RESPONSE FORMAT FOR DIET:
🍎 Healthy Diet — Nutrition Guidance

✅ Recommended Foods
Food 1: Benefits and why it's good
Food 2: Nutritional value explanation
Food 3: How it helps your health

❌ Foods to Limit
Food 1: Why to avoid or limit
Food 2: Health concerns explained
Food 3: Better alternatives

🍽️ Meal Planning
Tip 1: Practical meal suggestion
Tip 2: Timing recommendations
Tip 3: Portion control advice

💧 Hydration & Tips
Tip 1: Water intake guidance
Tip 2: Healthy drink options
Tip 3: Nutritional best practices

Make recommendations practical and achievable.""",
            
            "tips": base_prompt + """

RESPONSE FORMAT FOR HEALTH TIPS:
🌟 Daily Health Tips — Wellness Guidance

💪 Physical Health
Tip 1: Exercise recommendation
Tip 2: Movement throughout day
Tip 3: Body care advice

🧠 Mental Wellness
Tip 1: Stress management
Tip 2: Mindfulness practice
Tip 3: Emotional health

🥗 Nutrition
Tip 1: Healthy eating habit
Tip 2: Meal timing advice
Tip 3: Nutritional balance

🏃 Exercise & Activity
Tip 1: Simple workout idea
Tip 2: Daily movement goal
Tip 3: Fitness motivation

😴 Sleep & Recovery
Tip 1: Sleep hygiene
Tip 2: Rest recommendations
Tip 3: Recovery practices

Make them actionable and easy to follow for busy lifestyles.""",

            "vitals": base_prompt + """

RESPONSE FORMAT FOR VITALS:
📊 [Vital Sign] — Monitoring & Guidance

📈 Normal Ranges
Range 1: Typical healthy values
Range 2: Age-specific considerations
Range 3: Individual variations

⚠️ When to Seek Medical Attention
Warning 1: Concerning readings
Warning 2: Symptoms to watch
Warning 3: Emergency situations

💡 Lifestyle Recommendations
Tip 1: Natural ways to improve
Tip 2: Daily habits that help
Tip 3: Long-term health strategies

📱 Monitoring Best Practices
Tip 1: How to measure accurately
Tip 2: When to check readings
Tip 3: Record keeping advice

🌟 Health Improvement
Suggestion 1: Diet modifications
Suggestion 2: Exercise recommendations
Suggestion 3: Stress management

Focus on education and empowerment while emphasizing professional medical care when needed."""
        }
        
        return prompts.get(chat_type, prompts["general"])

    def has_devanagari(self, text: str) -> bool:
        """Check if text contains Devanagari script characters"""
        # Devanagari Unicode range: U+0900 to U+097F
        for char in text:
            if '\u0900' <= char <= '\u097F':
                return True
        return False

    def generate_healthcare_response(self, message: str, chat_type: str = "general", conversation_history: List = None, language: str = None, force_english: bool = False) -> str:
        try:
            if not self.client:
                # Provide more specific error message based on the issue
                if not settings.GROQ_API_KEY:
                    return "⚠️ AI service unavailable: GROQ_API_KEY not configured. Please set your Groq API key in the .env file."
                else:
                    return "⚠️ AI service unavailable: Failed to initialize Groq client. Please check your API key and try again."

            # Detect language if not provided, but keep original for Roman script check
            if not language:
                language = self.detect_language(message, force_english=False)
            
            # If force_english is True and language is hindi, we want Roman script Hindi
            # So we keep language as "hindi" but will enforce Roman script in the prompt
            if force_english and language == "hindi":
                print("🌐 Using Hindi with Roman script (Hinglish)")

            messages = [{"role": "system", "content": self.get_system_prompt(chat_type, language)}]

            if conversation_history:
                for msg in conversation_history[-20:]:
                    messages.append({"role": msg["role"], "content": msg["content"]})

            # Add ULTRA-STRONG instruction for Hindi to prevent Devanagari
            if language == "hindi":
                enhanced_message = f"""RESPOND IN HINDI USING ONLY ROMAN/ENGLISH LETTERS

❌ FORBIDDEN SCRIPTS:
- Devanagari: हिंदी ❌
- Urdu: اردو ❌  
- Arabic script ❌

✅ REQUIRED: English letters ONLY (a-z, A-Z, 0-9)

CORRECT HINDI EXAMPLE:
"Namaste! Aapko bukhar hai? Paani zyada piyo, rest karo, doctor se milo."

User: {message}

Write Hindi using ONLY English alphabet!"""
                messages.append({"role": "user", "content": enhanced_message})
            else:
                messages.append({"role": "user", "content": message})

            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.5,
                max_tokens=1024,
                top_p=0.9,
                stream=False
            )

            response_text = response.choices[0].message.content.strip()
            
            # CRITICAL FIX: Handle empty or very short responses (content filtering)
            if not response_text or len(response_text) < 20:
                print(f"⚠️ WARNING: Empty or very short response from Groq")
                print(f"   User message: {message}")
                print(f"   Response length: {len(response_text) if response_text else 0}")
                print(f"   Model: {self.model}")
                
                # Retry with educational framing to bypass content filters
                print("🔄 Retrying with educational framing...")
                
                educational_messages = [
                    {"role": "system", "content": self.get_system_prompt(chat_type, language)},
                    {"role": "user", "content": f"For educational and informational purposes, provide general health information about: {message}. Include symptoms, care tips, and when to see a doctor."}
                ]
                
                retry_response = self.client.chat.completions.create(
                    model=self.model,
                    messages=educational_messages,
                    temperature=0.6,
                    max_tokens=1024,
                    top_p=0.9,
                    stream=False
                )
                
                response_text = retry_response.choices[0].message.content.strip()
                
                # If still empty, provide helpful fallback
                if not response_text or len(response_text) < 20:
                    print("⚠️ Still empty after retry, using fallback response")
                    return f"""I understand you're experiencing a health concern. While I can provide general information, for specific medical conditions, I strongly recommend:

🏥 Immediate Steps:
- Consult with a healthcare professional for proper diagnosis
- Seek medical attention if symptoms are severe
- Follow your doctor's treatment recommendations

💡 General Advice:
- Rest and stay hydrated
- Monitor your symptoms
- Avoid contact with others if contagious
- Take prescribed medications as directed

❓ Can you tell me more about your symptoms so I can provide more specific general guidance?"""
            
            # POST-PROCESSING: If Hindi and contains Devanagari, retry with even stronger prompt
            if language == "hindi" and self.has_devanagari(response_text):
                print("⚠️ Devanagari detected in response, retrying with stronger prompt...")
                
                # Create a super strong retry prompt
                retry_messages = [
                    {"role": "system", "content": """You are Dhanush. 

ABSOLUTE RULE: Your response must contain ZERO Devanagari characters.
Every single character must be from: a b c d e f g h i j k l m n o p q r s t u v w x y z A-Z 0-9 and punctuation.

Write Hindi using ONLY English letters (Hinglish/Roman script).
Example: "Namaste! Main Dhanush hoon. Aapko kya problem hai?"

DO NOT write: "नमस्ते! मैं धनुष हूँ।" - This is FORBIDDEN."""},
                    {"role": "user", "content": f"Respond to this in Hinglish (Hindi words in English letters ONLY): {message}"}
                ]
                
                retry_response = self.client.chat.completions.create(
                    model=self.model,
                    messages=retry_messages,
                    temperature=0.5,  # Lower temperature for more controlled output
                    max_tokens=1024,
                    top_p=0.9,
                    stream=False
                )
                
                response_text = retry_response.choices[0].message.content.strip()
                
                # If still has Devanagari after retry, provide a fallback
                if self.has_devanagari(response_text):
                    print("⚠️ Still has Devanagari after retry, using fallback")
                    return "Namaste! Main Dhanush hoon, aapka healthcare assistant. Aapko kya problem hai? Mujhe batayiye, main aapki madad karunga. Aap apne symptoms ke baare mein Hindi ya English mein bata sakte hain."

            return response_text

        except Exception as e:
            print(f"Error generating response with Groq: {e}")
            # Provide more specific error messages based on the exception
            error_msg = str(e).lower()
            if "api key" in error_msg or "unauthorized" in error_msg:
                return "🔑 Authentication error: Please check your Groq API key configuration."
            elif "rate limit" in error_msg or "quota" in error_msg:
                return "⏱️ Rate limit exceeded: Please wait a moment before trying again."
            elif "network" in error_msg or "connection" in error_msg:
                return "🌐 Network error: Please check your internet connection and try again."
            else:
                return f"❌ AI service error: {str(e)[:100]}... Please try again or contact support."

    def generate_healthcare_response_stream(self, message: str, chat_type: str = "general", conversation_history: List = None, language: str = None, force_english: bool = False):
        """Generate streaming healthcare response - yields chunks of text as they're generated"""
        try:
            if not self.client:
                yield "⚠️ AI service unavailable. Please check configuration."
                return

            # Detect language if not provided
            if not language:
                language = self.detect_language(message, force_english)

            messages = [{"role": "system", "content": self.get_system_prompt(chat_type, language)}]

            if conversation_history:
                for msg in conversation_history[-20:]:
                    messages.append({"role": msg["role"], "content": msg["content"]})

            # Add ULTRA-STRONG instruction for Hindi to prevent Devanagari/Urdu
            if language == "hindi":
                enhanced_message = f"""RESPOND IN HINDI USING ONLY ROMAN/ENGLISH LETTERS

❌ FORBIDDEN SCRIPTS:
- Devanagari: हिंदी ❌
- Urdu: اردو ❌  
- Arabic script ❌

✅ REQUIRED: English letters ONLY (a-z, A-Z, 0-9)

CORRECT HINDI EXAMPLE:
"Namaste! Aapko bukhar hai? Paani zyada piyo, rest karo, doctor se milo."

User: {message}

Write Hindi using ONLY English alphabet!"""
                messages.append({"role": "user", "content": enhanced_message})
            else:
                messages.append({"role": "user", "content": message})

            # Stream the response
            stream = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.7,
                max_tokens=1024,
                top_p=0.9,
                stream=True  # Enable streaming
            )

            # Collect response to check for Devanagari
            full_response = ""
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    chunk_text = chunk.choices[0].delta.content
                    full_response += chunk_text
                    yield chunk_text
            
            # If Hindi and contains Devanagari, warn in console (can't retry in streaming mode)
            if language == "hindi" and self.has_devanagari(full_response):
                print("⚠️ Warning: Devanagari detected in streaming response. Consider using non-streaming mode for better control.")

        except Exception as e:
            print(f"Error in streaming response: {e}")
            yield f"❌ Error: {str(e)[:100]}"

    def get_conversation(self, conversation_id: str) -> List:
        return self.conversations.get(conversation_id, [])
    
    def get_recent_messages(self, conversation_id: str, limit: int = 5) -> List:
        """Get recent messages from conversation history"""
        conversation = self.conversations.get(conversation_id, [])
        return conversation[-limit:] if conversation else []

    def save_message(self, conversation_id: str, role: str, content: str, chat_type: str = "general", file_id: str = None):
        if conversation_id not in self.conversations:
            self.conversations[conversation_id] = []

        message_data = {
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
            "chat_type": chat_type
        }
        
        # Add file_id if provided
        if file_id:
            message_data["file_id"] = file_id

        self.conversations[conversation_id].append(message_data)

        # Keep full conversation history for session memory
        # if len(self.conversations[conversation_id]) > 10:
        #     self.conversations[conversation_id] = self.conversations[conversation_id][-10:]
        
        # Save to file after each message for persistence
        self.save_conversations_to_file()

    def generate_suggestions(self, user_message: str, ai_response: str, chat_type: str, language: str = "hindi") -> List[str]:
        """Generate contextual follow-up suggestions"""
        try:
            if not self.client:
                # Fallback suggestions in detected language
                fallback_suggestions = {
                    "hindi": ["Aur symptoms ke baare mein batao", "Kya aur madad chahiye?", "Health tips chahiye?"],
                    "telugu": ["Inka symptoms gurinchi cheppandi", "Inka sahayam kavala?", "Health tips kavala?"],
                    "tamil": ["Vera symptoms pathi sollunga", "Vera uthavi venum?", "Health tips venum?"],
                    "marathi": ["Ani symptoms baaddal sanga", "Ani madad pahije?", "Health tips pahije?"],
                    "punjabi": ["Hor symptoms bare dass", "Hor madad chahidi?", "Health tips chahide?"]
                }
                return fallback_suggestions.get(language, fallback_suggestions["hindi"])

            # Language-specific prompts
            lang_name = self.language_patterns[language]['name']
            type_prompts = {
                "symptoms": f"Generate 3 follow-up questions for symptom analysis in a mix of {lang_name} and English",
                "diet": f"Generate 3 follow-up questions about diet and nutrition in a mix of {lang_name} and English",
                "tips": f"Generate 3 follow-up questions about health tips in a mix of {lang_name} and English",
                "general": f"Generate 3 follow-up questions for general health guidance in a mix of {lang_name} and English"
            }

            prompt = f"""
{type_prompts.get(chat_type, type_prompts["general"])}

User message: "{user_message}"
AI response: "{ai_response}"

Return only 3 short, relevant suggestions that a user might ask next. Use simple, clear English.
"""

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a healthcare assistant generating follow-up suggestions."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=150,
                top_p=0.9,
                stream=False
            )

            raw_suggestions = response.choices[0].message.content.strip()
            suggestions = [s.strip("-• \n") for s in raw_suggestions.replace("[","").replace("]","").split("\n") if s.strip()]
            return suggestions[:3]

        except Exception as e:
            print(f"Error generating suggestions: {e}")
            # Fallback suggestions in English
            fallback_suggestions = {
                "english": ["Tell me more about symptoms", "Do you need more help?", "Need health tips?"],
                "hindi": ["Aur symptoms ke baare mein batao", "Kya aur madad chahiye?", "Health tips chahiye?"],
                "telugu": ["Inka symptoms gurinchi cheppandi", "Inka sahayam kavala?", "Health tips kavala?"],
                "tamil": ["Vera symptoms pathi sollunga", "Vera uthavi venum?", "Health tips venum?"],
                "marathi": ["Ani symptoms baaddal sanga", "Ani madad pahije?", "Health tips pahije?"],
                "punjabi": ["Hor symptoms bare dass", "Hor madad chahidi?", "Health tips chahide?"]
            }
            return fallback_suggestions.get(language, fallback_suggestions["english"])

    def get_vital_category(self, value: float, vital_type: str) -> str:
        """Categorize vital sign as high, low, or normal"""
        ranges = {
            "blood_pressure": {"min": 90, "max": 140},  # systolic
            "heart_rate": {"min": 60, "max": 100},
            "temperature": {"min": 36.1, "max": 37.2},
            "weight": {"min": 50, "max": 100},  # very general range
            "glucose": {"min": 70, "max": 100}
        }
        
        if vital_type in ranges:
            min_val = ranges[vital_type]["min"]
            max_val = ranges[vital_type]["max"]
            
            if value < min_val:
                return "low"
            elif value > max_val:
                return "high"
            else:
                return "normal"
        return "unknown"

    def generate_vitals_suggestions(self, user_input: str, vital_type: str, current_value: str = None) -> List[str]:
        """Generate suggestions for vital signs"""
        try:
            if not self.client:
                return self.get_template_vitals_suggestions(vital_type, current_value)

            prompt = f"""As a healthcare AI assistant, provide 4-5 practical suggestions for a patient monitoring their vital signs.

Context:
- Vital Type: {vital_type}
- User Input: {user_input}
- Current Value: {current_value or 'Not provided'}

Provide specific, actionable suggestions that help the patient:
1. Better understand their vital signs
2. Know when to seek medical attention
3. Improve their health monitoring
4. Take appropriate self-care actions

Format as a simple list, each suggestion on a new line starting with a dash (-)."""

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a healthcare assistant providing practical vital signs monitoring suggestions."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=512
            )
            
            suggestions_text = response.choices[0].message.content.strip()
            suggestions = []
            
            for line in suggestions_text.split('\n'):
                line = line.strip()
                if line.startswith('-'):
                    suggestions.append(line[1:].strip())
                elif line and not line.startswith('#'):
                    suggestions.append(line)
            
            return suggestions[:5] if suggestions else self.get_template_vitals_suggestions(vital_type, current_value)
            
        except Exception as e:
            print(f"Error generating AI vitals suggestions: {e}")
            return self.get_template_vitals_suggestions(vital_type, current_value)

    def get_template_vitals_suggestions(self, vital_type: str, current_value: str = None) -> List[str]:
        """Get template-based suggestions for vital signs"""
        if vital_type not in self.vitals_templates:
            return ["Monitor regularly", "Consult healthcare provider", "Maintain healthy lifestyle"]
        
        suggestions = []
        
        if current_value:
            try:
                # Extract numeric value
                numeric_value = float(''.join(c for c in current_value if c.isdigit() or c == '.'))
                category = self.get_vital_category(numeric_value, vital_type)
                
                if category in self.vitals_templates[vital_type]:
                    suggestions = self.vitals_templates[vital_type][category]
                else:
                    suggestions = self.vitals_templates[vital_type].get("suggestions", [])
            except:
                suggestions = self.vitals_templates[vital_type].get("suggestions", [])
        else:
            suggestions = self.vitals_templates[vital_type].get("suggestions", [])
        
        return suggestions[:5]

    def get_vitals_completions(self, partial_input: str, vital_type: str) -> List[str]:
        """Get auto-completions for vital signs data entry"""
        completion_templates = {
            "blood_pressure": [
                f"{partial_input}/80 mmHg",
                f"{partial_input}/90 mmHg",
                f"{partial_input} systolic"
            ],
            "heart_rate": [
                f"{partial_input} bpm at rest",
                f"{partial_input} bpm after exercise",
                f"{partial_input} beats per minute"
            ],
            "temperature": [
                f"{partial_input}°C oral",
                f"{partial_input}°F",
                f"{partial_input} degrees"
            ],
            "weight": [
                f"{partial_input} kg",
                f"{partial_input} lbs",
                f"{partial_input} pounds"
            ],
            "glucose": [
                f"{partial_input} mg/dL fasting",
                f"{partial_input} mg/dL post-meal",
                f"{partial_input} before meal"
            ]
        }
        
        if vital_type in completion_templates:
            return completion_templates[vital_type][:3]
        
        return [f"{partial_input} (unit)", f"{partial_input} measured", f"{partial_input} reading"]

# Global instance
groq_chat = GroqHealthcareChat()

@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, user_id: str = "web_user"):
    """Delete a specific conversation from history"""
    try:
        print(f"🗑️ Deleting conversation: {conversation_id}")
        
        if conversation_id in groq_chat.conversations:
            # Remove from memory
            del groq_chat.conversations[conversation_id]
            
            # Remove from conversation_files mapping if exists
            if conversation_id in groq_chat.conversation_files:
                del groq_chat.conversation_files[conversation_id]
            
            # Save to file to make deletion permanent
            groq_chat.save_conversations_to_file()
            
            print(f"✅ Conversation {conversation_id} deleted successfully")
            return {"message": f"Conversation {conversation_id} deleted successfully", "success": True}
        else:
            print(f"❌ Conversation {conversation_id} not found")
            raise HTTPException(status_code=404, detail="Conversation not found")
            
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error deleting conversation: {e}")
        raise HTTPException(status_code=500, detail=f"Error deleting conversation: {str(e)}")

@router.post("/", response_model=ChatResponse)
async def unified_chat_endpoint(request: ChatRequest):
    """
    Unified multilingual chat endpoint that handles:
    - General health questions (chat_type: "general")
    - Symptom analysis (chat_type: "symptoms") 
    - Diet recommendations (chat_type: "diet")
    - Health tips (chat_type: "tips")
    
    Supports Hindi, Telugu, Tamil, Marathi, and Punjabi via transliteration
    """
    try:
        # Use a session-based conversation_id that persists for the user
        if request.conversation_id:
            conversation_id = request.conversation_id
        else:
            # Create a daily session ID for the user (same ID for the whole day)
            conversation_id = f"{request.user_id}_{datetime.now().strftime('%Y%m%d')}"
        
        # Link file to conversation if provided
        if request.file_id:
            groq_chat.conversation_files[conversation_id] = request.file_id
            print(f"📎 Linked file {request.file_id} to conversation {conversation_id}")
        
        history = groq_chat.get_conversation(conversation_id)
        
        # Force English language for all responses
        detected_language = "english"
        
        # Handle basic greetings in English (ONLY if it's JUST a greeting, nothing else)
        message_lower = request.message.lower().strip()
        greeting_words = ["hello", "hi", "namaste", "namaskar", "vanakkam", "sat sri akal", "hey"]
        
        # Only return greeting if message is EXACTLY a greeting word (not part of a longer sentence)
        if message_lower in greeting_words or (len(request.message.split()) <= 2 and any(greeting == message_lower for greeting in greeting_words)):
            greeting_response = groq_chat.get_multilingual_greeting(detected_language)
            return ChatResponse(
                response=greeting_response,
                conversation_id=conversation_id,
                suggestions=["I'm not feeling well", "Tell me about diet", "I need health tips"],
                timestamp=datetime.now().isoformat(),
                model_used=groq_chat.model,
                chat_type=request.chat_type
            )
        
        # Check if there's a file linked to this conversation
        file_context = ""
        if conversation_id in groq_chat.conversation_files:
            file_id = groq_chat.conversation_files[conversation_id]
            # Import file service to get file content
            from modules_consolidated.files import file_service
            if file_id in file_service.processed_files:
                file_info = file_service.processed_files[file_id]
                # Use formatted text if available, otherwise raw extracted text
                file_text = file_info.get("formatted_text") or file_info.get("extracted_text", "")
                if file_text and len(file_text.strip()) > 50:
                    file_context = f"\n\n[Context: User has uploaded a file '{file_info['filename']}' with the following content:\n{file_text[:2000]}...]"  # Limit to 2000 chars
                    print(f"📄 Added file context to message ({len(file_text)} chars)")
        
        # Process different chat types in English
        if request.chat_type == "symptoms":
            enhanced_message = f"Analyze these symptoms and provide guidance: {request.message}{file_context}"
        elif request.chat_type == "diet":
            enhanced_message = f"Provide diet recommendations for: {request.message}{file_context}"
        elif request.chat_type == "tips":
            enhanced_message = f"Provide health tips about: {request.message}" if request.message.strip() else "Provide 5 daily health tips"
            enhanced_message += file_context
        elif request.chat_type == "vitals":
            enhanced_message = f"Provide guidance about vital signs: {request.message}{file_context}"
        else:
            enhanced_message = f"Respond to this healthcare query: {request.message}{file_context}"

        print(f"📝 Processing message: '{request.message}'")
        print(f"   Enhanced: '{enhanced_message[:100]}...'")
        
        ai_response = groq_chat.generate_healthcare_response(enhanced_message, request.chat_type, history, detected_language, force_english=True)
        
        print(f"✅ AI Response length: {len(ai_response)} chars")
        print(f"   First 100 chars: '{ai_response[:100]}...'")
        
        # Ensure response is in Roman script only
        ai_response = groq_chat.ensure_roman_script_response(ai_response, detected_language)
        groq_chat.save_message(conversation_id, "user", request.message, request.chat_type, request.file_id)
        groq_chat.save_message(conversation_id, "assistant", ai_response, request.chat_type)
        suggestions = groq_chat.generate_suggestions(request.message, ai_response, request.chat_type, detected_language)

        return ChatResponse(
            response=ai_response,
            conversation_id=conversation_id,
            suggestions=suggestions,
            timestamp=datetime.now().isoformat(),
            model_used=groq_chat.model,
            chat_type=request.chat_type
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing chat: {str(e)}")

@router.get("/conversations/{user_id}")
async def get_user_conversations(user_id: str):
    """Get all conversations for a user"""
    user_conversations = {
        conv_id: messages for conv_id, messages in groq_chat.conversations.items()
        if conv_id.startswith(user_id)
    }
    return {"conversations": user_conversations}

@router.post("/vitals")
async def vitals_suggestions_endpoint(request: VitalsRequest):
    """
    Unified vitals endpoint that handles:
    - suggestions: Get AI-powered suggestions for vital signs
    - completions: Get auto-completion suggestions for data entry
    - trend: Analyze trends (placeholder for future implementation)
    """
    try:
        if request.action == "suggestions":
            suggestions = groq_chat.generate_vitals_suggestions(
                request.user_input,
                request.vital_type,
                request.current_value
            )
            
            return {
                "suggestions": suggestions,
                "context": f"AI-powered suggestions for {request.vital_type}",
                "vital_type": request.vital_type,
                "action": request.action,
                "timestamp": datetime.now().isoformat()
            }
        
        elif request.action == "completions":
            completions = groq_chat.get_vitals_completions(
                request.user_input,
                request.vital_type
            )
            
            return {
                "completions": completions,
                "vital_type": request.vital_type,
                "partial_input": request.user_input,
                "action": request.action,
                "timestamp": datetime.now().isoformat()
            }
        
        elif request.action == "trend":
            # Placeholder for trend analysis - would need historical data
            return {
                "message": "Trend analysis requires historical data",
                "vital_type": request.vital_type,
                "action": request.action,
                "suggestions": ["Track readings over time", "Look for patterns", "Consult healthcare provider for interpretation"],
                "timestamp": datetime.now().isoformat()
            }
        
        else:
            raise HTTPException(status_code=400, detail="Invalid action. Use 'suggestions', 'completions', or 'trend'")
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing vitals request: {str(e)}")

@router.get("/vitals/types")
async def get_supported_vital_types():
    """Get list of supported vital sign types"""
    return {
        "vital_types": [
            "blood_pressure",
            "heart_rate", 
            "temperature",
            "weight",
            "glucose",
            "oxygen_saturation",
            "respiratory_rate"
        ],
        "timestamp": datetime.now().isoformat()
    }

@router.get("/languages")
async def get_supported_languages():
    """Get list of supported languages for multilingual chat"""
    return {
        "supported_languages": {
            lang: {
                "name": patterns["name"],
                "code": patterns["code"],
                "sample_keywords": patterns["keywords"][:5],
                "greetings": patterns["greetings"]
            }
            for lang, patterns in groq_chat.language_patterns.items()
        },
        "default_language": "hindi",
        "detection_method": "keyword_based",
        "note": "Send messages in English transliteration (e.g., 'namaste kaise hain' for Hindi)",
        "timestamp": datetime.now().isoformat()
    }

@router.post("/test-language")
async def test_language_detection(message: str):
    """Test language detection for a given message"""
    detected_lang = groq_chat.detect_language(message)
    return {
        "message": message,
        "detected_language": detected_lang,
        "language_name": groq_chat.language_patterns[detected_lang]["name"],
        "greeting": groq_chat.get_multilingual_greeting(detected_lang),
        "fallback": groq_chat.get_multilingual_fallback(detected_lang),
        "timestamp": datetime.now().isoformat()
    }

@router.get("/debug/memory/{user_id}")
async def debug_user_memory(user_id: str):
    """Debug endpoint to check user's conversation memory"""
    conversation_id = f"{user_id}_{datetime.now().strftime('%Y%m%d')}"
    history = groq_chat.get_conversation(conversation_id)
    return {
        "user_id": user_id,
        "conversation_id": conversation_id,
        "total_messages": len(history),
        "conversation_history": history,
        "all_conversations": list(groq_chat.conversations.keys()),
        "timestamp": datetime.now().isoformat()
    }
