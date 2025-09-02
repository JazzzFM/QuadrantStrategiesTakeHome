"""Utilities for parsing focus group transcript files."""

import re
from typing import List, Tuple, Optional
from pathlib import Path

from app.domain.entities import Chunk
from app.domain.errors import ParseError


def extract_transcript_id(filename: str) -> str:
    """Extract transcript ID from filename (e.g., 'FG1_family_ev.txt' -> 'FG1')."""
    base_name = Path(filename).stem
    # Take the first part before underscore, or the whole name if no underscore
    parts = base_name.split('_')
    return parts[0] if parts else base_name


def parse_transcript_line(line: str) -> Tuple[Optional[str], Optional[str], str]:
    """
    Parse a transcript line to extract timestamp, speaker, and text.
    
    Expected formats:
    - "[00:12:31] PARENT_A: We felt safer with..."
    - "PARENT_B: I worry about long trips..." (no timestamp)
    
    Returns:
        Tuple of (timestamp, speaker, text)
    """
    line = line.strip()
    if not line:
        return None, None, ""
    
    # Pattern for [HH:MM:SS] SPEAKER: text
    pattern_with_timestamp = r'^\[(\d{2}:\d{2}:\d{2})\]\s*([^:]+):\s*(.+)$'
    match = re.match(pattern_with_timestamp, line)
    if match:
        timestamp, speaker, text = match.groups()
        return timestamp.strip(), normalize_speaker(speaker.strip()), text.strip()
    
    # Pattern for SPEAKER: text (no timestamp)
    pattern_no_timestamp = r'^([^:]+):\s*(.+)$'
    match = re.match(pattern_no_timestamp, line)
    if match:
        speaker, text = match.groups()
        return "", normalize_speaker(speaker.strip()), text.strip()
    
    # If no pattern matches, treat as continuation text
    return None, None, line


def normalize_speaker(speaker: str) -> str:
    """Normalize speaker names for consistency."""
    speaker = speaker.upper().strip()
    
    # Common normalization rules
    normalizations = {
        'PARENT A': 'PARENT_A',
        'PARENT B': 'PARENT_B', 
        'PARENT C': 'PARENT_C',
        'MOM A': 'MOM_A',
        'MOM B': 'MOM_B',
        'MOM C': 'MOM_C',
        'DAD A': 'DAD_A',
        'DAD B': 'DAD_B',
        'PARTICIPANT A': 'PARTICIPANT_A',
        'PARTICIPANT B': 'PARTICIPANT_B',
        'PARTICIPANT C': 'PARTICIPANT_C',
    }
    
    # If not in normalization map, replace spaces with underscores
    normalized = normalizations.get(speaker, speaker.replace(' ', '_'))
    return normalized


def parse_transcript_file(file_path: str) -> List[Tuple[str, str, str, str]]:
    """
    Parse a transcript file and return structured data.
    
    Returns:
        List of tuples: (transcript_id, timestamp, speaker, text)
    """
    try:
        transcript_id = extract_transcript_id(file_path)
        
        with open(file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        
        lines = content.split('\n')
        parsed_entries = []
        
        current_speaker = None
        current_timestamp = ""
        current_text_parts = []
        
        for line in lines:
            timestamp, speaker, text = parse_transcript_line(line)
            
            if speaker is not None:  # New speaker entry
                # Save previous entry if exists
                if current_speaker and current_text_parts:
                    full_text = ' '.join(current_text_parts).strip()
                    if full_text:
                        parsed_entries.append((
                            transcript_id,
                            current_timestamp,
                            current_speaker,
                            full_text
                        ))
                
                # Start new entry
                current_speaker = speaker
                current_timestamp = timestamp or ""
                current_text_parts = [text] if text else []
                
            elif text and current_speaker:  # Continuation text
                current_text_parts.append(text)
        
        # Don't forget the last entry
        if current_speaker and current_text_parts:
            full_text = ' '.join(current_text_parts).strip()
            if full_text:
                parsed_entries.append((
                    transcript_id,
                    current_timestamp,
                    current_speaker,
                    full_text
                ))
        
        return parsed_entries
        
    except Exception as e:
        raise ParseError(f"Failed to parse transcript file {file_path}: {str(e)}")


def create_chunk_from_parsed_entry(
    entry: Tuple[str, str, str, str],
    chunk_id: str
) -> Chunk:
    """Create a Chunk object from a parsed transcript entry."""
    transcript_id, timestamp, speaker, text = entry
    
    return Chunk(
        id=chunk_id,
        transcript_id=transcript_id,
        speaker=speaker,
        timestamp=timestamp,
        text=text
    )