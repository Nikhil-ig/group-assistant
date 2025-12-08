# src/services/advanced_moderation.py
import re
import string
from typing import List, Tuple, Optional, Dict, Any
import emoji
from collections import Counter
from datetime import datetime, timedelta
import json
import aiohttp
from src.config.settings import settings
from src.models.group import GroupConfig
import logging

logger = logging.getLogger("guardian_bot")

class AdvancedModerationEngine:
    """Advanced AI-powered moderation engine with multiple detection strategies"""
    
    def __init__(self):
        self.spam_patterns = [
            r'https?://[^\s]+',  # URLs
            r'@\w+',  # Mentions
            r'\b(?:free|gift|win|prize|cash|money|bitcoin|ethereum|dogecoin)\b',  # Financial scams
            r'\b(?:nude|porn|xxx|sex|adult|onlyfans)\b',  # NSFW content
            r'\b(?:follow|like|subscribe|join|click|download)\b',  # Promotion
            r'(.)\1{4,}',  # Character repetition (aaaaa)
            r'(\w+)\s+\1',  # Word repetition (hello hello)
            r'[a-zA-Z0-9]{30,}',  # Long alphanumeric strings
            r'\b\d{8,}\b',  # Long numbers
        ]
        self.min_text_quality_score = 0.3
        self.max_similarity_threshold = 0.85
        self._profanity_filter = None
        self._spam_classifier = None
        self._initialize_models()
    
    def _initialize_models(self):
        """Initialize ML models for moderation (placeholder for actual implementation)"""
        try:
            # In a real implementation, you would load actual ML models here
            # For now, we'll use simple heuristics
            logger.info("[bold blue]🤖 Initializing moderation models[/]", extra={"markup": True})
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Failed to initialize ML models[/]: {str(e)}", extra={"markup": True})
    
    async def analyze_message(self, text: str, config: GroupConfig, user_id: int, group_id: int) -> Dict[str, Any]:
        """Comprehensive message analysis with multiple detection strategies"""
        analysis = {
            'is_spam': False,
            'is_toxic': False,
            'is_nsfw': False,
            'is_promotion': False,
            'spam_score': 0.0,
            'toxicity_score': 0.0,
            'similarity_score': 0.0,
            'detected_patterns': [],
            'recommendations': [],
            'requires_human_review': False
        }
        
        try:
            # Skip analysis for empty text
            if not text or len(text.strip()) < 2:
                return analysis
            
            # 1. Basic text cleaning and normalization
            cleaned_text = self._clean_text(text)
            normalized_text = self._normalize_text(cleaned_text)
            
            # 2. Pattern-based detection
            pattern_results = self._detect_patterns(normalized_text, config)
            analysis.update(pattern_results)
            
            # 3. Text quality analysis
            quality_score = self._analyze_text_quality(normalized_text)
            if quality_score < self.min_text_quality_score:
                analysis['is_spam'] = True
                analysis['spam_score'] = max(analysis['spam_score'], 0.9)
                analysis['recommendations'].append("Low text quality detected")
            
            # 4. Similarity analysis (check against recent messages)
            similarity_score = await self._analyze_similarity(normalized_text, user_id, group_id)
            analysis['similarity_score'] = similarity_score
            if similarity_score > self.max_similarity_threshold:
                analysis['is_spam'] = True
                analysis['spam_score'] = max(analysis['spam_score'], 0.85)
                analysis['recommendations'].append("High similarity to recent messages")
            
            # 5. Contextual analysis
            if config.anti_spam.enabled:
                analysis['spam_score'] = max(analysis['spam_score'], 0.5)
            
            # 6. Final decision
            if analysis['spam_score'] > 0.7:
                analysis['is_spam'] = True
                analysis['recommendations'].append("Auto-delete due to high spam score")
            
            if analysis['toxicity_score'] > 0.6:
                analysis['is_toxic'] = True
                analysis['recommendations'].append("Consider warning user")
            
            # 7. Determine if human review is needed
            analysis['requires_human_review'] = (
                0.4 < analysis['spam_score'] < 0.7 or
                0.3 < analysis['toxicity_score'] < 0.6 or
                len(analysis['detected_patterns']) > 2
            )
            
            logger.debug(f"[bold blue]🔍 Moderation analysis[/]: {json.dumps(analysis, indent=2)}", extra={"markup": True})
            
        except Exception as e:
            logger.error(
                f"[bold red]❌ Error in message analysis[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
        
        return analysis
    
    def _clean_text(self, text: str) -> str:
        """Clean text by removing special characters and normalizing whitespace"""
        # Remove URLs, mentions, and special characters
        text = re.sub(r'https?://\S+|www\.\S+', '', text)
        text = re.sub(r'@\w+', '', text)
        text = re.sub(r'[^\w\s.,!?;:()\'"\-]', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text for analysis"""
        # Convert to lowercase
        text = text.lower()
        # Remove punctuation
        text = text.translate(str.maketrans('', '', string.punctuation))
        # Remove extra whitespace
        text = ' '.join(text.split())
        return text
    
    def _detect_patterns(self, text: str, config: GroupConfig) -> Dict[str, Any]:
        """Detect patterns using regex and heuristic rules"""
        results = {
            'spam_score': 0.0,
            'toxicity_score': 0.0,
            'detected_patterns': [],
            'is_nsfw': False,
            'is_promotion': False
        }
        
        # Check each pattern
        for pattern in self.spam_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                results['detected_patterns'].append(pattern)
                results['spam_score'] += 0.15
        
        # Check for NSFW content
        nsfw_keywords = ['nude', 'porn', 'xxx', 'sex', 'adult', 'naked', 'boobs', 'ass', 'fuck']
        if any(keyword in text for keyword in nsfw_keywords):
            results['is_nsfw'] = True
            results['toxicity_score'] += 0.3
        
        # Check for promotional content
        promo_keywords = ['free', 'gift', 'win', 'prize', 'cash', 'money', 'bitcoin', 'dogecoin', 'ethereum', 'follow', 'like', 'subscribe']
        if any(keyword in text for keyword in promo_keywords):
            results['is_promotion'] = True
            results['spam_score'] += 0.2
        
        # Check emoji density (high emoji density can indicate spam)
        emoji_count = emoji.emoji_count(text)
        word_count = len(text.split())
        if word_count > 0 and emoji_count / word_count > 0.5:
            results['spam_score'] += 0.25
            results['detected_patterns'].append("high_emoji_density")
        
        # Cap scores at 1.0
        results['spam_score'] = min(results['spam_score'], 1.0)
        results['toxicity_score'] = min(results['toxicity_score'], 1.0)
        
        return results
    
    def _analyze_text_quality(self, text: str) -> float:
        """Analyze text quality using heuristic rules"""
        if not text:
            return 0.0
        
        words = text.split()
        if len(words) == 0:
            return 0.0
        
        # Calculate various quality metrics
        avg_word_length = sum(len(word) for word in words) / len(words)
        unique_words_ratio = len(set(words)) / len(words)
        readable_chars_ratio = sum(c.isalnum() or c.isspace() for c in text) / len(text)
        
        # Quality score (higher is better)
        quality_score = (
            0.4 * (avg_word_length / 10) +  # Reasonable word length
            0.4 * unique_words_ratio +      # Vocabulary diversity
            0.2 * readable_chars_ratio      # Readability
        )
        
        return max(0.0, min(1.0, quality_score))
    
    async def _analyze_similarity(self, text: str, user_id: int, group_id: int) -> float:
        """Analyze similarity to recent messages from the same user"""
        try:
            # In a real implementation, you would query the database for recent messages
            # For now, we'll return a placeholder value
            return 0.0
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Similarity analysis failed[/]: {str(e)}", extra={"markup": True})
            return 0.0
    
    async def get_ai_analysis(self, text: str) -> Dict[str, Any]:
        """Get AI-powered analysis from external service (placeholder)"""
        try:
            # In a real implementation, you would call an external AI service
            # For now, we'll return a placeholder response
            return {
                'sentiment': 'neutral',
                'toxicity': 0.1,
                'spam_probability': 0.05,
                'language': 'en',
                'confidence': 0.95
            }
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ AI analysis failed[/]: {str(e)}", extra={"markup": True})
            return {}