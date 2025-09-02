"""Script to extract text from DOCX files and format for transcript processing."""

import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

try:
    from docx import Document
except ImportError:
    print("python-docx is required. Install it with: pip install python-docx")
    sys.exit(1)


# Mapping from filename to transcript ID
TRANSCRIPT_ID_MAP = {
    "MAGA Republicans.docx": "FG1_MAGA",
    "Liberals.docx": "FG2_Liberals", 
    "Liberal Moms.docx": "FG3_LiberalMoms",
    "Conservative Moms.docx": "FG4_ConservativeMoms"
}

# Speaker normalization mapping
SPEAKER_NORMALIZATION = {
    "Participant A": "PARTICIPANT_A",
    "Participant B": "PARTICIPANT_B", 
    "Participant C": "PARTICIPANT_C",
    "Participant D": "PARTICIPANT_D",
    "Participant E": "PARTICIPANT_E",
    "Parent A": "PARENT_A",
    "Parent B": "PARENT_B",
    "Parent C": "PARENT_C", 
    "Mom A": "MOM_A",
    "Mom B": "MOM_B",
    "Mom C": "MOM_C",
    "Mom D": "MOM_D",
    "Moderator": "MODERATOR",
    "Facilitator": "FACILITATOR"
}


def normalize_speaker(speaker: str) -> str:
    """Normalize speaker name."""
    speaker = speaker.strip()
    
    # Try direct mapping first
    if speaker in SPEAKER_NORMALIZATION:
        return SPEAKER_NORMALIZATION[speaker]
    
    # Try case-insensitive mapping
    for orig, normalized in SPEAKER_NORMALIZATION.items():
        if speaker.lower() == orig.lower():
            return normalized
    
    # Fallback: uppercase and replace spaces with underscores
    return speaker.upper().replace(' ', '_')


def extract_text_from_docx(docx_path: str) -> List[str]:
    """Extract text paragraphs from DOCX file."""
    try:
        doc = Document(docx_path)
        paragraphs = []
        
        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if text:  # Skip empty paragraphs
                paragraphs.append(text)
        
        return paragraphs
        
    except Exception as e:
        print(f"Error reading {docx_path}: {str(e)}")
        return []


def parse_transcript_line(line: str) -> Tuple[str, str, str]:
    """
    Parse a transcript line to extract timestamp, speaker, and text.
    
    Returns (timestamp, speaker, text)
    """
    line = line.strip()
    if not line:
        return "", "", ""
    
    # Pattern 1: [HH:MM:SS] Speaker: Text
    pattern1 = r'^\[(\d{1,2}:\d{2}:\d{2})\]\s*([^:]+):\s*(.+)$'
    match = re.match(pattern1, line)
    if match:
        timestamp, speaker, text = match.groups()
        return timestamp.strip(), normalize_speaker(speaker.strip()), text.strip()
    
    # Pattern 2: Speaker: Text (no timestamp)
    pattern2 = r'^([^:]+):\s*(.+)$'
    match = re.match(pattern2, line)
    if match:
        speaker, text = match.groups()
        return "", normalize_speaker(speaker.strip()), text.strip()
    
    # Pattern 3: Timestamp only [HH:MM:SS] (continuation marker)
    pattern3 = r'^\[(\d{1,2}:\d{2}:\d{2})\]\s*(.+)$'
    match = re.match(pattern3, line)
    if match:
        timestamp, text = match.groups()
        return timestamp.strip(), "", text.strip()
    
    # No pattern matched - treat as continuation text
    return "", "", line


def process_docx_to_transcript(
    docx_path: str, 
    output_path: str,
    transcript_id: str = None
) -> None:
    """Process a DOCX file and convert it to transcript format."""
    print(f"Processing: {docx_path}")
    
    # Extract text from DOCX
    paragraphs = extract_text_from_docx(docx_path)
    if not paragraphs:
        print(f"No text extracted from {docx_path}")
        return
    
    print(f"Extracted {len(paragraphs)} paragraphs")
    
    # Process paragraphs into transcript format
    transcript_lines = []
    current_speaker = ""
    current_timestamp = ""
    
    for paragraph in paragraphs:
        # Skip header/title lines or very short lines
        if len(paragraph) < 10 or paragraph.isupper():
            continue
        
        # Skip lines that look like metadata
        if any(skip_word in paragraph.lower() for skip_word in [
            'focus group', 'interview', 'transcript', 'date:', 'time:', 'location:'
        ]):
            continue
        
        timestamp, speaker, text = parse_transcript_line(paragraph)
        
        if speaker:  # New speaker
            current_speaker = speaker
            if timestamp:
                current_timestamp = timestamp
        elif text and current_speaker:  # Continuation text
            # Use current speaker and timestamp
            speaker = current_speaker
            timestamp = current_timestamp
        else:
            # Skip lines that don't fit pattern
            continue
        
        if text and speaker:
            # Format the line
            if timestamp:
                formatted_line = f"[{timestamp}] {speaker}: {text}"
            else:
                formatted_line = f"{speaker}: {text}"
            
            transcript_lines.append(formatted_line)
    
    # Write to output file
    if transcript_lines:
        with open(output_path, 'w', encoding='utf-8') as f:
            for line in transcript_lines:
                f.write(line + '\n')
        
        print(f"Created transcript: {output_path} ({len(transcript_lines)} lines)")
    else:
        print(f"No transcript lines generated from {docx_path}")


def main():
    """Main function to process all DOCX files."""
    # Get script directory
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    
    # Input and output directories
    input_dir = project_root / "TakeHomeJaziel"
    output_dir = project_root / "data" / "transcripts"
    
    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Process each DOCX file
    for docx_file in input_dir.glob("*.docx"):
        # Skip non-transcript files
        if docx_file.name not in TRANSCRIPT_ID_MAP:
            print(f"Skipping {docx_file.name} (not a transcript)")
            continue
        
        # Get transcript ID
        transcript_id = TRANSCRIPT_ID_MAP[docx_file.name]
        
        # Create output filename
        output_filename = f"{transcript_id}.txt"
        output_path = output_dir / output_filename
        
        # Process the file
        try:
            process_docx_to_transcript(
                docx_path=str(docx_file),
                output_path=str(output_path),
                transcript_id=transcript_id
            )
        except Exception as e:
            print(f"Error processing {docx_file.name}: {str(e)}")
    
    print("\nDone! Transcripts created in:", output_dir)


if __name__ == "__main__":
    main()