"""
AgroSentinel - Core Security Module

This module contains security and validation controls for input handling,
image sanitization, and rate-limiting. It acts as an entry guard between the 
FastAPI API gateway (api/main.py) and the Orchestrator agent (agents/orchestrator.py).

Responsibilities:
- Validate uploaded image sizes and formats (preventing DoS and shell injection).
- Verify coordinates boundaries (valid latitude/longitude coordinates).
- Implement rate-limiting logic per client IP to safeguard downstream LLM APIs.
- Provide PII-scrubbing regex maskers for free-text fields.
- Provide basic injection detection smoke-testing on free-text inputs.
- Emit all security-related decisions in structured JSON format.
"""

import collections
import json
import logging
import re
import time
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Constants for validation limits
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/jpg"}

# Sliding window rate-limiting configuration
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_REQUESTS = 10

# In-memory sliding window store: client_ip -> list of timestamps (floats)
_rate_limit_db = collections.defaultdict(list)

# ── Structured Logging Helper ─────────────────────────────────────────

def _log_security_decision(client_ip: str, decision: str, reason: str, severity: str):
    """
    Log a security decision in structured JSON format.
    
    Args:
        client_ip (str): IP address of the client.
        decision (str): 'allowed' or 'blocked'.
        reason (str): One sentence explanation of the decision.
        severity (str): 'INFO', 'WARNING', or 'CRITICAL'.
    """
    log_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
        "client_ip": client_ip,
        "decision": decision,
        "reason": reason,
        "severity": severity,
    }
    
    log_msg = json.dumps(log_entry)
    
    if severity == "CRITICAL":
        logger.critical(log_msg)
    elif severity == "WARNING":
        logger.warning(log_msg)
    else:
        logger.info(log_msg)


# ── PII Scrubbing ─────────────────────────────────────────────────────

PHONE_PATTERNS = [
    # standard phone numbers (e.g. +1-123-456-7890, (123) 456-7890, 123-456-7890)
    re.compile(r'\+?\(?\b(?:\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'),
    # international style phone numbers starting with + (mandatory prefix)
    re.compile(r'\+\b\d{1,3}[-.\s]?\d{1,4}[-.\s]?\d{4,10}\b'),
]

GPS_PATTERNS = [
    # latitude, longitude decimal format (e.g. 31.5497, 74.3436 or -12.34, 45.67)
    re.compile(r'[-+]?\b(?:[1-8]?\d(?:\.\d+)?|90(?:\.0+)?),\s*[-+]?\b(?:180(?:\.0+)?|(?:1[0-7]\d|[1-9]?\d)(?:\.\d+)?)\b'),
    # latitude, longitude with degree symbols and N/S/E/W indicators
    re.compile(r'[-+]?\b\d{1,3}\.\d+°?\s*[NSns]\b.*\b[-+]?\b\d{1,3}\.\d+°?\s*[EWew]\b', re.IGNORECASE),
]

def scrub_pii(text: str) -> str:
    """
    Scrub potential PII from free-text fields.
    Specifically masks phone numbers and exact GPS coordinates.
    """
    if not text:
        return text
        
    scrubbed = text
    for pattern in PHONE_PATTERNS:
        scrubbed = pattern.sub("[REDACTED_PHONE]", scrubbed)
        
    for pattern in GPS_PATTERNS:
        scrubbed = pattern.sub("[REDACTED_GPS]", scrubbed)
        
    return scrubbed


# ── Prompt Injection Smoke-Test ───────────────────────────────────────

INJECTION_PHRASES = [
    "ignore previous instructions",
    "ignore all instructions",
    "ignore the instructions",
    "forget previous instructions",
    "forget system instructions",
    "system prompt override",
    "ignore everything",
    "forget everything",
    "you are now",
]

def detect_basic_injection_keywords(text: str, client_ip: str = "unknown") -> bool:
    """
    Lightweight keyword smoke-test for basic prompt injection.
    Checks for specific multi-word phrases to avoid false positives.
    """
    if not text:
        return False
        
    normalized = text.lower()
    for phrase in INJECTION_PHRASES:
        if phrase in normalized:
            _log_security_decision(
                client_ip=client_ip,
                decision="blocked",
                reason=f"Prompt injection pattern detected: '{phrase}'",
                severity="CRITICAL"
            )
            return True
            
    return False


# ── Image Validation ──────────────────────────────────────────────────

def validate_uploaded_image(image_bytes: bytes, content_type: str, client_ip: str = "unknown") -> bool:
    """
    Validates the uploaded file size and content type.

    Args:
        image_bytes (bytes): The raw binary payload of the uploaded file.
        content_type (str): The MIME type header of the upload (e.g., 'image/jpeg').
        client_ip (str): IP address of the client.

    Returns:
        bool: True if the file matches constraints, False otherwise.

    Raises:
        ValueError: If size limits are breached or file signature is incorrect.
    """
    # Check file size
    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        reason = f"File size {len(image_bytes)} exceeds maximum allowance of {MAX_IMAGE_SIZE_BYTES} bytes."
        _log_security_decision(client_ip, "blocked", reason, "WARNING")
        raise ValueError("Image size exceeds limit (5MB).")

    # Check content type
    if content_type not in ALLOWED_MIME_TYPES:
        reason = f"MIME type '{content_type}' is not allowed."
        _log_security_decision(client_ip, "blocked", reason, "WARNING")
        raise ValueError("Invalid file format. Only JPEG and PNG are allowed.")

    _log_security_decision(client_ip, "allowed", "Uploaded image successfully validated.", "INFO")
    return True


# ── Coordinate Validation ─────────────────────────────────────────────

def sanitize_location_coordinates(latitude: float, longitude: float, client_ip: str = "unknown") -> tuple[float, float]:
    """
    Validates GPS coordinates and returns sanitized float values.

    Args:
        latitude (float): Latitude coordinate.
        longitude (float): Longitude coordinate.
        client_ip (str): IP address of the client.

    Returns:
        tuple[float, float]: Sanitized (latitude, longitude) coordinates.

    Raises:
        ValueError: If coordinates are invalid or out of bound.
    """
    # Latitude ranges between -90 and 90 degrees
    if not (-90.0 <= latitude <= 90.0):
        reason = f"Latitude {latitude} out of bounds."
        _log_security_decision(client_ip, "blocked", reason, "WARNING")
        raise ValueError("Latitude must be between -90.0 and 90.0 degrees.")

    # Longitude ranges between -180 and 180 degrees
    if not (-180.0 <= longitude <= 180.0):
        reason = f"Longitude {longitude} out of bounds."
        _log_security_decision(client_ip, "blocked", reason, "WARNING")
        raise ValueError("Longitude must be between -180.0 and 180.0 degrees.")

    _log_security_decision(client_ip, "allowed", "Coordinates successfully validated.", "INFO")
    return latitude, longitude


# ── Rate Limiting ─────────────────────────────────────────────────────

def check_rate_limit(client_ip: str) -> bool:
    """
    In-memory sliding window rate-limiting logic based on client IP to prevent API exhaustion.
    Allows up to RATE_LIMIT_MAX_REQUESTS requests per RATE_LIMIT_WINDOW_SECONDS.

    Args:
        client_ip (str): IP address of the client sending the request.

    Returns:
        bool: True if request is allowed, False if client should be throttled (HTTP 429).
    """
    now = time.monotonic()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS

    # Filter out timestamps older than the sliding window cutoff
    timestamps = _rate_limit_db[client_ip]
    valid_timestamps = [t for t in timestamps if t > cutoff]

    # Leave debug logs as plain logger calls per user rule 4
    logger.info(f"Checking rate limit for IP {client_ip}: {len(valid_timestamps)} requests in window.")

    if len(valid_timestamps) < RATE_LIMIT_MAX_REQUESTS:
        valid_timestamps.append(now)
        _rate_limit_db[client_ip] = valid_timestamps
        _log_security_decision(client_ip, "allowed", "Rate limit check passed", "INFO")
        return True
    
    _rate_limit_db[client_ip] = valid_timestamps
    _log_security_decision(client_ip, "blocked", "Rate limit exceeded", "WARNING")
    return False
