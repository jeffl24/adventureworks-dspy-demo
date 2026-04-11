"""
TagMapper: Resolves human-readable tag names to database tag paths.
Uses intelligent word-level matching to handle variations in how users refer to tags.
"""

import json
import os
import re
from typing import List, Dict, Optional, Tuple, Set
from difflib import SequenceMatcher
from src.agents.my_agent.logger import agent_logger as log
from src.utilities.config_loader import load_json_config


# Stopwords to ignore in matching
STOPWORDS = {
    "the", "a", "an", "of", "to", "for", "and", "or", "in", "on", "at", "by",
    "with", "from", "as", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could", "should",
    "may", "might", "must", "shall", "can", "need", "dare", "ought", "used",
    "show", "display", "plot", "graph", "chart", "visualize", "get", "give",
    "me", "my", "i", "we", "our", "you", "your", "it", "its", "this", "that",
    "these", "those", "what", "which", "who", "whom", "whose", "where", "when",
    "why", "how", "all", "each", "every", "both", "few", "more", "most", "other",
    "some", "such", "no", "nor", "not", "only", "own", "same", "so", "than",
    "too", "very", "just", "also", "now", "here", "there", "then", "once",
    "over", "past", "last", "next", "during", "before", "after", "above", "below",
    "between", "under", "again", "further", "time", "series", "data", "value",
    "values", "reading", "readings", "across", "through", "about", "into",
    "day", "days", "week", "weeks", "month", "months", "year", "years", "hour", "hours",
    "minute", "minutes", "second", "seconds", "today", "yesterday", "tomorrow",
}

# Word synonyms/variations to normalize
WORD_SYNONYMS = {
    "differential": ["differential", "diff", "dp"],
    "pressure": ["pressure", "psi", "press"],
    "flow": ["flow", "flows", "flowing", "gpm", "rate"],
    "level": ["level", "levels", "height", "depth", "lvl"],
    "temperature": ["temperature", "temp", "temps", "degrees"],
    "manganese": ["manganese", "mn"],
    "iron": ["iron", "ir", "fe"],
    "filter": ["filter", "filters", "filtration", "filt"],
    "filtrate": ["filtrate", "filtration", "filtered", "effluent"],
    "pump": ["pump", "pumps", "pumping"],
    "well": ["well", "wells"],
    "wellfield": ["wellfield", "well field", "wells"],
    "clearwell": ["clearwell", "clear well", "storage"],
    "tank": ["tank", "tanks", "reservoir"],
    "backwash": ["backwash", "bw", "back wash"],
    "treated": ["treated", "treat", "treatment", "finish", "finished"],
    "raw": ["raw", "untreated", "incoming", "inlet", "feed"],
    "total": ["total", "cumulative", "cumm", "sum"],
    "status": ["status", "state", "condition"],
    "online": ["online", "on", "running", "active"],
    "offline": ["offline", "off", "stopped", "inactive"],
    "auto": ["auto", "automatic", "automated"],
    "run": ["run", "running", "operating"],
    "setpoint": ["setpoint", "sp", "set point", "target"],
    "alarm": ["alarm", "alm", "alert", "warning"],
    "biological": ["biological", "bio"],
    "air": ["air", "aeration"],
    "recycle": ["recycle", "recycled", "super"],
}


class TagMapper:
    def __init__(self, config_path: str = None):
        """Initialize the TagMapper with a mapping configuration file."""
        if config_path is None or not os.path.exists(config_path):
            if config_path is not None:
                log.warning(f"Config file not found at specified path: {config_path}")
            # Default to the config file in the same directory
            config_path = os.path.join(
                os.path.dirname(__file__), "tag_mapping_config.json"
            )
            log.info(f"Using default tag mapping config: {config_path}")
        
        self.mappings: List[Dict] = []
        self.human_name_to_tag: Dict[str, str] = {}
        self.tag_to_human_name: Dict[str, str] = {}
        
        # Build keyword index for faster lookup
        self.keyword_index: Dict[str, List[Dict]] = {}
        
        # Build reverse synonym lookup
        self.word_to_canonical: Dict[str, str] = {}
        self._build_synonym_lookup()
        
        self._load_config(config_path)
        self._build_keyword_index()
        self._preprocess_tag_words()
        log.info(f"TagMapper initialized with {len(self.mappings)} tag mappings")

    def _build_synonym_lookup(self):
        """Build reverse lookup from any word variant to its canonical form."""
        for canonical, variants in WORD_SYNONYMS.items():
            for variant in variants:
                self.word_to_canonical[variant.lower()] = canonical
    
    def _preprocess_tag_words(self):
        """Preprocess each tag to extract and store its significant words."""
        for mapping in self.mappings:
            human_name = mapping.get("humanName", "")
            tag_path = mapping.get("tagPath", "")
            
            # Extract words from human name and tag path
            all_text = f"{human_name} {tag_path.replace('/', ' ').replace('_', ' ')}"
            words = self._extract_significant_words(all_text)
            
            # Normalize words using synonyms
            normalized = set()
            for word in words:
                canonical = self.word_to_canonical.get(word, word)
                normalized.add(canonical)
            
            mapping["_words"] = words
            mapping["_normalized_words"] = normalized

    def _load_config(self, config_path: str):
        """Load the mapping configuration from JSON file or S3."""
        try:
            self.mappings = load_json_config(config_path)
            
            # Build lookup dictionaries
            for mapping in self.mappings:
                human_name = mapping.get("humanName", "").strip().lower()
                tag_path = mapping.get("tagPath", "").strip()
                
                if human_name and tag_path:
                    self.human_name_to_tag[human_name] = tag_path
                    self.tag_to_human_name[tag_path.lower()] = mapping.get("humanName", "")
                    
        except FileNotFoundError:
            log.error(f"Config file not found: {config_path}")
            raise
        except json.JSONDecodeError as e:
            log.error(f"Invalid JSON in config file: {e}")
            raise

    def _build_keyword_index(self):
        """Build an index of keywords to tags for faster lookup."""
        for mapping in self.mappings:
            human_name = mapping.get("humanName", "").strip().lower()
            tag_path = mapping.get("tagPath", "").strip().lower()
            
            if not human_name:
                continue
            
            # Extract keywords from human name and tag path
            words = self._extract_significant_words(f"{human_name} {tag_path.replace('/', ' ').replace('_', ' ')}")
            
            for word in words:
                # Also index by canonical form
                canonical = self.word_to_canonical.get(word, word)
                for key in [word, canonical]:
                    if key not in self.keyword_index:
                        self.keyword_index[key] = []
                    if mapping not in self.keyword_index[key]:
                        self.keyword_index[key].append(mapping)

    def _extract_significant_words(self, text: str) -> Set[str]:
        """
        Extract significant words from text, removing stopwords and normalizing.

        NOTE: Single-digit numbers (0-9) are preserved as significant words because
        they often distinguish between similar items (e.g., "Tank 1" vs "Tank 2",
        "Reaction Tank 1 pH" vs "Reaction Tank 2 pH").
        """
        # Normalize text
        text = text.lower()
        text = re.sub(r"[^\w\s]", " ", text)
        words = text.split()

        # Filter stopwords and short words, but preserve numeric identifiers
        significant = set()
        for word in words:
            word = word.strip()
            # Allow single-digit numbers as significant (important for "Tank 1", "Tank 2", etc.)
            if word.isdigit():
                significant.add(word)
            elif len(word) > 1 and word not in STOPWORDS:
                significant.add(word)

        return significant

    def _normalize_query_words(self, words: Set[str]) -> Set[str]:
        """Normalize words to their canonical forms using synonyms."""
        normalized = set()
        for word in words:
            canonical = self.word_to_canonical.get(word, word)
            normalized.add(canonical)
        return normalized

    def _calculate_word_match_score(self, query_words: Set[str], mapping: Dict) -> Tuple[float, int]:
        """
        Calculate how well a tag matches query words.
        
        Returns:
            Tuple of (score, matched_word_count)
        """
        tag_words = mapping.get("_normalized_words", set())
        if not tag_words:
            return 0.0, 0
        
        # Normalize query words
        query_normalized = self._normalize_query_words(query_words)
        
        # Count matching words
        matched = query_normalized & tag_words
        
        if not matched:
            return 0.0, 0
        
        # Score based on:
        # 1. What percentage of query words are in the tag (recall)
        # 2. What percentage of tag words are matched (precision)
        # 3. Absolute number of matches (bonus for more specific matches)
        
        recall = len(matched) / len(query_normalized) if query_normalized else 0
        precision = len(matched) / len(tag_words) if tag_words else 0
        
        # F1-like score with emphasis on recall (we want tags that cover user's words)
        if recall + precision > 0:
            score = (2 * recall * precision) / (recall + precision)
        else:
            score = 0.0
        
        # Bonus for matching more words (more specific)
        match_bonus = min(0.2, len(matched) * 0.05)
        score = min(1.0, score + match_bonus)
        
        return score, len(matched)

    def _normalize_text(self, text: str) -> str:
        """Normalize text for comparison."""
        text = text.lower()
        text = re.sub(r"[^\w\s]", " ", text)
        text = " ".join(text.split())
        return text

    def _similarity_score(self, s1: str, s2: str) -> float:
        """Calculate similarity score between two strings."""
        return SequenceMatcher(None, s1, s2).ratio()

    def find_tags_by_words(
        self, query_words: Set[str], threshold: float = 0.3, max_results: int = 5
    ) -> List[Tuple[str, str, float, int]]:
        """
        Find tags that best match the given query words.
        
        Args:
            query_words: Set of significant words from the query
            threshold: Minimum score to consider
            max_results: Maximum number of results to return
            
        Returns:
            List of (tag_path, human_name, score, matched_count) sorted by score
        """
        if not query_words:
            return []
        
        # Normalize query words
        query_normalized = self._normalize_query_words(query_words)
        
        # Use keyword index to find candidate mappings
        candidate_mappings = {}
        for word in query_normalized:
            if word in self.keyword_index:
                for mapping in self.keyword_index[word]:
                    tag_path = mapping.get("tagPath", "")
                    if tag_path not in candidate_mappings:
                        candidate_mappings[tag_path] = mapping
        
        # If no candidates from index, search all
        if not candidate_mappings:
            candidate_mappings = {m.get("tagPath", ""): m for m in self.mappings}
        
        results = []
        for tag_path, mapping in candidate_mappings.items():
            if not tag_path:
                continue
            
            score, matched_count = self._calculate_word_match_score(query_words, mapping)
            
            if score >= threshold and matched_count > 0:
                human_name = mapping.get("humanName", "")
                results.append((tag_path, human_name, score, matched_count))
        
        # Sort by score (desc), then by matched_count (desc)
        results.sort(key=lambda x: (x[2], x[3]), reverse=True)
        
        return results[:max_results]

    def find_tag_path(
        self, query: str, threshold: float = 0.3
    ) -> Optional[Tuple[str, str, float]]:
        """
        Find the best matching tag path for a given query.
        
        Args:
            query: The user's input (human-readable tag name)
            threshold: Minimum similarity score to consider a match
            
        Returns:
            Tuple of (tag_path, human_name, score) or None if no match found
        """
        # Extract significant words from query
        query_words = self._extract_significant_words(query)
        
        if not query_words:
            return None
        
        log.info(f"Query '{query}' -> significant words: {query_words}")
        
        # Find best matching tags
        results = self.find_tags_by_words(query_words, threshold)
        
        if results:
            tag_path, human_name, score, matched = results[0]
            log.info(f"Best match: '{human_name}' ({tag_path}) - score: {score:.2f}, matched {matched} words")
            return (tag_path, human_name, score)
        
        return None

    def find_all_matching_tags(
        self, query: str, threshold: float = 0.3, max_results: int = 5
    ) -> List[Tuple[str, str, float]]:
        """
        Find all matching tags above threshold, sorted by score.
        
        Returns:
            List of (tag_path, human_name, score) tuples
        """
        query_words = self._extract_significant_words(query)
        results = self.find_tags_by_words(query_words, threshold, max_results)
        # Convert to expected format (without matched_count)
        return [(r[0], r[1], r[2]) for r in results]
    
    def get_available_tags_for_llm(self, category: str = None) -> str:
        """
        Get a formatted list of available tags for LLM context.
        Optionally filter by category (flow, level, etc.)
        """
        tags_list = []
        for mapping in self.mappings:
            human_name = mapping.get("humanName", "")
            tag_path = mapping.get("tagPath", "")
            if human_name and tag_path:
                # Filter by category if specified
                if category:
                    tag_words = mapping.get("_normalized_words", set())
                    if category not in tag_words:
                        continue
                tags_list.append(f"- {human_name} ({tag_path})")
        
        return "\n".join(tags_list[:100])  # Limit to 100 tags for LLM context

    def resolve_tags_in_question(self, question: str) -> Tuple[str, List[Dict]]:
        """
        Find and resolve tag references in a user question using word-level matching.
        
        This method extracts significant words from the question and finds tags
        that best match those words. Returns multiple tags when relevant.
        
        Args:
            question: The user's natural language question
            
        Returns:
            Tuple of (modified_question, list of resolved_tags)
            where resolved_tags contains {original, tag_path, human_name, score}
        """
        resolved_tags = []
        
        # Extract all significant words from the question
        all_words = self._extract_significant_words(question)
        log.info(f"Extracted significant words from question: {all_words}")
        
        if not all_words:
            return question, []
        
        # Strategy 1: Check for quoted strings (explicit references)
        quoted_patterns = re.findall(r'["\']([^"\']+)["\']', question)
        for quoted in quoted_patterns:
            match = self.find_tag_path(quoted)
            if match:
                tag_path, human_name, score = match
                resolved_tags.append({
                    "original": quoted,
                    "tag_path": tag_path,
                    "human_name": human_name,
                    "score": score
                })
                log.info(f"Resolved quoted tag '{quoted}' -> '{tag_path}' (score: {score:.2f})")
        
        # Strategy 2: Check for exact human name matches in question
        for mapping in self.mappings:
            human_name = mapping.get("humanName", "")
            tag_path = mapping.get("tagPath", "")

            if not human_name or not tag_path:
                continue

            # Check if human name appears in question (case insensitive)
            if human_name.lower() in question.lower():
                if not any(r["tag_path"] == tag_path for r in resolved_tags):
                    # Extract matched words for filtering logic consistency
                    human_name_words = self._extract_significant_words(human_name)
                    matched_words = human_name_words & all_words

                    resolved_tags.append({
                        "original": human_name,
                        "tag_path": tag_path,
                        "human_name": human_name,
                        "score": 1.0,
                        "matched_words": list(matched_words),
                        "matched_count": len(matched_words)
                    })
                    log.info(f"Found exact human name '{human_name}' -> '{tag_path}', matched words: {matched_words}")
        
        # Strategy 3: Word-based matching for the entire question
        # This handles cases like "differential pressure across manganese filters"
        # where the user mentions multiple concepts that combine into one tag name
        results = self.find_tags_by_words(all_words, threshold=0.4, max_results=10)
        
        for tag_path, human_name, score, matched_count in results:
            if not any(r["tag_path"] == tag_path for r in resolved_tags):
                # Determine the "original" text based on matched words
                tag_words = set()
                for m in self.mappings:
                    if m.get("tagPath") == tag_path:
                        tag_words = m.get("_normalized_words", set())
                        break
                
                # Find which query words matched
                query_normalized = self._normalize_query_words(all_words)
                matched_words = query_normalized & tag_words
                
                resolved_tags.append({
                    "original": ", ".join(matched_words) if matched_words else human_name,
                    "tag_path": tag_path,
                    "human_name": human_name,
                    "score": score,
                    "matched_words": list(matched_words),
                    "matched_count": matched_count
                })
                log.info(f"Word-matched: '{human_name}' ({tag_path}) - matched words: {matched_words}, score: {score:.2f}")
        
        # Sort by score and matched_count
        resolved_tags.sort(key=lambda x: (x["score"], x.get("matched_count", 0)), reverse=True)

        # If we have multiple results, keep only the best ones
        # But allow multiple tags if they have different word coverage
        if len(resolved_tags) > 1:
            filtered = []
            used_word_sets = []

            # Check if we have an exact match (score 1.0)
            has_exact_match = any(tag["score"] >= 1.0 for tag in resolved_tags)

            for tag in resolved_tags:
                tag_matched = set(tag.get("matched_words", []))

                # Check if this tag covers new words not covered by previous tags
                new_coverage = tag_matched - set().union(*used_word_sets) if used_word_sets else tag_matched

                # Stricter filtering when we have an exact match:
                # - Exact matches (score 1.0) are always kept
                # - Other tags only kept if they cover genuinely new words
                if tag["score"] >= 1.0:
                    # Always keep exact matches
                    filtered.append(tag)
                    if tag_matched:
                        used_word_sets.append(tag_matched)
                elif has_exact_match:
                    # When exact match exists, only keep tags that cover new words
                    # with a meaningful amount of new coverage
                    if new_coverage and len(new_coverage) >= 2 and tag["score"] >= 0.35:
                        filtered.append(tag)
                        if tag_matched:
                            used_word_sets.append(tag_matched)
                else:
                    # No exact match - use original logic
                    if tag["score"] >= 0.5 or (new_coverage and tag["score"] >= 0.35):
                        filtered.append(tag)
                        if tag_matched:
                            used_word_sets.append(tag_matched)

            resolved_tags = filtered[:5]  # Limit to 5 tags max
        
        return question, resolved_tags

    def get_tag_context_for_llm(self, resolved_tags: List[Dict]) -> str:
        """
        Generate context string about resolved tags for the LLM.
        """
        if not resolved_tags:
            return ""
        
        context_parts = ["\n\nResolved Tag Mappings:"]
        for tag in resolved_tags:
            context_parts.append(
                f"- '{tag['original']}' refers to tag path: '{tag['tag_path']}' "
                f"(official name: '{tag['human_name']}', confidence: {tag['score']:.0%})"
            )
        
        return "\n".join(context_parts)

    def get_all_tags_summary(self) -> str:
        """
        Get a summary of all available tags for LLM context.
        Useful for helping the LLM understand what tags are available.
        """
        summary_parts = ["Available Tags (humanName -> tagPath):"]
        for mapping in self.mappings[:50]:  # Limit to first 50 to avoid token issues
            summary_parts.append(
                f"- {mapping.get('humanName', 'Unknown')}: {mapping.get('tagPath', 'Unknown')}"
            )
        if len(self.mappings) > 50:
            summary_parts.append(f"... and {len(self.mappings) - 50} more tags")
        
        return "\n".join(summary_parts)

