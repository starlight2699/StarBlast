import os
import json
import logging
import subprocess
from pathlib import Path
from openai import OpenAI
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv(Path(__file__).parent.parent / ".env")

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Constants
STRINGS_FILE = Path(__file__).parent.parent / "config" / "strings.json"
AUDIO_OUTPUT_DIR = Path("/var/lib/asterisk/sounds/starblast")
STATE_FILE = AUDIO_OUTPUT_DIR / "tts_state.json"
TTS_MODEL = "tts-1"
TTS_VOICE = "onyx"  # Deep authoritative voice

def ensure_directory():
    if not AUDIO_OUTPUT_DIR.exists():
        logger.info(f"Creating audio output directory at {AUDIO_OUTPUT_DIR}")
        # In a real environment, this might require sudo or proper permissions
        os.makedirs(AUDIO_OUTPUT_DIR, exist_ok=True)

def update_audio_files():
    ensure_directory()

    if not STRINGS_FILE.exists():
        logger.error(f"Strings file not found at {STRINGS_FILE}")
        return

    with open(STRINGS_FILE, "r") as f:
        strings_dict = json.load(f)

    state_dict = {}
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r") as f:
                state_dict = json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load state file: {e}")

    # Initialize OpenAI Client (expects OPENAI_API_KEY env var)
    try:
        client = OpenAI()
    except Exception as e:
        logger.error(f"Failed to initialize OpenAI client: {e}")
        return

    logger.info(f"Found {len(strings_dict)} strings to process.")

    for filename_base, text in strings_dict.items():
        # Asterisk typically prefers specific formats. We'll generate mp3 and convert to alaw/ulaw or wav if needed.
        # But for Asterisk 13+, mp3 or wav (16-bit 8000Hz) is usually fine, or pure .ulaw.
        # Here we will download as mp3, and in a real deployment, we'd use sox to convert to .ul.
        # OpenAI TTS supports mp3, opus, aac, flac, wav, pcm
        mp3_path = AUDIO_OUTPUT_DIR / f"{filename_base}.mp3"
        ulaw_path = AUDIO_OUTPUT_DIR / f"{filename_base}.ulaw"
        
        # Backward compatibility: Rename existing .ul files to .ulaw
        old_ul_path = AUDIO_OUTPUT_DIR / f"{filename_base}.ul"
        if old_ul_path.exists() and not ulaw_path.exists():
            try:
                os.rename(old_ul_path, ulaw_path)
            except Exception as e:
                logger.warning(f"Could not rename {old_ul_path} to {ulaw_path}: {e}")
                
        # Skip if the .ulaw file already exists and text hasn't changed
        if ulaw_path.exists() and state_dict.get(filename_base) == text:
            logger.debug(f"Skipping {filename_base}, already exists and text is unchanged.")
            continue

        logger.info(f"Generating audio for {filename_base}: '{text}'")
        try:
            wav_path = AUDIO_OUTPUT_DIR / f"{filename_base}.wav"
            with client.audio.speech.with_streaming_response.create(
                model=TTS_MODEL,
                voice=TTS_VOICE,
                input=text,
                response_format="wav" # WAV is easier to process for Asterisk
            ) as response:
                response.stream_to_file(wav_path)
            
            # OpenAI sometimes sends a slightly malformed WAV header for its TTS streams.
            # Using -t wav tells sox to ignore length warnings if possible.
            logger.info(f"Converting {filename_base}.wav to .ulaw")
            subprocess.run(["sox", "-V1", "-t", "wav", str(wav_path), "-r", "8000", "-c", "1", "-t", "ul", str(ulaw_path)], check=True)
            
            # Remove intermediate wav
            if wav_path.exists() and ulaw_path.exists():
                os.remove(wav_path)
                
            logger.info(f"Successfully created {ulaw_path}")
            state_dict[filename_base] = text
        except Exception as e:
            logger.error(f"Failed to generate audio for {filename_base}: {e}")

    # Save updated state to file
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(state_dict, f, indent=4)
    except Exception as e:
        logger.error(f"Failed to save state file: {e}")

if __name__ == "__main__":
    logger.info("Starting StarBlast TTS Updater...")
    update_audio_files()
    logger.info("Update complete.")
