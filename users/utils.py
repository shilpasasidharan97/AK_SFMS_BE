def generate_default_password(name: str) -> str:
    """
    Generate default initial password for newly created staff/users:
    first word of name (lowercase, alphanumeric only) + '12345'.
    Example: 'Shilpa Sasidharan' -> 'shilpa12345'.
    Always hashed via user.set_password() — plaintext is NEVER stored in DB.
    """
    stripped = (name or '').strip()
    raw_first = stripped.split()[0] if stripped else ''
    cleaned = ''.join(c for c in raw_first.lower() if c.isalnum())
    prefix = cleaned or 'user'
    return f"{prefix}12345"
