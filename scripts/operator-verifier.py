"""Issue a random operator password and its environment-ready verifier."""

from secrets import token_hex, token_urlsafe

from edgepilot.console.security import password_digest

if __name__ == "__main__":
    password = token_urlsafe(32)
    salt = token_hex(16)
    print(f"Operator password (save in your password manager): {password}")
    print(f"EDGEPILOT_OPERATOR_VERIFIER={salt}:{password_digest(password, salt)}")
