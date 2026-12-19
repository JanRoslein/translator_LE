"""
Text Chunking Service for Translation.

Provides intelligent text chunking that:
- Splits text into manageable chunks (~2048 tokens)
- Respects sentence boundaries (never cuts in the middle)
- Approximates token count using word-to-token ratio
- Maintains chunk order for reassembly
"""

import logging
import re
from typing import List, Tuple

logger = logging.getLogger(__name__)


class TextChunker:
    """
    Service for intelligently chunking text for translation.
    
    Uses sentence boundary detection to avoid cutting sentences,
    and approximates token count using a word-to-token ratio.
    """
    
    # Default settings
    DEFAULT_TOKEN_LIMIT = 2048
    DEFAULT_WORDS_PER_TOKEN = 0.75
    
    # Sentence boundary regex pattern
    # Matches: . ! ? followed by space and capital letter, or end of string
    SENTENCE_PATTERN = re.compile(
        r'(?<=[.!?])\s+(?=[A-Z"])|(?<=[.!?])$',
        re.MULTILINE
    )
    
    def __init__(self, 
                 token_limit: int = None,
                 words_per_token: float = None):
        """
        Initialize the chunker with configurable parameters.
        
        Args:
            token_limit: Maximum tokens per chunk (default: 2048)
            words_per_token: Approximate words per token (default: 0.75)
        """
        self.token_limit = token_limit or self.DEFAULT_TOKEN_LIMIT
        self.words_per_token = words_per_token or self.DEFAULT_WORDS_PER_TOKEN
    
    def estimate_tokens(self, text: str) -> int:
        """
        Estimate token count for given text.
        
        Args:
            text: Input text
        
        Returns:
            int: Estimated number of tokens

        Conservative: max of a word-based estimate and a character-based
        (~4 chars/token) estimate. `words_per_token` alone underestimates
        badly on inflected languages (e.g. Czech ~3 tokens/word) and long
        words. Empty -> 0.
        """
        if not text or not text.strip():
            return 0
        words = len(text.split())
        word_est = int(words * self.words_per_token)
        char_est = len(text) // 4  # ~4 chars per token heuristic
        return max(1, word_est, char_est)
    
    def split_sentences(self, text: str) -> List[str]:
        """
        Split text into sentences while preserving sentence boundaries.
        
        Args:
            text: Input text to split
        
        Returns:
            List[str]: List of sentences
        """
        # Use regex to split at sentence boundaries
        sentences = self.SENTENCE_PATTERN.split(text)
        
        # Clean up and filter empty sentences
        sentences = [s.strip() for s in sentences if s.strip()]
        
        return sentences
    
    def chunk_text(self, text: str) -> List[Tuple[int, str]]:
        """
        Split text into chunks that fit within token limit.
        
        Respects sentence boundaries - never cuts a sentence in half.
        Returns chunks with their original index for proper reassembly.
        
        Args:
            text: Input text to chunk
        
        Returns:
            List[Tuple[int, str]]: List of (chunk_index, chunk_text) tuples
        """
        if not text or not text.strip():
            logger.warning("Empty text provided to chunker")
            return []
        
        # Estimate total tokens
        total_tokens = self.estimate_tokens(text)
        if total_tokens <= self.token_limit:
            logger.debug(f"Text fits in single chunk ({total_tokens} tokens)")
            return [(0, text.strip())]
        
        # Split into sentences
        sentences = self.split_sentences(text)
        logger.info(f"Split text into {len(sentences)} sentences")
        
        chunks = []
        current_chunk = []
        current_tokens = 0
        chunk_index = 0
        
        for sentence in sentences:
            sentence_tokens = self.estimate_tokens(sentence)
            
            # Check if adding this sentence would exceed limit
            if current_tokens + sentence_tokens > self.token_limit and current_chunk:
                # Save current chunk and start new one
                chunk_text = ' '.join(current_chunk)
                chunks.append((chunk_index, chunk_text))
                logger.debug(f"Created chunk {chunk_index} with {current_tokens} tokens")
                
                # Start new chunk
                chunk_index += 1
                current_chunk = [sentence]
                current_tokens = sentence_tokens
            else:
                # Add sentence to current chunk
                current_chunk.append(sentence)
                current_tokens += sentence_tokens
        
        # Add final chunk if not empty
        if current_chunk:
            chunk_text = ' '.join(current_chunk)
            chunks.append((chunk_index, chunk_text))
            logger.debug(f"Created final chunk {chunk_index} with {current_tokens} tokens")
        
        logger.info(f"Created {len(chunks)} chunks from text")
        return chunks
    
    def chunk_with_overlap(self, 
                          text: str, 
                          overlap_ratio: float = 0.1) -> List[Tuple[int, str]]:
        """
        Chunk text with optional overlap for context preservation.
        
        Args:
            text: Input text to chunk
            overlap_ratio: Fraction of last chunk to include in next (default: 0.1)
        
        Returns:
            List[Tuple[int, str]]: List of (chunk_index, chunk_text) tuples
        """
        chunks = self.chunk_text(text)
        
        if len(chunks) <= 1:
            return chunks
        
        # Add overlap between chunks
        overlapping_chunks = []
        for i, (idx, chunk_text) in enumerate(chunks):
            if i > 0 and overlap_ratio > 0:
                # Get overlap from previous chunk
                prev_chunk = chunks[i - 1][1]
                prev_sentences = self.split_sentences(prev_chunk)
                
                # Calculate overlap size
                overlap_size = max(1, int(len(prev_sentences) * overlap_ratio))
                overlap_text = ' '.join(prev_sentences[-overlap_size:])
                
                # Prepend overlap to current chunk
                chunk_text = overlap_text + '\n\n' + chunk_text
            
            overlapping_chunks.append((idx, chunk_text))
        
        return overlapping_chunks


def smart_chunk(text: str, 
                token_limit: int = None,
                words_per_token: float = None) -> List[str]:
    """
    Convenience function to chunk text.
    
    Args:
        text: Input text to chunk
        token_limit: Maximum tokens per chunk
        words_per_token: Approximate words per token
    
    Returns:
        List[str]: List of chunked text strings
    """
    chunker = TextChunker(token_limit, words_per_token)
    chunks = chunker.chunk_text(text)
    return [chunk_text for _, chunk_text in chunks]