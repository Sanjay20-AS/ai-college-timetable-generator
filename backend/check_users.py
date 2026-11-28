"""Quick script to check what users exist in database"""
import sys
from pathlib import Path

if __package__ in (None, ''):
    sys.path.append(str(Path(__file__).resolve().parents[0]))

from app.database.database import SessionLocal
from app import models

db = SessionLocal()

print("\n=== USERS IN DATABASE ===\n")
users = db.query(models.User).all()

if not users:
    print("No users found!")
else:
    for user in users:
        print(f"Name: {user.name}")
        print(f"Email: {user.email}")
        print(f"Role: {user.role.value}")
        print(f"Status: {'Active' if user.status else 'Inactive'}")
        print(f"Password Hash (first 20 chars): {user.password_hash[:20]}...")
        print()

db.close()
